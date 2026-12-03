import json, os, urllib.request, urllib.error
OUT = 'amostras/arbitros'; os.makedirs(OUT, exist_ok=True)
res = []
for u in ['https://site.api.espn.com/apis/site/v2/sports/soccer/por.1/scoreboard?dates=202410&limit=1000',
          'https://site.api.espn.com/apis/site/v2/sports/soccer/por.1/scoreboard?dates=20241001-20241031&limit=300',
          'https://site.api.espn.com/apis/site/v2/sports/soccer/por.1/scoreboard',
          'https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard?dates=202410&limit=1000']:
    for ua in ('Mozilla/5.0 (sonda-mister-mi)', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36'):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': ua}), timeout=30) as r:
                d = json.loads(r.read()); ev = d.get('events', [])
                res.append({'u': u, 'ua': ua[:20], 'ok': r.status, 'n': len(ev), 'ex': ev[0]['id'] if ev else None})
                if ev and 'por.1' in u:
                    with urllib.request.urlopen(urllib.request.Request(f"https://site.api.espn.com/apis/site/v2/sports/soccer/por.1/summary?event={ev[0]['id']}", headers={'User-Agent': ua}), timeout=30) as r2:
                        s = json.loads(r2.read()); res[-1]['officials'] = (s.get('gameInfo') or {}).get('officials'); res[-1]['keys'] = list(s.keys())
        except urllib.error.HTTPError as e:
            res.append({'u': u, 'ua': ua[:20], 'err': e.code, 'body': e.read()[:300].decode('utf-8', 'ignore')})
        except Exception as e:
            res.append({'u': u, 'ua': ua[:20], 'err': str(e)[:200]})
json.dump(res, open(f'{OUT}/teste.json', 'w'), indent=1)
