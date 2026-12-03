"""Sonda (só leitura): árbitros. football-data.co.uk (Inglaterra: árbitro + odds; Portugal: odds) e ESPN Liga Portugal (árbitro, cartões, penáltis)."""
import json, os, time, urllib.request, concurrent.futures as cf
OUT = 'amostras/arbitros'; os.makedirs(OUT, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 (sonda-mister-mi)'}
log = []
def get(url, raw=False, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                b = r.read(); return b if raw else json.loads(b)
        except Exception as e:
            err = e; time.sleep(1 + i)
    log.append(f'FALHOU {url}: {err}'); return None
# 1) football-data (já recolhido)
os.makedirs(OUT + '/fd', exist_ok=True)
for y in range(5, 5):
    s = f'{y:02d}{y+1:02d}'
    for lg in ('E0', 'P1'):
        b = get(f'https://www.football-data.co.uk/mmz4281/{s}/{lg}.csv', raw=True)
        if b: open(f'{OUT}/fd/{lg}_{s}.csv', 'wb').write(b)
log.append('football-data ok')
# 2) ESPN Liga Portugal: lista de jogos por época e resumo de cada um
def season_events(y):
    ids = []
    for yy, m in [(y, m) for m in range(8, 13)] + [(y + 1, m) for m in range(1, 7)]:
        d = get(f'https://site.api.espn.com/apis/site/v2/sports/soccer/por.1/scoreboard?dates={yy}{m:02d}01-{yy}{m:02d}28&limit=200')
        d2 = get(f'https://site.api.espn.com/apis/site/v2/sports/soccer/por.1/scoreboard?dates={yy}{m:02d}29-{yy}{m:02d}31&limit=200') if m != 2 else None
        for dd in (d, d2):
            ids += [e['id'] for e in (dd or {}).get('events', []) if e.get('status', {}).get('type', {}).get('completed')]
    return sorted(set(ids))
def slim(eid):
    d = get(f'https://site.api.espn.com/apis/site/v2/sports/soccer/por.1/summary?event={eid}')
    if not d: return None
    gi = d.get('gameInfo') or {}
    comp = ((d.get('header') or {}).get('competitions') or [{}])[0]
    teams = [{'ha': c.get('homeAway'), 'n': (c.get('team') or {}).get('displayName'), 's': c.get('score')} for c in comp.get('competitors', [])]
    ke = [{'t': (k.get('type') or {}).get('text'), 'tm': (k.get('team') or {}).get('displayName'), 'c': (k.get('clock') or {}).get('displayValue')} for k in d.get('keyEvents', []) or []]
    stats = {}
    for b in (d.get('boxscore') or {}).get('teams', []) or []:
        stats[(b.get('team') or {}).get('displayName')] = {x.get('name'): x.get('displayValue') for x in b.get('statistics', []) or []}
    odds = [{'p': (o.get('provider') or {}).get('name'), 'h': (o.get('homeTeamOdds') or {}).get('moneyLine'), 'a': (o.get('awayTeamOdds') or {}).get('moneyLine'), 'd': (o.get('drawOdds') or {}).get('moneyLine')} for o in d.get('pickcenter', []) or []]
    return {'id': eid, 'date': comp.get('date'), 'teams': teams, 'officials': gi.get('officials'), 'venue': (gi.get('venue') or {}).get('fullName'), 'att': gi.get('attendance'), 'ke': ke, 'stats': stats, 'odds': odds}
allg = []
for y in range(2019, 2027):
    ids = season_events(y); log.append(f'por.1 {y}: {len(ids)} jogos')
    with cf.ThreadPoolExecutor(6) as ex:
        for r in ex.map(slim, ids):
            if r: allg.append(r)
    json.dump(allg, open(f'{OUT}/espn_por.json', 'w'))
# amostra de chaves de um resumo (para ver o que a ESPN dá)
if allg: log.append('exemplo officials: ' + json.dumps(allg[-1].get('officials'))[:300])
open(f'{OUT}/log.txt', 'w').write('\n'.join(log))
