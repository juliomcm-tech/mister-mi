"""Sonda (só leitura) Miss Ada: fontes com o árbitro ANTES do jogo."""
import json, os, urllib.request, datetime as dt, gzip
OUT = 'amostras/ada'; os.makedirs(OUT, exist_ok=True)
UAS = {'chrome': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'}
def get(u, extra=None, raw=False):
    h = {'User-Agent': UAS['chrome'], 'Accept': 'application/json, text/plain, */*', 'Accept-Language': 'pt-PT,pt;q=0.9,en;q=0.8', 'Accept-Encoding': 'gzip'}
    h.update(extra or {})
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=30) as r:
            b = r.read(); b = gzip.decompress(b) if r.headers.get('Content-Encoding') == 'gzip' else b
            return {'st': r.status, 'body': b.decode('utf-8', 'ignore') if raw else json.loads(b)}
    except urllib.error.HTTPError as e:
        return {'st': e.code, 'err': e.read()[:200].decode('utf-8', 'ignore')}
    except Exception as e:
        return {'st': None, 'err': str(e)[:200]}
res = {}
d = dt.date.today()
# SofaScore: jogos agendados de amanhã; ver se trazem árbitro
s = get(f'https://api.sofascore.com/api/v1/sport/football/scheduled-events/{d + dt.timedelta(days=1)}', {'Referer': 'https://www.sofascore.com/', 'Origin': 'https://www.sofascore.com'})
res['sofa_lista'] = {'st': s['st'], 'err': s.get('err'), 'n': len((s.get('body') or {}).get('events', [])) if s.get('body') else 0}
if s.get('body'):
    evs = [e for e in s['body']['events'] if (e.get('tournament') or {}).get('uniqueTournament', {}).get('id') in (17, 238, 8, 23, 35, 34, 37, 18, 239)]
    out = []
    for e in evs[:12]:
        x = get(f"https://api.sofascore.com/api/v1/event/{e['id']}", {'Referer': 'https://www.sofascore.com/'})
        ev = (x.get('body') or {}).get('event', {})
        out.append({'t': ev.get('slug'), 'liga': (ev.get('tournament') or {}).get('name'), 'ref': (ev.get('referee') or {}).get('name'), 'refy': (ev.get('referee') or {}).get('yellowCards'), 'refg': (ev.get('referee') or {}).get('games'), 'st': x['st']})
    res['sofa_eventos'] = out
# FotMob
f = get(f'https://www.fotmob.com/api/data/matches?date={d + dt.timedelta(days=1):%Y%m%d}')
res['fotmob_lista'] = {'st': f['st'], 'err': f.get('err'), 'keys': list((f.get('body') or {}).keys())[:5] if f.get('body') else None}
f2 = get(f'https://www.fotmob.com/api/matches?date={d + dt.timedelta(days=1):%Y%m%d}')
res['fotmob_lista2'] = {'st': f2['st'], 'err': f2.get('err')}
# football-data (árbitro só depois do jogo) e fixtures
fx = get('https://www.football-data.co.uk/fixtures.csv', raw=True)
res['fd_fixtures'] = {'st': fx['st'], 'head': (fx.get('body') or '')[:300]}
# Liga Portugal (nomeações)
lp = get('https://www.ligaportugal.pt/pt/liga/calendario/', raw=True)
res['ligaportugal'] = {'st': lp['st'], 'tem_arbitro': 'rbitro' in (lp.get('body') or ''), 'len': len(lp.get('body') or '')}
# ESPN core API: officials
ec = get('https://sports.core.api.espn.com/v2/sports/soccer/leagues/eng.1/events?limit=5')
res['espn_core'] = {'st': ec['st']}
if ec.get('body'):
    try:
        u = ec['body']['items'][0]['$ref']; ev = get(u)['body']; comp = ev['competitions'][0]
        o = get(comp['officials']['$ref']) if comp.get('officials') else None
        res['espn_core']['officials'] = (o or {}).get('body')
    except Exception as e:
        res['espn_core']['err'] = str(e)[:200]
json.dump(res, open(f'{OUT}/arbitro_antes.json', 'w'), indent=1, ensure_ascii=False)
