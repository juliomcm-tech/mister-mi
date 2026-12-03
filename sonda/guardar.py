import urllib.request, pathlib, json, time, datetime as D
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
toks = json.load(open("sonda/tokens.json")); hist = {}; log = []
t_start = time.time()
for t in toks:
    if t["tok"] in hist: continue
    if time.time() - t_start > 25 * 60: log.append("parou por tempo"); break
    try:
        t0 = int(D.datetime.fromisoformat(t["gst"].replace(" ", "T").replace("+00", "+00:00").replace("Z", "+00:00")).timestamp())
        h = get(f"https://clob.polymarket.com/prices-history?market={t['tok']}&startTs={t0 - 26*3600}&endTs={t0 + 300}&fidelity=60")
        hist[t["tok"]] = h.get("history", [])
    except Exception as e:
        log.append(f"falhou {t['tok'][:12]} {e}")
    time.sleep(0.1)
(out / "prices.json").write_text(json.dumps(hist))
log.append(f"precos {len(hist)} de {len(toks)}")
(out / "log.txt").write_text("\n".join(log)); print("\n".join(log[-5:]))
