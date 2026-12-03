import json, os, urllib.request, gzip
OUT = 'amostras/arbitros'; os.makedirs(OUT, exist_ok=True)
res = {}
for code, ser in {"bkligend": 10878, "bkbbl": 11466, "rutopft": 10841, "ruprem": 10840, "ruurc": 10881, "rueuchamp": 10882}.items():
    try:
        req = urllib.request.Request(f"https://gamma-api.polymarket.com/events?series_id={ser}&closed=false&limit=10", headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=30) as r:
            b = r.read(); b = gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
        ev = json.loads(b)
        main = [e for e in ev if " - " not in e.get("title", "")][:2]
        res[code] = [{"title": e["title"], "slug": e.get("slug"), "startTime": e.get("startTime"), "markets": [{k: m.get(k) for k in ("question", "groupItemTitle", "sportsMarketType", "outcomes", "outcomePrices", "bestBid", "bestAsk", "volume", "line", "gameStartTime", "closed")} for m in e.get("markets", [])][:12]} for e in main]
    except Exception as e:
        res[code] = str(e)
json.dump(res, open(f"{OUT}/novas_series.json", "w"), indent=1)
