"""Sonda para escolher o próximo Mister (só leitura, simulação).
Uso: python3 sonda/guardar.py <parte>
Escreve JSON em amostras/mister/<parte>/
"""
import urllib.request, urllib.error, urllib.parse, pathlib, json, time, sys, random, os, datetime as D

PART = sys.argv[1]
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
ORIGIN = "https://juliomcm-tech.github.io"
OUT = pathlib.Path("amostras/mister") / PART
OUT.mkdir(parents=True, exist_ok=True)
T0 = time.time()
BUDGET = 34 * 60
LOG = []
NOW = D.datetime(2026, 12, 3, 18, tzinfo=D.timezone.utc)


def log(s):
    LOG.append(s)
    print(s, flush=True)


def left():
    return BUDGET - (time.time() - T0)


def raw(u, headers=None, method="GET", timeout=30, plain=False):
    h = {"User-Agent": UA, "Accept": "application/json, text/plain, */*", "Origin": ORIGIN, "Referer": ORIGIN + "/"}
    if plain:
        h = {"User-Agent": "Mozilla/5.0 (research; MisterMi study)", "Accept": "application/json"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(u, headers=h, method=method)
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return r.status, dict(r.headers), body, time.time() - t
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:
            body = b""
        return e.code, dict(e.headers or {}), body, time.time() - t


def get(u, tries=4, headers=None):
    err = None
    for i in range(tries):
        try:
            st, hd, body, _ = raw(u, headers, plain=True)
        except Exception as e:
            err = e
            time.sleep(1 + i)
            continue
        if st == 200:
            try:
                return json.loads(body)
            except Exception:
                raise Exception("não é JSON")
        err = Exception(f"HTTP {st}")
        if st in (400, 401, 403, 404, 406, 422):
            raise err
        time.sleep(3 + 4 * i if st == 429 else 1 + i)
    raise err


def save(name, obj):
    (OUT / name).write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False))


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in ("$ref", "links", "logos", "logo", "headshot", "flag", "venue")}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def daterange(a, b):
    d = D.datetime.strptime(a, "%Y%m%d")
    e = D.datetime.strptime(b, "%Y%m%d")
    while d <= e:
        yield d.strftime("%Y%m%d")
        d += D.timedelta(days=1)


# ======================================================================= FONTES
PROBES = []


def probe(name, u, headers=None, method="GET", keep=1500, grep=None, sleep=0.4):
    try:
        st, hd, body, dt = raw(u, headers, method)
    except Exception as e:
        r = {"name": name, "url": u, "err": str(e)[:200]}
        PROBES.append(r)
        log(f"{name}: ERRO {e}")
        return None
    hl = {k.lower(): v for k, v in hd.items()}
    r = {"name": name, "url": u, "method": method, "status": st, "secs": round(dt, 2), "bytes": len(body),
         "acao": hl.get("access-control-allow-origin"), "acah": hl.get("access-control-allow-headers"),
         "ctype": hl.get("content-type"), "server": hl.get("server"), "cf": hl.get("cf-ray") is not None,
         "ratelimit": {k: v for k, v in hl.items() if "ratelimit" in k or "rate-limit" in k or k == "retry-after"},
         "cache": hl.get("cache-control"), "lastmod": hl.get("last-modified"), "location": hl.get("location"),
         "head": body[:keep].decode("utf-8", "replace")}
    if grep:
        txt = body.decode("utf-8", "replace").lower()
        r["grep"] = {g: txt.count(g.lower()) for g in grep}
    PROBES.append(r)
    log(f"{name}: {st} acao={r['acao']} {len(body)}B {r['secs']}s")
    time.sleep(sleep)
    try:
        return json.loads(body)
    except Exception:
        return body


