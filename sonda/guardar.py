"""Sonda (só leitura) para a Miss Ada: que ligas da ESPN têm estatísticas, árbitro e penáltis; árbitro antes do jogo?"""
import json, os, urllib.request, datetime as dt
OUT = 'amostras/ada'; os.makedirs(OUT, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0'}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r: return json.loads(r.read())
    except Exception as e: return {'_err': str(e)[:200]}
LG = ['por.1','por.2','eng.1','eng.2','esp.1','esp.2','ita.1','ita.2','ger.1','ger.2','fra.1','fra.2','ned.1','bel.1','sco.1','tur.1','uefa.champions','uefa.europa','uefa.europa.conf']
res = {}
today = dt.date.today()
for lg in LG:
    r = {}
    d = get(f'https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/scoreboard?dates={today:%Y%m}&limit=1000')
    ev = d.get('events', [])
    done = [e for e in ev if e['status']['type'].get('completed')]
    fut = [e for e in ev if e['status']['type'].get('state') == 'pre']
    r['n_mes'] = len(ev); r['feitos'] = len(done); r['futuros'] = len(fut)
    ok = 0; samp = []
    for e in done[-6:]:
        s = get(f'https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/summary?event={e["id"]}')
        T = (s.get('boxscore') or {}).get('teams') or []
        keys = set(x.get('name') for t in T for x in t.get('statistics') or [])
        has = all(k in keys for k in ('wonCorners', 'yellowCards', 'totalShots', 'shotsOnTarget', 'redCards', 'foulsCommitted'))
        off = (s.get('gameInfo') or {}).get('officials')
        pens = sum(1 for k in s.get('keyEvents') or [] if str((k.get('type') or {}).get('text', '')).startswith('Penalty'))
        samp.append({'id': e['id'], 'stats': has, 'ref': bool(off), 'ke': len(s.get('keyEvents') or []), 'pens': pens})
    r['amostra'] = samp
    pre = []
    for e in fut[:4]:
        s = get(f'https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/summary?event={e["id"]}')
        pre.append({'id': e['id'], 'date': e['date'], 'ref': (s.get('gameInfo') or {}).get('officials')})
    r['antes'] = pre
    res[lg] = r
json.dump(res, open(f'{OUT}/ligas.json', 'w'), indent=1)
