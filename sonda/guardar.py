import os, urllib.request
OUT = 'amostras/ada'; os.makedirs(OUT, exist_ok=True)
for u, n in [('https://www.football-data.co.uk/fixtures.csv', 'fixtures.csv'), ('https://www.football-data.co.uk/new_league_fixtures.csv', 'fixtures_novas.csv'),
             ('https://www.football-data.co.uk/mmz4281/2627/P1.csv', 'P1_2627.csv'), ('https://www.football-data.co.uk/mmz4281/2627/SC0.csv', 'SC0_2627.csv'), ('https://www.football-data.co.uk/mmz4281/2627/E1.csv', 'E1_2627.csv')]:
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as r: open(f'{OUT}/{n}', 'wb').write(r.read())
    except Exception as e: open(f'{OUT}/{n}.err', 'w').write(str(e))