def fontes():
    E = "https://site.api.espn.com/apis/site/v2/sports"
    C = "https://sports.core.api.espn.com/v2/sports"
    # --- ESPN universitário (NCAAM)
    sb = probe("espn_ncaam_scoreboard", f"{E}/basketball/mens-college-basketball/scoreboard?dates=20261203&groups=50&limit=400", keep=600)
    eid = None
    if isinstance(sb, dict):
        evs = sb.get("events", [])
        log(f"  ncaam hoje: {len(evs)} jogos; com odds: {sum(1 for e in evs if e['competitions'][0].get('odds'))}")
        if evs:
            eid = evs[0]["id"]
            save("ncaam_sb_sample_event.json", strip(evs[0]))
    if eid:
        sm = probe("espn_ncaam_summary", f"{E}/basketball/mens-college-basketball/summary?event={eid}", keep=300)
        if isinstance(sm, dict):
            save("ncaam_summary_keys.json", {"keys": list(sm.keys()), "pickcenter": sm.get("pickcenter"), "predictor": sm.get("predictor"),
                                              "odds": sm.get("odds"), "winprobability_len": len(sm.get("winprobability") or [])})
        probe("espn_ncaam_core_odds", f"{C}/basketball/leagues/mens-college-basketball/events/{eid}/competitions/{eid}/odds", keep=2500)
        probe("espn_ncaam_core_predictor", f"{C}/basketball/leagues/mens-college-basketball/events/{eid}/competitions/{eid}/predictor", keep=2500)
    probe("espn_ncaam_rankings", f"{E}/basketball/mens-college-basketball/rankings", keep=300)
    probe("espn_ncaam_teams", f"{E}/basketball/mens-college-basketball/teams?groups=50&limit=500", keep=300)
    probe("espn_ncaam_team_stats", f"{E}/basketball/mens-college-basketball/teams/150/statistics", keep=300)
    probe("espn_ncaam_bpi", f"{C}/basketball/leagues/mens-college-basketball/seasons/2027/powerindex?limit=5", keep=2500)
    probe("barttorvik_json", "https://barttorvik.com/2027_team_results.json", keep=600)
    probe("barttorvik_csv", "https://barttorvik.com/2026_team_results.csv", keep=600)
    probe("espn_ncaaw_scoreboard", f"{E}/basketball/womens-college-basketball/scoreboard?dates=20261203&groups=50&limit=400", keep=300)
    probe("espn_gleague_scoreboard", f"{E}/basketball/nba-development/scoreboard?dates=20261205", keep=300)
    probe("espn_cfb_bowls", f"{E}/football/college-football/scoreboard?dates=20261212-20270120&groups=80&limit=300", keep=300)
    probe("espn_ncaa_hockey", f"{E}/hockey/mens-college-hockey/scoreboard?dates=20261205", keep=300)
    # --- ESPN tem euroliga / dardos / esports?
    probe("espn_sports_list", f"{C}?limit=200", keep=6000)
    probe("espn_basket_leagues", f"{C}/basketball/leagues?limit=200", keep=6000)
    for d in ("20261204", "20261211"):
        probe(f"espn_euroleague_{d}", f"{E}/basketball/euroleague/scoreboard?dates={d}", keep=800)
    probe("espn_darts", f"{E}/darts/pdc/scoreboard", keep=300)
    probe("espn_cricket", f"{E}/cricket/scoreboard", keep=300)
    # --- Euroliga oficial
    probe("euroleague_incrowd_E2026", "https://feeds.incrowdsports.com/provider/euroleague-feeds/v2/competitions/E/seasons/E2026/games", keep=1500)
    probe("euroleague_incrowd_U2026", "https://feeds.incrowdsports.com/provider/euroleague-feeds/v2/competitions/U/seasons/U2026/games", keep=600)
    probe("euroleague_apilive_v2", "https://api-live.euroleague.net/v2/competitions/E/seasons/E2026/games", keep=1500)
    probe("euroleague_apilive_v1", "https://api-live.euroleague.net/v1/schedules?seasonCode=E2026", keep=800)
    probe("euroleague_live_header", "https://live.euroleague.net/api/Header?gamecode=1&seasoncode=E2026", keep=800)
    probe("acb_web", "https://www.acb.com/calendario", keep=300)
    probe("fpb_web", "https://www.fpb.pt/calendario/", keep=300)
    # --- Dardos
    probe("pdc_web", "https://www.pdc.tv/", keep=300)
    probe("dartsorakel_web", "https://dartsorakel.com/", keep=300)
    probe("dartsorakel_api_rank", "https://app.dartsorakel.com/api/stats/player?rankKey=26&showStatsBreakdown=0&organStat=All&tourns=All&limit=5", keep=800)
    probe("dartsdatabase_web", "https://www.dartsdatabase.co.uk/", keep=300)
    # Sportradar "gismo" (widgets públicos; o mesmo que a PDC usa)
    SR = None
    for cli in ("pdcsrcardiff", "common"):
        for d in ("2026-12-03", "2025-12-20"):
            j = probe(f"sportradar_{cli}_darts_{d}", f"https://widgets.fn.sportradar.com/{cli}/en/Etc:UTC/gismo/sport_matches/22/{d}", keep=1500)
            try:
                for rc in j["doc"][0]["data"]["sport"]["realcategories"]:
                    for t in rc["tournaments"]:
                        for m in t.get("matches", []):
                            SR = SR or (cli, m["_id"])
            except Exception:
                pass
    if SR:
        probe("sportradar_darts_match_info", f"https://lmt.fn.sportradar.com/{SR[0]}/en/Etc:UTC/gismo/match_info/{SR[1]}", keep=1500)
        probe("sportradar_darts_match_odds", f"https://widgets.fn.sportradar.com/{SR[0]}/en/Etc:UTC/gismo/match_bookmakerodds/{SR[1]}", keep=1500)
    for sp, nm in ((2, "basket"), (109, "cs"), (110, "lol"), (111, "dota")):
        probe(f"sportradar_common_{nm}", f"https://widgets.fn.sportradar.com/common/en/Etc:UTC/gismo/sport_matches/{sp}/2026-12-03", keep=600)
    # --- Agregadores multi-desporto
    SS = None
    for host in ("https://api.sofascore.com", "https://www.sofascore.com"):
        for sp, d in (("darts", "2026-12-03"), ("darts", "2025-12-20"), ("basketball", "2026-12-03"), ("esports", "2026-12-03")):
            j = probe(f"sofascore_{host.split('//')[1].split('.')[0]}_{sp}_{d}", f"{host}/api/v1/sport/{sp}/scheduled-events/{d}", keep=800)
            if isinstance(j, dict) and j.get("events") and SS is None:
                SS = (host, j["events"][0]["id"])
    if SS:
        probe("sofascore_event_odds", f"{SS[0]}/api/v1/event/{SS[1]}/odds/1/all", keep=1500)
    for proxy in ("https://corsproxy.io/?url=", "https://api.allorigins.win/raw?url=", "https://api.codetabs.com/v1/proxy?quest="):
        probe("proxy_" + proxy.split("//")[1].split("/")[0] + "_sofascore", proxy + urllib.parse.quote("https://api.sofascore.com/api/v1/sport/darts/scheduled-events/2026-12-03", safe=""), keep=400)
    for k in ("123", "3"):
        for sp in ("Darts", "Basketball", "ESports"):
            probe(f"thesportsdb_{k}_{sp}", f"https://www.thesportsdb.com/api/v1/json/{k}/eventsday.php?d=2026-12-03&s={sp}", keep=800)
    # --- Esports
    probe("opendota_promatches", "https://api.opendota.com/api/proMatches", keep=800)
    LOLK = {"x-api-key": "0TvQnueqKa5mxJntVWt0w4LpLfEkrV1Ta8rQBb9Z"}
    probe("lolesports_schedule", "https://esports-api.lolesports.com/persisted/gw/getSchedule?hl=en-US", headers=LOLK, keep=800)
    probe("lolesports_preflight", "https://esports-api.lolesports.com/persisted/gw/getSchedule?hl=en-US", method="OPTIONS",
          headers={"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "x-api-key"}, keep=200)
    probe("liquipedia_cs_api", "https://liquipedia.net/counterstrike/api.php?action=query&meta=siteinfo&format=json&origin=*", keep=400)
    probe("hltv_matches", "https://www.hltv.org/matches", keep=300)
    probe("pandascore_noauth", "https://api.pandascore.co/csgo/matches/upcoming", keep=300)
    probe("bo3gg_matches", "https://api.bo3.gg/api/v1/matches?page[offset]=0&page[limit]=5&sort=start_date", keep=800)
    probe("vlrgg_unofficial", "https://vlrggapi.vercel.app/match?q=upcoming", keep=800)
    # --- Snooker / críquete
    probe("snooker_org", "https://api.snooker.org/?t=14&s=-1", keep=400)
    probe("cricinfo_api", "https://hs-consumer-api.espncricinfo.com/v1/pages/matches/current?lang=en&latest=true", keep=400)
    # --- Fontes de outros países
    probe("tr_nesine_bulten", "https://cdnbulten.nesine.com/api/bulten/getprebultenfull", keep=600, grep=["euroleague", "ncaa", "dart", "nba"])
    probe("tr_iddaa_basket", "https://sportsbookv2.iddaa.com/sportsbook/events?st=2&type=0&version=0", keep=600)
    probe("tr_mackolik", "https://www.mackolik.com/basketbol/canli-sonuclar", keep=300)
    probe("gr_stoiximan_api", "https://en.stoiximan.gr/api/sport/basketball/", keep=800, grep=["ncaa", "euroleague", "darts"])
    probe("cn_nowgoal", "https://www.nowgoal.com/", keep=300)
    probe("es_acb_api", "https://api2.acb.com/api/matchdata/Result/calendar?idCompetition=1&idEdition=2026", keep=400)
    # --- Mercados de previsão (CORS)
    probe("poly_gamma_events", "https://gamma-api.polymarket.com/events?series_id=10470&closed=false&limit=3", keep=400)
    probe("poly_clob_hist", "https://clob.polymarket.com/prices-history?market=1&interval=1d", keep=300)
    probe("kalshi_series", "https://api.elections.kalshi.com/trade-api/v2/series?category=Sports", keep=400)
    probe("kalshi_events_ncaamb", "https://api.elections.kalshi.com/trade-api/v2/events?series_ticker=KXNCAAMBGAME&status=open&limit=200", keep=1500)
    # --- Betano
    BG = ["ncaa", "euroliga", "euroleague", "eurocup", "dardos", "darts", "esports", "counter-strike", "league of legends", "dota", "valorant",
          "liga betclic", "acb", "andebol", "voleibol", "snooker", "críquete", "nhl", "khl", "pdc"]
    for p in ("/robots.txt", "/sitemap.xml", "/sport/basquetebol/", "/api/sport/basquetebol/", "/sport/dardos/", "/api/sport/dardos/",
              "/sport/esports/", "/api/sport/esports/", "/sport/"):
        probe("betano" + p.replace("/", "_"), "https://www.betano.pt" + p, keep=1500, grep=BG,
              headers={"Accept": "text/html,application/json", "Accept-Language": "pt-PT,pt;q=0.9"})
    save("probes.json", PROBES)


# ======================================================================= GITHUB (datasets abertos)
REPOS = ["sportsdataverse/hoopR-mbb-data", "sportsdataverse/hoopR-mbb-raw", "lbenz730/ncaahoopR_data", "sportsdataverse/sportsdataverse-data",
         "Comichimera/OpenDarts", "alexregii/pdc-darts-analysis", "wonderkiduk/darts_data",
         "Cito-GG/cs2-dataset", "Cito-GG/valorant-esports-dataset", "jparedesDS/hltv-scraper",
         "umutseve4/euroleague-pipeline", "egemeny13/euroleague-analytics", "giasemidis/euroleague_api", "giasemidis/euroleague_odds",
         "oddsoreven/oddsoreven", "uei77/EuroLeague-Outcome-Projection", "alibingul-dev/iddaa-scanner", "canerinciweb/bykr0g",
         "flancast90/sportsbookreview-scraper", "ovignez-hash/ncaab-march-madness-closing-odds", "machina-sports/sports-skills",
         "gingeleski/odds-portal-scraper", "tunjayoff/sofascore_scraper", "JeffSackmann/tennis_atp"]


def github():
    tok = os.environ.get("GH_TOKEN")
    H = {"Accept": "application/vnd.github+json"}
    if tok:
        H["Authorization"] = "Bearer " + tok
    out = {}
    for r in REPOS:
        o = {}
        try:
            j = get(f"https://api.github.com/repos/{r}", headers=H, tries=2)
            o.update({k: j.get(k) for k in ("pushed_at", "updated_at", "stargazers_count", "size", "default_branch", "description", "archived", "has_pages")})
            o["license"] = (j.get("license") or {}).get("spdx_id")
            br = j.get("default_branch") or "main"
            try:
                c = get(f"https://api.github.com/repos/{r}/commits?per_page=5", headers=H, tries=2)
                o["commits"] = [{"date": x["commit"]["committer"]["date"], "msg": x["commit"]["message"][:80], "author": (x["commit"]["author"] or {}).get("name")} for x in c]
            except Exception as e:
                o["commits"] = str(e)
            try:
                t = get(f"https://api.github.com/repos/{r}/git/trees/{br}?recursive=1", headers=H, tries=2)
                files = [(x["path"], x.get("size")) for x in t.get("tree", []) if x["type"] == "blob"]
                o["nfiles"] = len(files)
                o["truncated"] = t.get("truncated")
                data = [f for f in files if f[0].lower().endswith((".csv", ".json", ".parquet", ".rds", ".csv.gz", ".json.gz", ".sqlite", ".db", ".xlsx"))]
                o["data_files_n"] = len(data)
                o["data_files_sample"] = data[:25] + data[-15:] if len(data) > 40 else data
                o["top"] = sorted({f[0].split("/")[0] for f in files})[:40]
                # CORS de um ficheiro raw
                pick = (data or files)[-1][0] if (data or files) else "README.md"
                st, hd, body, _ = raw(f"https://raw.githubusercontent.com/{r}/{br}/{urllib.parse.quote(pick)}")
                o["raw_test"] = {"file": pick, "status": st, "acao": {k.lower(): v for k, v in hd.items()}.get("access-control-allow-origin"), "bytes": len(body), "head": body[:600].decode("utf-8", "replace")}
            except Exception as e:
                o["tree_err"] = str(e)[:100]
            try:
                rel = get(f"https://api.github.com/repos/{r}/releases?per_page=5", headers=H, tries=2)
                o["releases"] = [{"tag": x["tag_name"], "date": x["published_at"], "assets": [(a["name"], a["size"], a["updated_at"]) for a in x["assets"]][:12], "n_assets": len(x["assets"])} for x in rel]
                if rel and rel[0]["assets"]:
                    au = rel[0]["assets"][0]["browser_download_url"]
                    st, hd, body, _ = raw(au)
                    o["release_cors"] = {"url": au, "status": st, "acao": {k.lower(): v for k, v in hd.items()}.get("access-control-allow-origin"), "bytes": len(body)}
            except Exception as e:
                o["releases"] = str(e)[:100]
        except Exception as e:
            o["err"] = str(e)[:100]
        out[r] = o
        log(f"{r}: {o.get('pushed_at')} {o.get('license')} dados={o.get('data_files_n')} raw={o.get('raw_test', {}).get('acao')}")
        time.sleep(0.5)
    save("github_repos.json", out)
    # hoopR: tentar ler um ficheiro de calendário recente (para ver se traz odds)
    for u in ("https://raw.githubusercontent.com/sportsdataverse/hoopR-mbb-data/main/mbb/schedules/csv/mbb_schedule_2026.csv",
              "https://raw.githubusercontent.com/sportsdataverse/hoopR-mbb-data/main/mbb/schedules/rds/mbb_schedule_2026.rds"):
        probe("hoopr_" + u.rsplit("/", 1)[1], u, keep=3000)
    save("probes_github.json", PROBES)


# ======================================================================= ESPN NCAAM
def core_odds(league, eid):
    u = f"https://sports.core.api.espn.com/v2/sports/basketball/leagues/{league}/events/{eid}/competitions/{eid}/odds?limit=50"
    try:
        j = get(u, tries=3)
    except Exception as e:
        return {"err": str(e)[:80]}
    items = []
    for it in j.get("items", []):
        it = strip(it)
        items.append({k: it.get(k) for k in ("provider", "details", "overUnder", "spread", "moneyline", "pointSpread", "homeTeamOdds", "awayTeamOdds", "open", "close", "current")})
    return {"items": items}


def predictor(league, eid):
    u = f"https://sports.core.api.espn.com/v2/sports/basketball/leagues/{league}/events/{eid}/competitions/{eid}/predictor"
    try:
        j = get(u, tries=2)
    except Exception as e:
        return {"err": str(e)[:60]}
    out = {}
    for side in ("homeTeam", "awayTeam"):
        st = (j.get(side) or {}).get("statistics") or []
        out[side] = {s.get("name"): s.get("value") for s in st if s.get("name") in ("gameProjection", "teamChanceLoss", "teamChanceTie", "matchupQuality")}
    out["lastModified"] = j.get("lastModified")
    return out


def compact_event(ev):
    c = ev["competitions"][0]
    st = (c.get("status") or ev.get("status") or {}).get("type", {})
    cs = []
    for t in c.get("competitors", []):
        tm = t.get("team") or {}
        rk = (t.get("curatedRank") or {}).get("current")
        cs.append({"ha": t.get("homeAway"), "id": t.get("id"), "ab": tm.get("abbreviation"), "name": tm.get("shortDisplayName"),
                   "conf": tm.get("conferenceId"), "score": t.get("score"), "winner": t.get("winner"), "rank": rk})
    return {"id": ev["id"], "date": ev.get("date"), "done": st.get("completed"), "st": st.get("name"), "neutral": c.get("neutralSite"),
            "conf": c.get("conferenceCompetition"), "type": (ev.get("season") or {}).get("type"), "notes": [n.get("headline") for n in c.get("notes", [])][:2],
            "cs": cs, "odds": strip(c.get("odds")) if c.get("odds") else None}


def has_ml(e):
    for o in e.get("odds") or []:
        if (o.get("homeTeamOdds") or {}).get("moneyLine") is not None:
            return True
        ml = o.get("moneyline") or {}
        if ml.get("home"):
            return True
    return False


def ncaam(a, b, future_to=None, n_pred=0, league="mens-college-basketball"):
    E = f"https://site.api.espn.com/apis/site/v2/sports/basketball/{league}"
    evs = {}
    for d in daterange(a, b):
        if left() < 600:
            log("sem tempo nos scoreboards")
            break
        try:
            j = get(f"{E}/scoreboard?dates={d}&groups=50&limit=400")
        except Exception as e:
            log(f"sb falhou {d} {e}")
            continue
        for ev in j.get("events", []):
            evs[ev["id"]] = compact_event(ev)
        time.sleep(0.05)
    done = [e for e in evs.values() if e["done"]]
    with_ml = [e for e in done if has_ml(e)]
    with_any = [e for e in done if e["odds"]]
    log(f"jogos {len(evs)} acabados {len(done)} com odds {len(with_any)} com moneyline {len(with_ml)}")
    save("events.json", evs)
    if future_to:
        fut = {}
        for d in daterange((D.datetime.strptime(b, "%Y%m%d") + D.timedelta(days=1)).strftime("%Y%m%d"), future_to):
            if left() < 400:
                break
            try:
                j = get(f"{E}/scoreboard?dates={d}&groups=50&limit=400")
                fut[d] = [{"id": e["id"], "name": e.get("shortName"), "date": e.get("date"), "odds": bool(e["competitions"][0].get("odds"))} for e in j.get("events", [])]
            except Exception as e:
                fut[d] = {"err": str(e)[:60]}
            time.sleep(0.05)
        save("future.json", fut)
        log(f"futuro {len(fut)} dias, {sum(len(v) for v in fut.values() if isinstance(v, list))} jogos")
    if n_pred:
        pr = {}
        sample = done[:]
        random.seed(3)
        random.shuffle(sample)
        for e in sample[:n_pred]:
            if left() < 500:
                break
            pr[e["id"]] = predictor(league, e["id"])
            time.sleep(0.04)
        save("predictor.json", pr)
        log(f"predictor {len(pr)}")
    # odds do core para jogos acabados sem moneyline no scoreboard (amostra aleatória)
    need = [e for e in done if not has_ml(e)]
    random.seed(7)
    random.shuffle(need)
    co = {}
    for e in need:
        if left() < 150:
            break
        co[e["id"]] = core_odds(league, e["id"])
        if len(co) % 300 == 0:
            log(f"core odds {len(co)} ({int(time.time()-T0)}s)")
            save("core_odds.json", co)
        time.sleep(0.04)
    save("core_odds.json", co)
    log(f"core odds total {len(co)} de {len(need)}")


def bpi():
    u = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/seasons/2027/powerindex?limit=400"
    try:
        save("bpi.json", strip(get(u)))
        log("bpi ok")
    except Exception as e:
        log(f"bpi falhou {e}")


# ======================================================================= EUROLIGA + DARDOS (sportradar)
def euro():
    out = {}
    for comp, seasons in (("E", ("E2023", "E2024", "E2025", "E2026")), ("U", ("U2024", "U2025", "U2026"))):
        for s in seasons:
            j = None
            for u in (f"https://api-live.euroleague.net/v2/competitions/{comp}/seasons/{s}/games",):
                try:
                    j = get(u)
                    break
                except Exception as e:
                    log(f"falhou {u} {e}")
            if j is None:
                continue
            data = j.get("data", j) if isinstance(j, dict) else j
            if s == "E2026":
                save("euro_raw_sample.json", data[:2] if isinstance(data, list) else data)
            games = []
            for g in data if isinstance(data, list) else []:
                lo, ro = g.get("local") or {}, g.get("road") or {}
                rd = g.get("round")
                ph = g.get("phaseType")
                games.append({"code": g.get("gameCode") or g.get("code"), "date": g.get("utcDate") or g.get("date"),
                              "round": rd.get("round") if isinstance(rd, dict) else rd, "phase": ph.get("code") if isinstance(ph, dict) else ph,
                              "played": g.get("played"), "h": (lo.get("club") or {}).get("code"), "a": (ro.get("club") or {}).get("code"),
                              "hs": lo.get("score"), "as": ro.get("score")})
            out[s] = games
            log(f"{s}: {len(games)} jogos, jogados {sum(1 for g in games if g['played'])}")
            time.sleep(0.5)
    save("euro_games.json", out)
    # dardos: sportradar gismo, dias do último Mundial e da época atual
    dd = {}
    days = list(daterange("20251211", "20260104")) + list(daterange("20260201", "20260530"))[::3] + list(daterange("20261101", "20261203")) + list(daterange("20261204", "20270105"))
    for cli in ("pdcsrcardiff", "common"):
        ok = 0
        for d in days:
            if left() < 120:
                break
            iso = f"{d[:4]}-{d[4:6]}-{d[6:]}"
            try:
                j = get(f"https://widgets.fn.sportradar.com/{cli}/en/Etc:UTC/gismo/sport_matches/22/{iso}", tries=2)
            except Exception as e:
                dd[f"{cli}:{d}"] = {"err": str(e)[:60]}
                if not ok and len([k for k in dd if k.startswith(cli)]) > 4:
                    break
                continue
            ok += 1
            ms = []
            try:
                for rc in j["doc"][0]["data"]["sport"]["realcategories"]:
                    for t in rc["tournaments"]:
                        for m in t.get("matches", []):
                            ms.append({"id": m.get("_id"), "t": t.get("name"), "time": (m.get("_dt") or {}).get("uts"), "status": (m.get("status") or {}).get("name"),
                                       "home": ((m.get("teams") or {}).get("home") or {}).get("name"), "away": ((m.get("teams") or {}).get("away") or {}).get("name"),
                                       "result": m.get("result"), "periods": m.get("periods")})
            except Exception as e:
                ms = {"parse": str(e)[:60], "keys": list(j.keys())[:10]}
            dd[f"{cli}:{d}"] = ms
            time.sleep(0.15)
        log(f"sportradar {cli}: {ok} dias")
        if ok > 10:
            break
    save("darts_sportradar.json", dd)


# ======================================================================= POLYMARKET
GB = "https://gamma-api.polymarket.com"
BADQ = ("map ", "game 1", "game 2", "game 3", "o/u", "spread", "handicap", "total", "set ", "1st", "first", "kills", "leg ")


def pick_market(ms):
    ml = [m for m in ms if m.get("sportsMarketType") == "moneyline"]
    if ml:
        return ml[0]
    for m in ms:
        q = (m.get("question") or "").lower()
        try:
            oc = json.loads(m.get("outcomes") or "[]")
        except Exception:
            oc = []
        if len(oc) == 2 and not any(b in q for b in BADQ):
            return m
    return None


def weeks(a, b):
    d, e = D.datetime.fromisoformat(a), D.datetime.fromisoformat(b)
    while d < e:
        n = min(d + D.timedelta(days=7), e)
        yield d.strftime("%Y-%m-%dT00:00:00Z"), n.strftime("%Y-%m-%dT00:00:00Z")
        d = n


THREE = set()


def poly(cfg, cap_hist):
    evs = []
    seen = set()
    upcoming = {}
    for code, (ser, windows) in cfg.items():
        n = 0
        for (wa, wb) in windows:
            for a_iso, b_iso in weeks(wa, wb):
                off = 0
                while off < 2500:
                    u = f"{GB}/events?series_id={ser}&closed=true&limit=50&offset={off}&end_date_min={a_iso}&end_date_max={b_iso}"
                    try:
                        page = get(u)
                    except Exception as e:
                        log(f"p falhou {code} {a_iso} {off} {e}")
                        break
                    for e in page:
                        if e["id"] in seen:
                            continue
                        seen.add(e["id"])
                        allm = e.get("markets", [])
                        m = pick_market(allm)
                        if not m:
                            continue
                        KK = ("question", "groupItemTitle", "outcomes", "outcomePrices", "volume", "gameStartTime", "clobTokenIds", "sportsMarketType", "closed", "umaResolutionStatus")
                        keep = {k: m.get(k) for k in KK}
                        extra_m = [{k: x.get(k) for k in KK} for x in allm if x.get("sportsMarketType") == "moneyline"] if code in THREE else []
                        evs.append({"code": code, **{k: e.get(k) for k in ("id", "title", "slug", "startTime", "endDate", "volume", "liquidity", "closed", "score")},
                                    "nmk": len(allm), "smt": sorted({x.get("sportsMarketType") or "" for x in allm}), "m": keep, "ms": extra_m})
                        n += 1
                    if len(page) < 50:
                        break
                    off += 50
                    time.sleep(0.12)
        try:
            up = []
            off = 0
            while off < 1000:
                page = get(f"{GB}/events?series_id={ser}&closed=false&active=true&limit=50&offset={off}")
                for e in page:
                    m = pick_market(e.get("markets", []))
                    up.append({"title": e.get("title"), "startTime": e.get("startTime"), "volume": e.get("volume"), "liquidity": e.get("liquidity"),
                               "price": m.get("outcomePrices") if m else None, "outcomes": m.get("outcomes") if m else None})
                if len(page) < 50:
                    break
                off += 50
            upcoming[code] = up
        except Exception as e:
            upcoming[code] = {"err": str(e)[:80]}
        log(f"p {code}: fechados {n}, abertos {len(upcoming[code]) if isinstance(upcoming[code], list) else upcoming[code]}")
    save("poly_events.json", evs)
    save("poly_upcoming.json", upcoming)
    hist = {}
    by = {}
    for e in evs:
        by.setdefault(e["code"], []).append(e)
    order = []
    random.seed(11)
    for code, L in by.items():
        cap = cap_hist.get(code, cap_hist.get("_", 400))
        if len(L) > cap:
            L = random.sample(L, cap)
        order += L
    random.shuffle(order)
    k = 0
    for e in order:
        if left() < 90:
            log("p sem tempo")
            break
        for m in (e.get("ms") or [e["m"]]):
            try:
                st = str(m.get("gameStartTime") or e.get("startTime")).replace(" ", "T").replace("Z", "+00:00")
                if st.endswith("+00"):
                    st += ":00"
                t0 = int(D.datetime.fromisoformat(st).timestamp())
                tok = json.loads(m["clobTokenIds"])[0]
            except Exception:
                continue
            try:
                h = get(f"https://clob.polymarket.com/prices-history?market={tok}&startTs={t0 - 30*3600}&endTs={t0 + 1800}&fidelity=30")
                hist[tok] = h.get("history", [])
            except Exception as ex:
                hist[tok] = {"err": str(ex)[:80]}
            time.sleep(0.04)
        k += 1
        time.sleep(0.05)
        if k % 400 == 0:
            log(f"hist {k} ({int(time.time()-T0)}s)")
            save("poly_prices.json", hist)
    save("poly_prices.json", hist)
    log(f"hist total {k}")


# ======================================================================= KALSHI
KB = "https://api.elections.kalshi.com/trade-api/v2"
KW = ("NCAAMB", "NCAAB", "CBB", "EUROLEAGUE", "EUROCUP", "ACB", "DART", "PDC", "CS2", "CSGO", "LOL", "LEAGUEOFLEGENDS", "DOTA", "VALORANT",
      "ESPORT", "KHL", "SHL", "HANDBALL", "VOLLEY", "CRICKET", "IPL", "T20", "SNOOKER", "NCAAF", "CFB", "GLEAGUE", "AHL", "NCAAH", "BASKETBALL", "BBL")


def trim_candle(c):
    o = {"t": c.get("end_period_ts")}
    for sub in ("price", "yes_bid", "yes_ask"):
        s = c.get(sub) or {}
        for kk in ("close_dollars", "close", "previous_dollars"):
            if s.get(kk) is not None:
                o[sub[:5] + "_" + kk] = s[kk]
    for kk in ("volume_fp", "volume"):
        if c.get(kk) is not None:
            o[kk] = c[kk]
    return o


def kalshi(KW=KW):
    allser = []
    for u in (f"{KB}/series?category=Sports", f"{KB}/series"):
        try:
            allser = get(u).get("series", [])
        except Exception as e:
            log(f"series falhou {u} {e}")
        if allser:
            break
    log(f"series total {len(allser)}")
    match = [s for s in allser if any(k in (s.get("ticker") or "").upper() for k in KW)]
    save("kalshi_series_match.json", [{k: s.get(k) for k in ("ticker", "title", "category", "frequency", "tags")} for s in match])
    games = [s["ticker"] for s in match if any(w in s["ticker"].upper() for w in ("GAME", "MATCH", "FIGHT"))]
    log(f"series candidatas {len(match)}; de jogo: {games}")
    mn = int(D.datetime(2026, 10, 1, tzinfo=D.timezone.utc).timestamp())
    mx = int(NOW.timestamp())
    mkts = {}
    openc = {}
    for s in games:
        cur, n = "", 0
        while True:
            u = f"{KB}/markets?series_ticker={s}&status=settled&limit=1000&min_close_ts={mn}&max_close_ts={mx}" + (f"&cursor={cur}" if cur else "")
            try:
                j = get(u)
            except Exception as e:
                log(f"k falhou {s} {e}")
                break
            for m in j.get("markets", []):
                mkts[m["ticker"]] = {k: m.get(k) for k in ("ticker", "event_ticker", "title", "yes_sub_title", "result", "close_time",
                                                           "expected_expiration_time", "occurrence_datetime", "volume_fp", "volume", "previous_price_dollars", "status")}
                mkts[m["ticker"]]["series"] = s
                n += 1
            cur = j.get("cursor")
            if not cur or not j.get("markets"):
                break
            time.sleep(0.2)
        try:
            ev = get(f"{KB}/events?series_ticker={s}&status=open&limit=200")
            openc[s] = [{"t": e.get("event_ticker"), "title": e.get("title"), "sub": e.get("sub_title")} for e in ev.get("events", [])]
        except Exception as e:
            openc[s] = {"err": str(e)[:60]}
        log(f"k {s}: liquidados {n}, abertos {len(openc[s]) if isinstance(openc[s], list) else openc[s]}")
    save("kalshi_markets.json", mkts)
    save("kalshi_open.json", openc)
    by_ev = {}
    for m in mkts.values():
        by_ev.setdefault(m["event_ticker"], []).append(m)
    per = {}
    cand = {}
    evl = list(by_ev.items())
    random.seed(5)
    random.shuffle(evl)
    for ev, ms in evl:
        if left() < 90:
            break
        s = ms[0]["series"]
        if per.get(s, 0) >= 350:
            continue
        m = sorted(ms, key=lambda m: m["ticker"])[0]
        exp = m.get("occurrence_datetime") or m.get("expected_expiration_time") or m.get("close_time")
        try:
            te = int(D.datetime.fromisoformat(exp.replace("Z", "+00:00")).timestamp())
        except Exception:
            continue
        try:
            j = get(f"{KB}/series/{s}/markets/{m['ticker']}/candlesticks?start_ts={te - 40*3600}&end_ts={te}&period_interval=60")
            cand[m["ticker"]] = [trim_candle(c) for c in j.get("candlesticks", [])]
        except Exception as e:
            cand[m["ticker"]] = {"err": str(e)[:80]}
        per[s] = per.get(s, 0) + 1
        time.sleep(0.07)
    save("kalshi_candles.json", cand)
    log(f"cand {per}")


def extra():
    TD = "https://www.thesportsdb.com/api/v1/json/123"
    probe("tsdb_leagues_darts", f"{TD}/search_all_leagues.php?s=Darts", keep=4000)
    for d in ("2025-12-15", "2025-12-20", "2025-12-29", "2026-01-03", "2026-02-05", "2026-12-11"):
        probe(f"tsdb_darts_{d}", f"{TD}/eventsday.php?d={d}&s=Darts", keep=3000)
    probe("tsdb_leagues_esports", f"{TD}/search_all_leagues.php?s=ESports", keep=3000)
    probe("tsdb_esports_2026-11-20", f"{TD}/eventsday.php?d=2026-11-20&s=ESports", keep=2000)
    probe("tsdb_euroleague_season", f"{TD}/eventsseason.php?id=4546&s=2025-2026", keep=1500)
    # iddaa (Turquia): que desportos e competições tem, com odds e CORS
    I = "https://sportsbookv2.iddaa.com/sportsbook"
    for path in ("sports", "competitions"):
        j = probe(f"iddaa_{path}", f"{I}/{path}", keep=3000)
        if isinstance(j, dict):
            save(f"iddaa_{path}.json", j)
    cnt = {}
    for st in range(1, 40):
        try:
            st_, hd, body, _ = raw(f"{I}/events?st={st}&type=0&version=0")
            j = json.loads(body)
            evs = (j.get("data") or {}).get("events") or []
            cnt[st] = {"n": len(evs), "acao": {k.lower(): v for k, v in hd.items()}.get("access-control-allow-origin"),
                       "sample": [(e.get("hn"), e.get("an"), e.get("ci")) for e in evs[:6]], "ci": sorted({e.get("ci") for e in evs if e.get("ci")})[:80]}
        except Exception as e:
            cnt[st] = {"err": str(e)[:60]}
        time.sleep(0.3)
    save("iddaa_by_sport.json", cnt)
    log("iddaa " + str({k: v.get("n") for k, v in cnt.items()}))
    # Polymarket/Kalshi com cabeçalhos de browser (CORS) vs simples
    for nm, u in (("gamma_l100", "https://gamma-api.polymarket.com/events?series_id=10470&closed=true&limit=100"),
                  ("gamma_l50", "https://gamma-api.polymarket.com/events?series_id=10470&closed=true&limit=50"),
                  ("kalshi_series_browser", "https://api.elections.kalshi.com/trade-api/v2/series?category=Sports"),
                  ("kalshi_ncaamb_browser", "https://api.elections.kalshi.com/trade-api/v2/events?series_ticker=KXNCAAMBGAME&status=open&limit=5")):
        probe(nm, u, keep=300)
    for nm, u in (("kalshi_series_plain", "https://api.elections.kalshi.com/trade-api/v2/series?category=Sports"),):
        st, hd, body, _ = raw(u, plain=True)
        PROBES.append({"name": nm, "url": u, "status": st, "bytes": len(body), "acao": {k.lower(): v for k, v in hd.items()}.get("access-control-allow-origin")})
        log(f"{nm}: {st}")
    probe("pdc_fixtures", "https://www.pdc.tv/fixtures-results", keep=1500, grep=["world championship", "fixture", "result"])
    probe("dartsdatabase_results", "https://www.dartsdatabase.co.uk/EventResults.aspx", keep=600)
    probe("mastercaller_wc", "https://mastercaller.com/tournaments/pdc-world-darts-championship/2026", keep=600)
    save("probes_extra.json", PROBES)


# ======================================================================= RONDA 2 (o que a Betano tem)
BE = "https://www.betexplorer.com"
BE_LEAGUES = {
    "basketball": [("spain", "acb"), ("germany", "bbl"), ("europe", "euroleague"), ("europe", "eurocup")],
    "handball": [("spain", "liga-asobal"), ("germany", "bundesliga"), ("france", "starligue"), ("denmark", "herreligaen"),
                 ("norway", "eliteserien-women"), ("slovenia", "1-nlb-liga"), ("serbia", "superliga"), ("europe", "ehf-champions-league"),
                 ("europe", "european-championship")],
    "rugby-union": [("france", "top-14"), ("england", "premiership-rugby"), ("world", "united-rugby-championship"), ("europe", "champions-cup")],
    "snooker": [],
}


def be_fetch(path, name):
    import gzip
    try:
        st, hd, body, _ = raw(BE + path, headers={"Accept": "text/html", "Accept-Language": "en"})
    except Exception as e:
        log(f"be {path} ERRO {e}")
        return None, ""
    if st == 200:
        (OUT / (name + ".html.gz")).write_bytes(gzip.compress(body))
    txt = body.decode("utf-8", "replace")
    log(f"be {path}: {st} {len(body)}B odds={txt.count('data-odd')} acao={ {k.lower(): v for k, v in hd.items()}.get('access-control-allow-origin')}")
    time.sleep(1.5)
    return st, txt


def r2_betexp():
    import re
    idx = {}
    for sport, L in BE_LEAGUES.items():
        countries = sorted({c for c, _ in L}) + (["world"] if sport == "snooker" else [])
        for c in countries:
            st, txt = be_fetch(f"/{sport}/{c}/", f"idx_{sport}_{c}")
            idx[f"{sport}/{c}"] = sorted(set(re.findall(rf'href="/{sport}/{c}/([a-z0-9-]+)/"', txt)))[:200]
        for c, lg in L:
            for suf in ("", "-2025-2026", "-2024-2025"):
                if left() < 200:
                    break
                st, txt = be_fetch(f"/{sport}/{c}/{lg}{suf}/results/", f"res_{sport}_{c}_{lg}{suf}")
                if st != 200 and suf == "":
                    # tentar descobrir o slug pelo índice do país
                    cand = [x for x in idx.get(f"{sport}/{c}", []) if lg.split("-")[0] in x and not re.search(r"\d{4}", x)]
                    if cand:
                        lg2 = cand[0]
                        log(f"slug alternativo {lg} -> {lg2}")
                        be_fetch(f"/{sport}/{c}/{lg2}/results/", f"res_{sport}_{c}_{lg2}")
                        for s2 in ("-2025-2026", "-2024-2025"):
                            be_fetch(f"/{sport}/{c}/{lg2}{s2}/results/", f"res_{sport}_{c}_{lg2}{s2}")
                        break
    # snooker: torneios grandes (as páginas de torneio)
    sn = [x for x in idx.get("snooker/world", []) if any(w in x for w in ("uk-championship", "world-championship", "masters", "german-masters", "welsh-open", "world-grand-prix", "scottish-open", "english-open", "northern-ireland", "players-championship", "shoot-out", "international-championship", "british-open", "wuhan", "saudi", "tour-championship", "world-open", "championship-league"))]
    log(f"snooker torneios no índice: {sn[:40]}")
    for t in sn[:24]:
        if left() < 120:
            break
        be_fetch(f"/snooker/world/{t}/results/", f"res_snooker_world_{t}")
    save("be_index.json", idx)
    probe("oddsportal_acb", "https://www.oddsportal.com/basketball/spain/acb/results/", keep=400)
    save("probes_be.json", PROBES)


def r2_fontes():
    TD = "https://www.thesportsdb.com/api/v1/json/123"
    want = {"Basketball": ("acb", "endesa", "bbl", "german", "eurocup", "euroleague"),
            "Handball": ("asobal", "bundesliga", "starligue", "lnh", "denmark", "herre", "norw", "slovenia", "serbia", "ehf", "european"),
            "Rugby": ("top 14", "premiership", "united rugby", "urc", "champions cup", "european rugby"),
            "Snooker": ("snooker", "world", "uk", "masters")}
    found = {}
    for sp, keys in want.items():
        j = probe(f"tsdb_leagues_{sp}", f"{TD}/search_all_leagues.php?s={sp}", keep=500)
        L = (j or {}).get("countries") or [] if isinstance(j, dict) else []
        for lg in L:
            nm = (lg.get("strLeague") or "") + " " + (lg.get("strLeagueAlternate") or "")
            if any(k in nm.lower() for k in keys):
                found[lg["idLeague"]] = {"sport": sp, "name": lg.get("strLeague"), "country": lg.get("strCountry"), "season": lg.get("strCurrentSeason")}
    save("tsdb_found.json", found)
    res = {}
    for lid, info in list(found.items())[:40]:
        for nm, u in (("past", f"{TD}/eventspastleague.php?id={lid}"), ("next", f"{TD}/eventsnextleague.php?id={lid}"),
                      ("season", f"{TD}/eventsseason.php?id={lid}&s=2025-2026")):
            try:
                st, hd, body, _ = raw(u)
                j = json.loads(body) if st == 200 else {}
                ev = (j.get("events") or j.get("results") or []) if isinstance(j, dict) else []
                res[f"{lid}:{nm}"] = {"st": st, "n": len(ev), "sample": [(e.get("dateEvent"), e.get("strEvent"), e.get("intHomeScore"), e.get("intAwayScore")) for e in ev[:3]]}
            except Exception as e:
                res[f"{lid}:{nm}"] = {"err": str(e)[:60]}
            time.sleep(0.6)
    save("tsdb_events.json", res)
    log(f"tsdb ligas: {len(found)}")
    # snooker.org (pede cabeçalho X-Requested-By)
    probe("snookerorg_noheader", "https://api.snooker.org/?t=5&s=2026", keep=300)
    probe("snookerorg_header", "https://api.snooker.org/?t=5&s=2026", headers={"X-Requested-By": "MisterProbe"}, keep=600)
    probe("snookerorg_preflight", "https://api.snooker.org/?t=5&s=2026", method="OPTIONS",
          headers={"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "x-requested-by"}, keep=200)
    probe("cuetracker", "https://cuetracker.net/", keep=300)
    probe("snookerorg_web", "https://www.snooker.org/res/index.asp?template=22&season=2026", keep=300)
    probe("wst_web", "https://www.wst.tv/", keep=300)
    # ESPN rugby
    C = "https://sports.core.api.espn.com/v2/sports/rugby"
    j = probe("espn_rugby_leagues", f"{C}/leagues?limit=200", keep=200)
    lids = []
    for it in (j or {}).get("items", []) if isinstance(j, dict) else []:
        try:
            lids.append(it["$ref"].split("/leagues/")[1].split("?")[0])
        except Exception:
            pass
    names = {}
    for lid in lids[:60]:
        try:
            names[lid] = get(f"{C}/leagues/{lid}", tries=2).get("name")
        except Exception as e:
            names[lid] = str(e)[:40]
        time.sleep(0.1)
    save("espn_rugby_leagues.json", names)
    log(f"espn rugby: {names}")
    rug = {}
    for lid, nm in names.items():
        if not isinstance(nm, str) or not any(k in nm.lower() for k in ("top 14", "premiership", "united rugby", "champions cup", "challenge cup", "six nations", "pro14")):
            continue
        evs = {}
        for rng in ("20241201-20250331", "20251201-20260331", "20260901-20261203", "20261204-20270331"):
            try:
                sb = get(f"https://site.api.espn.com/apis/site/v2/sports/rugby/{lid}/scoreboard?dates={rng}&limit=500")
                for ev in sb.get("events", []):
                    c = ev["competitions"][0]
                    cs = [(t.get("homeAway"), (t.get("team") or {}).get("displayName"), t.get("score"), t.get("winner")) for t in c.get("competitors", [])]
                    evs[ev["id"]] = {"date": ev.get("date"), "rng": rng, "done": ((c.get("status") or {}).get("type") or {}).get("completed"), "cs": cs, "odds": strip(c.get("odds")) if c.get("odds") else None}
            except Exception as e:
                log(f"rugby {lid} {rng} {e}")
            time.sleep(0.2)
        done = [k for k, v in evs.items() if v["done"]]
        co = {}
        random.seed(1)
        for k in random.sample(done, min(len(done), 150)):
            co[k] = core_odds_sport("rugby", lid, k)
            time.sleep(0.05)
        rug[lid] = {"name": nm, "events": evs, "core_odds": co}
        log(f"rugby {nm}: {len(evs)} jogos, {len(done)} acabados, odds {sum(1 for v in co.values() if v.get('items'))}/{len(co)}")
    save("espn_rugby.json", rug)
    # andebol: fontes oficiais / outras
    probe("ehf_cl_web", "https://ehfcl.eurohandball.com/men/2026-27/matches/", keep=300)
    probe("hbl_web", "https://www.liquimoly-hbl.de/de/s/spielplan/", keep=300)
    probe("handball_net", "https://www.handball.net/", keep=300)
    probe("asobal_web", "https://asobal.es/", keep=300)
    probe("lnh_web", "https://www.lnh.fr/liquimoly-starligue/calendrier", keep=300)
    # basquetebol: ACB e BBL
    probe("acb_resultados", "https://www.acb.com/resultados-clasificacion/ver", keep=300)
    probe("bbl_web", "https://www.easycredit-bbl.de/spielplan", keep=300)
    probe("bbl_api_guess", "https://api.basketball-bundesliga.de/games?season=2026", keep=300)
    # iddaa: andebol (6), snooker (19), procura de râguebi
    I = "https://sportsbookv2.iddaa.com/sportsbook"
    cnt = {}
    for st in (6, 19, 12, 13, 14, 15, 17, 18, 20, 21, 22, 24, 25, 26, 27, 28, 29, 30):
        try:
            st_, hd, body, _ = raw(f"{I}/events?st={st}&type=0&version=0")
            evs = ((json.loads(body).get("data") or {}).get("events") or [])
            cnt[st] = {"n": len(evs), "sample": [(e.get("hn"), e.get("an"), e.get("ci")) for e in evs[:5]],
                       "odds_sample": [[(m.get("t"), m.get("st"), [o.get("odd") for o in m.get("o", [])]) for m in e.get("m", [])[:3]] for e in evs[:3]]}
        except Exception as e:
            cnt[st] = {"err": str(e)[:60]}
        time.sleep(0.3)
    save("iddaa_r2.json", cnt)
    save("probes_r2.json", PROBES)


def core_odds_sport(sport, league, eid):
    u = f"https://sports.core.api.espn.com/v2/sports/{sport}/leagues/{league}/events/{eid}/competitions/{eid}/odds?limit=50"
    try:
        j = get(u, tries=2)
    except Exception as e:
        return {"err": str(e)[:60]}
    return {"items": [{k: strip(it).get(k) for k in ("provider", "details", "spread", "overUnder", "homeTeamOdds", "awayTeamOdds", "drawOdds", "moneyline")} for it in j.get("items", [])]}


HB = ("12554", "12555", "12556", "12557", "12558", "12559", "12560", "12561", "12562")
POLY_R2 = {"bkbbl": ("11466", [("2026-04-01", "2026-12-03")]),
           "hbehfcl": ("12554", [("2026-08-15", "2026-12-03")]), "hbhandbold": ("12555", [("2026-08-15", "2026-12-03")]),
           "hblnh": ("12556", [("2026-08-15", "2026-12-03")]), "hbbundesliga": ("12557", [("2026-08-15", "2026-12-03")]),
           "hbnbi": ("12558", [("2026-08-15", "2026-12-03")]), "hbeliteserien": ("12559", [("2026-08-15", "2026-12-03")]),
           "hbsuperliga": ("12560", [("2026-08-15", "2026-12-03")]), "hbasobal": ("12561", [("2026-08-15", "2026-12-03")]),
           "hbhandboll": ("12562", [("2026-08-15", "2026-12-03")]),
           "rutopft": ("10841", [("2026-01-05", "2026-12-03")]), "ruprem": ("10840", [("2026-01-05", "2026-12-03")]),
           "ruurc": ("10881", [("2026-01-10", "2026-12-03")]), "rueuchamp": ("10882", [("2026-01-10", "2026-12-03")]),
           "rueuchall": ("12570", [("2026-08-08", "2026-12-03")]), "ruprod2": ("12571", [("2026-08-08", "2026-12-03")])}
KW2 = ("HANDBALL", "HBL", "EHF", "RUGBY", "TOP14", "PREMIERSHIP", "URC", "SNOOKER", "BBLGAME", "ACBGAME", "SIXNATIONS")


BE_T = {"basketball": {"spain": ["acb"], "germany": ["bbl"], "europe": ["euroleague", "eurocup"]},
        "handball": {"spain": ["liga-asobal"], "germany": ["bundesliga"], "france": ["starligue"], "denmark": ["herreligaen"],
                     "norway": ["ligaen-women"], "slovenia": ["1-nlb-lig"], "serbia": ["arkus-liga", "superliga"],
                     "europe": ["ehf-champions-league", "european-championship", "ehf-european-league"]}}


def r3_betexp():
    import re
    global BE_SLEEP
    seen_pages = set()
    got = {}

    def fetch(path, name):
        for i in range(3):
            st, txt = be_fetch(path, name)
            if st != 429:
                return st, txt
            time.sleep(30 + 30 * i)
        return st, txt

    for sport, C in BE_T.items():
        for c, keys in C.items():
            if left() < 300:
                break
            st, txt = fetch(f"/{sport}/{c}/", f"idx2_{sport}_{c}")
            slugs = sorted(set(re.findall(rf'href="/{sport}/{c}/([a-z0-9-]+)/"', txt)))
            got[f"{sport}/{c}"] = slugs
            for key in keys:
                bases = [x for x in slugs if key in x and not re.search(r"\d{4}", x) and "women" not in x.replace("ligaen-women", "") and not x.startswith("2-")
                         and "u1" not in x and "u2" not in x and "cup" not in x]
                if key == "bundesliga":
                    bases = [x for x in bases if x == "bundesliga"] or bases[:1]
                yearly = [x for x in slugs if key in x and re.search(r"-(2025-2026|2024-2025|2026|2025)$", x) and "women" not in x.replace("ligaen-women", "")
                          and not x.startswith("2-") and "u1" not in x and "u2" not in x and "cup" not in x and "qualif" not in x]
                if key == "bundesliga":
                    yearly = [x for x in yearly if x.startswith("bundesliga-")]
                pages = [b for b in bases[:2]] + yearly[-4:]
                log(f"{sport}/{c}/{key}: {pages}")
                for pg in pages:
                    if left() < 200:
                        break
                    path = f"/{sport}/{c}/{pg}/results/"
                    if path in seen_pages:
                        continue
                    seen_pages.add(path)
                    st, txt = fetch(path, f"r3_{sport}_{c}_{pg}")
                    stages = sorted(set(re.findall(r'\?stage=([A-Za-z0-9]+)', txt)))
                    for sg in stages:
                        if left() < 200:
                            break
                        fetch(f"{path}?stage={sg}", f"r3_{sport}_{c}_{pg}_st{sg}")
                        time.sleep(3)
                    time.sleep(3)
    save("be_index2.json", got)


def r3_rugby():
    L = {"267979": "Gallagher Prem", "270557": "URC", "270559": "Top 14", "271937": "Champions Cup", "272073": "Challenge Cup", "180659": "Six Nations"}
    months = [f"{y}{m:02d}" for y, ms in ((2024, range(9, 13)), (2025, range(1, 13)), (2026, range(1, 13)), (2027, range(1, 4))) for m in ms]
    rug = {}
    for lid, nm in L.items():
        evs = {}
        for ym in months:
            try:
                sb = get(f"https://site.api.espn.com/apis/site/v2/sports/rugby/{lid}/scoreboard?dates={ym}&limit=500")
                for ev in sb.get("events", []):
                    c = ev["competitions"][0]
                    cs = [(t.get("homeAway"), (t.get("team") or {}).get("displayName"), t.get("score"), t.get("winner")) for t in c.get("competitors", [])]
                    evs[ev["id"]] = {"date": ev.get("date"), "done": ((c.get("status") or {}).get("type") or {}).get("completed"), "cs": cs, "odds": strip(c.get("odds")) if c.get("odds") else None}
            except Exception as e:
                log(f"rugby {lid} {ym} {e}")
            time.sleep(0.15)
        rug[lid] = {"name": nm, "events": evs}
        log(f"rugby {nm}: {len(evs)} jogos, acabados {sum(1 for v in evs.values() if v['done'])}, com odds no scoreboard {sum(1 for v in evs.values() if v['odds'])}")
    save("espn_rugby_events.json", rug)
    co = {}
    for lid, R in rug.items():
        done = [k for k, v in R["events"].items() if v["done"]]
        for k in done:
            if left() < 200:
                break
            co[f"{lid}:{k}"] = core_odds_sport("rugby", lid, k)
            time.sleep(0.04)
        log(f"odds {R['name']}: {sum(1 for kk, v in co.items() if kk.startswith(lid + ':') and v.get('items'))}/{len(done)}")
        save("espn_rugby_odds.json", co)
    save("espn_rugby_odds.json", co)
    # snooker: repositório snooker-elo (dados diários no GitHub)
    H = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GH_TOKEN"):
        H["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    try:
        t = get("https://api.github.com/repos/Nathan-S2306/snooker-elo/git/trees/main?recursive=1", headers=H)
        files = [(x["path"], x.get("size")) for x in t.get("tree", []) if x["type"] == "blob"]
        save("snooker_elo_tree.json", files)
        log(f"snooker-elo: {len(files)} ficheiros")
        for pth, sz in files:
            if pth.endswith((".csv", ".json")) and (sz or 0) < 30_000_000 and any(w in pth for w in ("match", "result", "pred", "eval", "rating", "docs/data")):
                st, hd, body, _ = raw("https://raw.githubusercontent.com/Nathan-S2306/snooker-elo/main/" + urllib.parse.quote(pth))
                if st == 200:
                    (OUT / ("snk_" + pth.replace("/", "__"))).write_bytes(body)
                    log(f"  guardado {pth} {len(body)}B acao={ {k.lower(): v for k, v in hd.items()}.get('access-control-allow-origin')}")
    except Exception as e:
        log(f"snooker-elo falhou {e}")
    probe("snookerorg_header2", "https://api.snooker.org/?t=5&s=2026", headers={"X-Requested-By": "MisterProbe"}, keep=600)
    probe("tsdb_snooker_day", "https://www.thesportsdb.com/api/v1/json/123/eventsday.php?d=2026-11-29&s=Snooker", keep=1500)
    save("probes_r3.json", PROBES)


# ======================================================================= PARTES
FALL = ("2026-09-01", "2026-12-03")
POLY_A = {"cbb": ("10470", [("2025-11-01", "2026-04-10"), ("2026-10-25", "2026-12-03")]),
          "cfb": ("12756", [("2026-09-01", "2026-12-03")]),
          "ncaahockey": ("12959", [FALL])}
POLY_B = {"euroleague": ("10371", [("2026-02-14", "2026-06-01"), FALL]), "bkeurocup": ("11884", [FALL]), "bkligend": ("10878", [("2026-01-09", "2026-06-20"), FALL]),
          "bkcl": ("10879", [FALL]), "bkvtb": ("11465", [FALL]), "bknbl": ("10876", [FALL]),
          "khl": ("10700", [FALL]), "shl": ("10695", [FALL]), "ahl": ("10699", [FALL]),
          "hbehfcl": ("12554", [FALL]), "vbcl": ("11929", [FALL]), "vbsuperlega": ("11920", [FALL])}
POLY_C = {"cs2": ("10310", [FALL]), "lol": ("10311", [FALL]), "dota2": ("10309", [FALL]), "val": ("10369", [FALL]),
          "pdcdarts": ("12754", [("2026-08-01", "2026-12-03")]), "darts2": ("12755", [("2026-08-01", "2026-12-03")]),
          "crint": ("10528", [FALL]), "t20": ("10445", [FALL])}

try:
    if PART == "fontes":
        fontes()
    elif PART == "github":
        github()
    elif PART == "ncaam_a":
        ncaam("20241104", "20250407")
    elif PART == "ncaam_b":
        ncaam("20251103", "20260406")
    elif PART == "ncaam_c":
        bpi()
        ncaam("20261102", "20261202", future_to="20270316", n_pred=700)
    elif PART == "euro":
        euro()
    elif PART == "poly_a":
        poly(POLY_A, {"cbb": 1800, "_": 400})
    elif PART == "poly_b":
        poly(POLY_B, {"_": 300})
    elif PART == "poly_c":
        poly(POLY_C, {"_": 450})
    elif PART == "kalshi":
        kalshi()
    elif PART == "extra":
        extra()
    elif PART == "r3_rugby":
        r3_rugby()
    elif PART == "r3_betexp":
        r3_betexp()
    elif PART == "r2_fontes":
        r2_fontes()
    elif PART == "r2_betexp":
        r2_betexp()
    elif PART == "r2_poly":
        THREE.update(k for k in POLY_R2 if k.startswith(("hb", "ru")))
        poly(POLY_R2, {"_": 400})
    elif PART == "r2_kalshi":
        kalshi(KW2)
finally:
    log(f"fim {PART} {int(time.time()-T0)}s")
    (OUT / "log.txt").write_text("\n".join(LOG))
