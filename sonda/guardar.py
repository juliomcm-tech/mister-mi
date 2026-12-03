"""Estudo do sinal dos mercados de previsão (só leitura, simulação).
Uso: python3 sonda/guardar.py <parte>
partes: espn_us espn_fut kalshi_us kalshi_fut poly_us poly_fut
Escreve JSON em amostras/sinal/<parte>/
"""
import urllib.request, urllib.error, pathlib, json, time, sys, datetime as D

PART = sys.argv[1]
UA = "Mozilla/5.0 (research; MisterMi study)"
OUT = pathlib.Path("amostras/sinal") / PART
OUT.mkdir(parents=True, exist_ok=True)
T0 = time.time()
BUDGET = 33 * 60
D0 = D.datetime(2026, 10, 18, tzinfo=D.timezone.utc)
D1 = D.datetime(2026, 12, 3, 6, tzinfo=D.timezone.utc)
LOG = []


def log(s):
    LOG.append(s)
    print(s, flush=True)


def left():
    return BUDGET - (time.time() - T0)


def get(u, tries=4):
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            err = e
            if e.code in (404, 400, 422, 406):
                raise
            time.sleep(2 + 3 * i if e.code == 429 else 1 + i)
        except Exception as e:
            err = e
            time.sleep(1 + i)
    raise err


def save(name, obj):
    (OUT / name).write_text(json.dumps(obj, separators=(",", ":")))


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in ("$ref", "links", "logos", "logo", "headshot", "flag")}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


# ------------------------------------------------------------------ ESPN
def weeks():
    d = D0
    while d < D1:
        e = min(d + D.timedelta(days=6), D1)
        yield d.strftime("%Y%m%d"), e.strftime("%Y%m%d")
        d = e + D.timedelta(days=1)


def days():
    d = D0
    while d < D1:
        yield d.strftime("%Y%m%d")
        d += D.timedelta(days=1)


KEEPKEY = ("Result", "Money", "Win", "Match", "Draw", "Home", "Away")


def core_odds(sport, league, eid, cid):
    u = f"https://sports.core.api.espn.com/v2/sports/{sport}/leagues/{league}/events/{eid}/competitions/{cid}/odds?limit=50"
    try:
        j = get(u)
    except Exception as e:
        return {"err": str(e)[:80]}
    items = []
    for it in j.get("items", []):
        it = strip(it)
        bo = it.get("bettingOdds")
        if isinstance(bo, dict):
            to = bo.get("teamOdds") or {}
            keys = list(to.keys())
            it["bettingOdds"] = {"teamOdds": {k: v for k, v in to.items() if any(w in k for w in KEEPKEY) and "Half" not in k and "Score" not in k}, "_keys": keys[:200]}
        items.append(it)
    return {"items": items}


def espn_part(leagues):
    evs = {}
    for sport, league in leagues:
        n = 0
        for a in days():
            u = f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard?dates={a}" + ("&limit=200" if sport != "mma" else "")
            try:
                j = get(u)
            except Exception as e:
                log(f"sb falhou {league} {a} {e}")
                continue
            for ev in j.get("events", []):
                comps = []
                for c in ev.get("competitions", []):
                    st = (c.get("status") or ev.get("status") or {}).get("type", {})
                    cs = []
                    for t in c.get("competitors", []):
                        tm = t.get("team") or t.get("athlete") or {}
                        cs.append({"ha": t.get("homeAway"), "id": t.get("id"), "name": tm.get("displayName") or tm.get("fullName"),
                                   "short": tm.get("shortDisplayName"), "abbr": tm.get("abbreviation"), "score": t.get("score"), "winner": t.get("winner")})
                    comps.append({"id": c.get("id"), "date": c.get("date") or ev.get("date"), "done": st.get("completed"), "stname": st.get("name"),
                                  "cs": cs, "sbodds": strip(c.get("odds")) if c.get("odds") else None})
                evs[f"{league}:{ev['id']}"] = {"sport": sport, "league": league, "id": ev["id"], "name": ev.get("name"), "date": ev.get("date"), "comps": comps}
                n += 1
            time.sleep(0.05)
        log(f"sb {league} {n}")
    save("espn_events.json", evs)
    odds = {}
    k = 0
    for key, ev in evs.items():
        for c in ev["comps"]:
            if not c.get("done"):
                continue
            if left() < 120:
                break
            odds[f"{key}:{c['id']}"] = core_odds(ev["sport"], ev["league"], ev["id"], c["id"])
            k += 1
            if k % 200 == 0:
                log(f"odds {k} ({int(time.time()-T0)}s)")
                save("espn_odds.json", odds)
            time.sleep(0.05)
    save("espn_odds.json", odds)
    log(f"odds total {k}")


