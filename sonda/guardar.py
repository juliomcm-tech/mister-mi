import urllib.request, pathlib, json, time
UA = "MisterMi/1.0 (+https://github.com/juliomcm-tech/mister-mi)"
out = pathlib.Path("amostras/poly"); out.mkdir(parents=True, exist_ok=True)
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=30) as r:
        return r.read()
log = []
def save(name, u):
    try:
        b = get(u); (out / name).write_bytes(b); log.append(f"ok {name} {len(b)} {u}")
        return json.loads(b)
    except Exception as e:
        log.append(f"falhou {name} {e} {u}"); return None
sports = save("sports.json", "https://gamma-api.polymarket.com/sports")
save("tags_soccer.json", "https://gamma-api.polymarket.com/events?tag_slug=soccer&closed=true&limit=5")
want = {"epl", "lal", "sea", "bun", "fl1", "ucl", "uel", "efl", "ere", "por", "uecl", "bl2", "elc", "itsb", "ser", "spl"}
if isinstance(sports, list):
    for s in sports:
        code = str(s.get("sport", "")).lower()
        ser = s.get("series")
        if not ser: continue
        if code in want or len(want) == 0:
            for closed in ("true", "false"):
                save(f"ev_{code}_{closed}.json", f"https://gamma-api.polymarket.com/events?series_id={ser}&closed={closed}&limit=500&order=startDate&ascending=false")
                time.sleep(0.4)
(out / "log.txt").write_text("\n".join(log))
print("\n".join(log))
