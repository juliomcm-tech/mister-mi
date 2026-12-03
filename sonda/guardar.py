import urllib.request, pathlib, json, time, datetime as D
UA = "MisterMi/1.0 (+https://github.com/juliomcm-tech/mister-mi)"
out = pathlib.Path("amostras/poly"); out.mkdir(parents=True, exist_ok=True)
def get(u):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=30) as r:
                return json.loads(r.read())
        except Exception as e:
            err = e; time.sleep(1.5)
    raise err
log, events = [], []
# variantes para descobrir o que o servidor aceita
for u in ["https://gamma-api.polymarket.com/events?tag_slug=soccer&closed=true&limit=50",
          "https://gamma-api.polymarket.com/events?tag_slug=soccer&closed=true&limit=20&offset=20&end_date_min=2026-11-18T00:00:00Z",
          "https://gamma-api.polymarket.com/events?tag_slug=soccer&closed=true&limit=5&end_date_min=2026-11-18T00:00:00Z",
          "https://gamma-api.polymarket.com/events?series_id=10188&limit=5",
          "https://gamma-api.polymarket.com/events?tag_id=82&closed=true&limit=5",
          "https://gamma-api.polymarket.com/events?tag_slug=epl&closed=true&limit=5"]:
    try: r = get(u); log.append(f"variante ok {len(r)} {u}")
    except Exception as e: log.append(f"variante falhou {e} {u}")
seen = set()
for closed in ("true", "false"):
    off = 0
    while off < 3000:
        u = f"https://gamma-api.polymarket.com/events?tag_slug=soccer&closed={closed}&limit=50&offset={off}&end_date_min=2026-11-18T00:00:00Z"
        try:
            page = get(u)
        except Exception as e:
            log.append(f"falhou soccer {closed} {off} {e}"); break
        for e in page:
            if e.get("id") not in seen:
                seen.add(e.get("id")); e["_league"] = e.get("seriesSlug"); events.append(e)
        log.append(f"ok soccer {closed} {off} {len(page)}")
        if len(page) < 50: break
        off += 50
        time.sleep(0.3)
# guardar o essencial
slim = []
for e in events:
    ms = []
    for m in e.get("markets", []):
        ms.append({k: m.get(k) for k in ("question", "groupItemTitle", "outcomes", "outcomePrices", "volume", "volumeNum", "gameStartTime",
                                         "clobTokenIds", "sportsMarketType", "closed", "lastTradePrice", "bestBid", "bestAsk", "slug")})
    slim.append({k: e.get(k) for k in ("id", "title", "slug", "startTime", "eventDate", "endDate", "volume", "openInterest", "closed", "score", "_league")} | {"markets": ms})
(out / "events.json").write_text(json.dumps(slim))
log.append(f"eventos {len(slim)}")
# preço antes do jogo: histórico do token «Yes» de cada mercado, nas 30 h antes do início
hist = {}
n = 0
for e in slim:
    for m in e["markets"]:
        try:
            gst = m.get("gameStartTime")
            if not gst: continue
            t0 = int(D.datetime.fromisoformat(gst.replace(" ", "T").replace("+00", "+00:00")).timestamp())
            if t0 < 1795046400 or t0 > 1796688000: continue   # 19/11/2026 a 08/12/2026
            tok = json.loads(m["clobTokenIds"])[0]
            if tok in hist: continue
            h = get(f"https://clob.polymarket.com/prices-history?market={tok}&startTs={t0 - 30*3600}&endTs={t0 + 600}&fidelity=60")
            hist[tok] = h.get("history", [])
            n += 1
            time.sleep(0.12)
        except Exception as ex:
            log.append(f"hist falhou {m.get('slug')} {ex}")
(out / "history.json").write_text(json.dumps(hist))
log.append(f"historicos {n}")
(out / "log.txt").write_text("\n".join(log))
print("\n".join(log[-40:]))