# ------------------------------------------------------------------ KALSHI
KB = "https://api.elections.kalshi.com/trade-api/v2"


def trim_candle(c):
    o = {"t": c.get("end_period_ts")}
    for sub in ("price", "yes_bid", "yes_ask"):
        s = c.get(sub) or {}
        for kk in ("close_dollars", "close", "mean_dollars", "previous_dollars"):
            if s.get(kk) is not None:
                o[sub[:5] + "_" + kk] = s[kk]
    for kk in ("volume_fp", "volume", "open_interest_fp", "open_interest"):
        if c.get(kk) is not None:
            o[kk] = c[kk]
    return o


def kalshi_part(series, cap_markets=None):
    mkts = {}
    mn, mx = int(D0.timestamp()), int(D1.timestamp())
    for s in series:
        cur, n = "", 0
        while True:
            u = f"{KB}/markets?series_ticker={s}&status=settled&limit=1000&min_close_ts={mn}&max_close_ts={mx}" + (f"&cursor={cur}" if cur else "")
            try:
                j = get(u)
            except Exception as e:
                log(f"k falhou {s} {e}")
                break
            for m in j.get("markets", []):
                mkts[m["ticker"]] = {k: m.get(k) for k in ("ticker", "event_ticker", "title", "yes_sub_title", "no_sub_title", "result", "close_time",
                                                           "expected_expiration_time", "occurrence_datetime", "open_time", "volume_fp", "volume",
                                                           "previous_price_dollars", "rules_primary", "settlement_ts", "status")}
                mkts[m["ticker"]]["series"] = s
                n += 1
            cur = j.get("cursor")
            if not cur or not j.get("markets"):
                break
            time.sleep(0.2)
        log(f"k {s} {n}")
    save("kalshi_markets.json", mkts)
    by_ev = {}
    for m in mkts.values():
        by_ev.setdefault(m["event_ticker"], []).append(m)
    cand = {}
    evlist = sorted(by_ev.items(), key=lambda kv: kv[1][0].get("close_time") or "", reverse=True)
    k = 0
    for ev, ms in evlist:
        if left() < 90:
            log("k sem tempo")
            break
        ms = sorted(ms, key=lambda m: m["ticker"])
        two_way = len(ms) == 2
        for m in (ms[:1] if two_way else ms):
            if cap_markets and k >= cap_markets:
                break
            exp = m.get("expected_expiration_time") or m.get("occurrence_datetime") or m.get("close_time")
            try:
                te = int(D.datetime.fromisoformat(exp.replace("Z", "+00:00")).timestamp())
            except Exception:
                continue
            u = f"{KB}/series/{m['series']}/markets/{m['ticker']}/candlesticks?start_ts={te - 66*3600}&end_ts={te}&period_interval=60"
            try:
                j = get(u)
                cand[m["ticker"]] = [trim_candle(c) for c in j.get("candlesticks", [])]
            except Exception as e:
                cand[m["ticker"]] = {"err": str(e)[:80]}
            k += 1
            time.sleep(0.07)
            if k % 300 == 0:
                log(f"cand {k} ({int(time.time()-T0)}s)")
                save("kalshi_candles.json", cand)
    save("kalshi_candles.json", cand)
    log(f"cand total {k}")


# ------------------------------------------------------------------ POLYMARKET
GB = "https://gamma-api.polymarket.com"


