import urllib.request, pathlib, json, time
UA = "MisterMi/1.0 (+https://github.com/juliomcm-tech/mister-mi)"
out = pathlib.Path("amostras/poly"); out.mkdir(parents=True, exist_ok=True)
def get(u):
    err = None
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=30) as r:
                return json.loads(r.read())
        except Exception as e:
            err = e; time.sleep(1.5)
    raise err
log, events, seen = [], [], set()
SERIES = {"epl": 10188, "elc": 10355, "lal": 10193, "es2": 10672, "sea": 10203, "itsb": 10676, "bun": 10194, "bl2": 10670,
          "fl1": 10195, "fr2": 10675, "ere": 10286, "por": 10330, "ucl": 10204, "uel": 10209, "conl": 10673}
for code, ser in SERIES.items():
    for closed in ("true", "false"):
        off = 0
        while off < 2000:
            u = (f"https://gamma-api.polymarket.com/events?series_id={ser}&closed={closed}&limit=50&offset={off}"
                 f"&end_date_min=2026-11-19T00:00:00Z&end_date_max=2026-12-08T00:00:00Z")
            try:
                page = get(u)
            except Exception as e:
                log.append(f"falhou {code} {closed} {off} {e}"); break
            for e in page:
                if e.get("id") in seen: continue
                seen.add(e.get("id"))
                ms = [{k: m.get(k) for k in ("question", "groupItemTitle", "outcomes", "outcomePrices", "volume", "gameStartTime",
                                              "clobTokenIds", "sportsMarketType", "closed", "lastTradePrice", "slug")} for m in e.get("markets", [])]
                events.append({k: e.get(k) for k in ("id", "title", "slug", "startTime", "endDate", "volume", "closed", "score", "seriesSlug")} | {"_code": code, "markets": ms})
            log.append(f"ok {code} {closed} {off} {len(page)}")
            if len(page) < 50: break
            off += 50
            time.sleep(0.25)
(out / "events_series.json").write_text(json.dumps(events))
log.append(f"eventos {len(events)}")
(out / "log.txt").write_text("\n".join(log))
print("\n".join(log[-10:]))
