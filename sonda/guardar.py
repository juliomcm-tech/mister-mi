"""Estudo (só leitura): estrutura e calibração do Polymarket noutros desportos + sonda Kalshi."""
import urllib.request, pathlib, json, time, datetime as D
UA = "MisterMi/1.0 (+https://github.com/juliomcm-tech/mister-mi)"
out = pathlib.Path("amostras/poly2"); out.mkdir(parents=True, exist_ok=True)
T0 = time.time()
def get(u):
    err = None
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=30) as r:
                return json.loads(r.read())
        except Exception as e:
            err = e; time.sleep(1.5)
    raise err
log = []
SER = {"nba": 10345, "nfl": 12185, "nhl": 10346, "ufc": 38, "atp": 10365, "wta": 10366, "euroleague": 10371}
for code, ser in SER.items():
    evs = []
    for closed in ("true", "false"):
        off = 0
        while off < 1500:
            u = f"https://gamma-api.polymarket.com/events?series_id={ser}&closed={closed}&limit=50&offset={off}&end_date_min=2026-11-12T00:00:00Z&end_date_max=2026-12-09T00:00:00Z"
            try: page = get(u)
            except Exception as e: log.append(f"falhou {code} {closed} {off} {e}"); break
            for e in page:
                e["markets"] = [{k: m.get(k) for k in ("question", "groupItemTitle", "outcomes", "outcomePrices", "volume", "gameStartTime", "clobTokenIds",
                                                      "sportsMarketType", "line", "closed", "slug")} for m in e.get("markets", [])]
                evs.append({k: e.get(k) for k in ("id", "title", "slug", "startTime", "endDate", "volume", "closed", "score", "seriesSlug", "markets")})
            log.append(f"ok {code} {closed} {off} {len(page)}")
            if len(page) < 50: break
            off += 50; time.sleep(0.2)
    (out / f"ev_{code}.json").write_text(json.dumps(evs))
# preços antes do jogo do mercado moneyline (calibração), com limite de tempo
hist = {}
for code in SER:
    evs = json.loads((out / f"ev_{code}.json").read_text())
    for e in evs:
        if time.time() - T0 > 22 * 60: break
        if not e.get("closed"): continue
        for m in e["markets"]:
            if m.get("sportsMarketType") != "moneyline": continue
            try:
                t0 = int(D.datetime.fromisoformat(str(m.get("gameStartTime") or e["startTime"]).replace(" ", "T").replace("+00", "+00:00").replace("Z", "+00:00")).timestamp())
                tok = json.loads(m["clobTokenIds"])[0]
                if tok in hist: continue
                h = get(f"https://clob.polymarket.com/prices-history?market={tok}&startTs={t0 - 8*3600}&endTs={t0}&fidelity=60")
                hist[tok] = h.get("history", [])
                time.sleep(0.08)
            except Exception as ex:
                log.append(f"hist falhou {code} {ex}")
    (out / "prices.json").write_text(json.dumps(hist))
log.append(f"precos {len(hist)}")
# Kalshi (só leitura, sem chave)
for name, u in [("kalshi_series_sports", "https://api.elections.kalshi.com/trade-api/v2/series?category=Sports"),
                ("kalshi_nba", "https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KXNBAGAME&status=settled&limit=20"),
                ("kalshi_epl", "https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KXEPLGAME&status=settled&limit=20"),
                ("kalshi_events_open", "https://api.elections.kalshi.com/trade-api/v2/events?status=open&limit=50&with_nested_markets=true")]:
    try: (out / f"{name}.json").write_text(json.dumps(get(u))); log.append(f"ok {name}")
    except Exception as e: log.append(f"falhou {name} {e}")
(out / "log.txt").write_text("\n".join(log)); print("\n".join(log[-12:]))