def poly_part(series, three_way):
    evs = []
    seen = set()
    for code, ser in series.items():
        n = 0
        for a, b in weeks():
            a_iso = D.datetime.strptime(a, "%Y%m%d").strftime("%Y-%m-%dT00:00:00Z")
            b_iso = (D.datetime.strptime(b, "%Y%m%d") + D.timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
            off = 0
            while off < 1900:
                u = f"{GB}/events?series_id={ser}&closed=true&limit=50&offset={off}&end_date_min={a_iso}&end_date_max={b_iso}"
                try:
                    page = get(u)
                except Exception as e:
                    log(f"p falhou {code} {a} {off} {e}")
                    break
                for e in page:
                    if e["id"] in seen:
                        continue
                    seen.add(e["id"])
                    ms = [{k: m.get(k) for k in ("question", "groupItemTitle", "outcomes", "outcomePrices", "volume", "gameStartTime", "clobTokenIds",
                                                  "sportsMarketType", "closed", "slug")} for m in e.get("markets", []) if m.get("sportsMarketType") == "moneyline"]
                    if not ms:
                        continue
                    evs.append({"code": code, **{k: e.get(k) for k in ("id", "title", "slug", "startTime", "endDate", "volume", "liquidity", "closed", "score", "seriesSlug")}, "markets": ms})
                    n += 1
                if len(page) < 50:
                    break
                off += 50
                time.sleep(0.15)
        log(f"p {code} {n}")
    save("poly_events.json", evs)
    hist = {}
    k = 0
    evs.sort(key=lambda e: e.get("startTime") or "", reverse=True)
    for e in evs:
        if left() < 90:
            log("p sem tempo")
            break
        ms = e["markets"] if three_way else e["markets"][:1]
        for m in ms:
            try:
                st = str(m.get("gameStartTime") or e.get("startTime")).replace(" ", "T").replace("Z", "+00:00")
                if st.endswith("+00"):
                    st += ":00"
                t0 = int(D.datetime.fromisoformat(st).timestamp())
                tok = json.loads(m["clobTokenIds"])[0]
            except Exception:
                continue
            if tok in hist:
                continue
            try:
                h = get(f"https://clob.polymarket.com/prices-history?market={tok}&startTs={t0 - 54*3600}&endTs={t0 + 1800}&fidelity=60")
                hist[tok] = h.get("history", [])
            except Exception as ex:
                hist[tok] = {"err": str(ex)[:80]}
            k += 1
            time.sleep(0.06)
            if k % 400 == 0:
                log(f"hist {k} ({int(time.time()-T0)}s)")
                save("poly_prices.json", hist)
    save("poly_prices.json", hist)
    log(f"hist total {k}")


SOC_ESPN = ["eng.1", "eng.2", "esp.1", "esp.2", "ita.1", "ita.2", "ger.1", "ger.2", "fra.1", "fra.2", "ned.1", "por.1",
            "uefa.champions", "uefa.europa", "uefa.europa.conf", "sco.1", "tur.1", "bel.1"]
SOC_POLY = {"epl": 10188, "lal": 10193, "sea": 10203, "bun": 10194, "fl1": 10195, "ucl": 10204, "uel": 10209, "col": 10437,
            "elc": 10355, "es2": 10672, "itsb": 10676, "bl2": 10670, "fr2": 10675, "ere": 10286, "por": 10330, "scop": 10674,
            "tur": 10292, "bel1": 12351}
SOC_KAL = ["KXEPLGAME", "KXLALIGAGAME", "KXSERIEAGAME", "KXBUNDESLIGAGAME", "KXLIGUE1GAME", "KXUCLGAME", "KXUELGAME",
           "KXEFLCHAMPIONSHIPGAME", "KXLALIGA2GAME", "KXSERIEBGAME", "KXBUNDESLIGA2GAME", "KXLIGUE2GAME", "KXEREDIVISIEGAME", "KXLIGAPORTUGALGAME"]

try:
    if PART == "espn_us":
        espn_part([("basketball", "nba"), ("hockey", "nhl"), ("football", "nfl"), ("mma", "ufc")])
    elif PART == "espn_fut":
        espn_part([("soccer", l) for l in SOC_ESPN])
    elif PART == "kalshi_us":
        kalshi_part(["KXNBAGAME", "KXNHLGAME", "KXNFLGAME", "KXUFCFIGHT", "KXATPGAME", "KXWTAGAME"])
    elif PART == "kalshi_ten":
        kalshi_part(["KXATPCHALLENGERMATCH", "KXWTACHALLENGERMATCH", "KXATPMATCH", "KXWTAMATCH"], cap_markets=1500)
    elif PART == "kalshi_fut":
        kalshi_part(SOC_KAL)
    elif PART == "poly_us":
        poly_part({"nba": 10345, "nhl": 10346, "nfl": 12185, "ufc": 38, "atp": 10365, "wta": 10366}, False)
    elif PART == "poly_fut":
        poly_part(SOC_POLY, True)
finally:
    log(f"fim {PART} {int(time.time()-T0)}s")
    (OUT / "log.txt").write_text("\n".join(LOG))
