"""Leitor do Polymarket (só leitura, API pública Gamma, sem chave).

O preço de cada mercado é a probabilidade que o dinheiro apostado lhe dá. O Mister Mi publica, para os jogos das
próximas ~40 h, a probabilidade de cada seleção (vencedor, empate, handicap, totais, ambas marcam) e o volume.
O Mister Boss usa isto como filtro final: quando um Mister promete bem mais do que o mercado, a seleção sai.

Cuidados:
- a API devolve no máximo 50 eventos por pedido e não pagina além de ~2000: pede-se por série (liga) e por janela;
- preço = meio entre a melhor compra e a melhor venda quando o intervalo é curto; senão o último negócio;
  mercados com pouco volume ou intervalo largo ficam marcados como pouco fiáveis (q = 0);
- se o Polymarket falhar, o ficheiro sai com status «error» e o Boss simplesmente não aplica o filtro.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re
import time
import urllib.parse
import urllib.request

UA = "MisterMi/1.0 (+https://github.com/juliomcm-tech/mister-mi)"
GAMMA = "https://gamma-api.polymarket.com"
SOCCER = ["epl", "elc", "el1", "el2", "lal", "es2", "sea", "itsb", "bun", "bl2", "fl1", "fr2", "ere", "por", "ucl", "uel",
          "conl", "tur", "spl", "den", "aut", "sui", "gre1", "mls", "bra", "arg", "jap", "mex"]
OTHER = {"nba": "basketball", "euroleague": "basketball", "nfl": "american_football", "nhl": "hockey", "ufc": "mma",
         "atp": "tennis", "wta": "tennis",
         # competições que a Betano oferece (dez 2026): basket europeu e rugby
         "bkligend": "basketball", "bkbbl": "basketball", "rutopft": "rugby", "ruprem": "rugby", "ruurc": "rugby", "rueuchamp": "rugby"}
FALLBACK_SERIES = {"epl": 10188, "elc": 10355, "el1": 11435, "el2": 11436, "lal": 10193, "es2": 10672, "sea": 10203,
                   "itsb": 10676, "bun": 10194, "bl2": 10670, "fl1": 10195, "fr2": 10675, "ere": 10286, "por": 10330,
                   "ucl": 10204, "uel": 10209, "conl": 10673, "tur": 10292, "spl": 10361, "den": 10363, "aut": 11636,
                   "sui": 12319, "gre1": 12356, "mls": 10189, "bra": 10359, "arg": 10312, "jap": 10360, "mex": 10290,
                   "nba": 10345, "euroleague": 10371, "nfl": 12185, "nhl": 10346, "ufc": 38, "atp": 10365, "wta": 10366,
                   "bkligend": 10878, "bkbbl": 11466, "rutopft": 10841, "ruprem": 10840, "ruurc": 10881, "rueuchamp": 10882}
MIN_VOLUME = 500        # $ num mercado para o preço contar como fiável
MAX_SPREAD = 0.10       # intervalo compra/venda máximo


def _get(url, retries=3, pause=1.2):
    err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as response:
                return json.loads(response.read())
        except Exception as exc:  # rede, 429, 5xx
            err = exc
            time.sleep(pause * (attempt + 1))
    raise err


def _num(value):
    try:
        x = float(value)
        return x if x == x else None
    except (TypeError, ValueError):
        return None


def _list(value):
    if isinstance(value, list):
        return value
    try:
        out = json.loads(value or "[]")
        return out if isinstance(out, list) else []
    except (TypeError, ValueError):
        return []


def market_price(m: dict) -> tuple[float | None, int]:
    """Probabilidade do 1.º resultado do mercado e se é fiável (1) ou não (0)."""
    bid, ask = _num(m.get("bestBid")), _num(m.get("bestAsk"))
    vol = _num(m.get("volume")) or _num(m.get("volumeNum")) or 0
    if bid is not None and ask is not None and 0 < bid <= ask < 1 and ask - bid <= MAX_SPREAD:
        return round((bid + ask) / 2, 4), int(vol >= MIN_VOLUME)
    last = _num(m.get("lastTradePrice"))
    prices = [_num(x) for x in _list(m.get("outcomePrices"))]
    p = last if last is not None and 0 < last < 1 else (prices[0] if prices and prices[0] is not None and 0 < prices[0] < 1 else None)
    return (round(p, 4) if p is not None else None), 0 if p is None else int(vol >= MIN_VOLUME and (bid is None or ask is None or ask - bid <= MAX_SPREAD))


def split_title(title: str) -> tuple[str, str] | None:
    """«Lakers vs. Bucks», «Taipei: Wong vs Hou», «UFC 334: Hokit vs. Gane (Heavyweight, Main Card)»."""
    base = str(title or "").split(" - ")[0]
    base = base.rsplit(": ", 1)[-1]                       # tira o torneio / evento antes de «: »
    base = re.sub(r"\s*\([^)]*\)\s*$", "", base).strip()   # tira «(Heavyweight, Main Card)»
    m = re.match(r"(.+?)\s+(?:vs\.?|v\.?|@)\s+(.+)$", base)
    return (m.group(1).strip(), m.group(2).strip()) if m else None


def _line(m: dict, title: str) -> float | None:
    line = _num(m.get("line"))
    if line is not None:
        return line
    mm = re.search(r"\(([+-]?\d+(?:\.\d+)?)\)", title) or re.search(r"O/U\s*(\d+(?:\.\d+)?)", title) \
        or re.search(r"([+-]?\d+(?:\.\d+)?)", title)
    return float(mm.group(1)) if mm else None


SPREAD_KINDS = {"spreads", "tennis_game_handicap"}       # no ténis: handicap de JOGOS (não o de sets)
TOTAL_KINDS = {"totals", "tennis_match_totals"}           # no ténis: total de jogos do encontro


def normalize_game(main: dict, extra: list[dict], code: str) -> dict | None:
    """Junta o evento principal (vencedor) com os eventos «More Markets» do mesmo jogo."""
    teams = split_title(main.get("title"))
    if not teams:
        return None
    sport = "football" if code in SOCCER else OTHER.get(code, code)
    start = None
    for m in main.get("markets", []):
        if m.get("gameStartTime"):
            start = _utc(m["gameStartTime"])
            break
    start = start or (_utc(main["startTime"]) if main.get("startTime") else None)
    game = {"id": str(main.get("id")), "sport": sport, "league": code, "title": main.get("title"), "teams": list(teams),
            "start": start, "volume": round(_num(main.get("volume")) or 0), "ml": {}, "spreads": [], "totals": [], "btts": None,
            "codes": [c for c in str(main.get("slug") or "").split("-")[1:3] if c and not c.isdigit()]}   # «nba-min-lac-…» → min, lac
    ml_yes = {}
    for m in main.get("markets", []) + [x for e in extra for x in e.get("markets", [])]:
        kind = m.get("sportsMarketType") or ""
        if m.get("closed") and not m.get("acceptingOrders", True):
            continue
        p, q = market_price(m)
        if p is None:
            continue
        outcomes = [str(x) for x in _list(m.get("outcomes"))]
        vol = round(_num(m.get("volume")) or 0)
        title = str(m.get("groupItemTitle") or m.get("question") or "")
        if kind == "moneyline":
            if outcomes[:2] == ["Yes", "No"]:           # futebol: um mercado sim/não por equipa e outro para o empate
                key = "draw" if title.lower().startswith("draw") else title
                bid, ask = _num(m.get("bestBid")), _num(m.get("bestAsk"))
                tight = bid is not None and ask is not None and 0 <= ask - bid <= MAX_SPREAD
                ml_yes[key] = (p, tight, vol)
            elif len(outcomes) == 2:                     # 2 resultados: [equipa A, equipa B]
                game["ml"] = {outcomes[0]: p, outcomes[1]: round(1 - p, 4), "q": q, "vol": vol}
                game["teams"] = outcomes[:2]             # nomes exatos (lutadores, tenistas)
        elif kind in SPREAD_KINDS and len(outcomes) == 2:
            line = _line(m, title)
            if line is not None and (q or vol >= 200):   # linhas extremas sem dinheiro só fazem peso
                game["spreads"].append({"team": outcomes[0], "line": line, "p": p, "q": q, "vol": vol})
        elif kind in TOTAL_KINDS and outcomes[:2] == ["Over", "Under"]:
            line = _line(m, title)
            if line is not None and (q or vol >= 200):
                game["totals"].append({"line": abs(line), "over": p, "q": q, "vol": vol})
        elif kind == "both_teams_to_score" and outcomes[:2] == ["Yes", "No"]:
            game["btts"] = {"yes": p, "q": q, "vol": vol}
    if ml_yes:
        total = sum(v[0] for v in ml_yes.values())
        if 0.85 <= total <= 1.2 and len(ml_yes) >= 2:   # normaliza a margem dos três mercados sim/não
            game["ml"] = {k: round(v[0] / total, 4) for k, v in ml_yes.items()}
            # fiável quando os três têm compra/venda apertada e o jogo já tem dinheiro (o volume entra perto do jogo)
            game["ml"]["q"] = int(all(v[1] for v in ml_yes.values()) and sum(v[2] for v in ml_yes.values()) >= 2 * MIN_VOLUME)
            game["ml"]["vol"] = sum(v[2] for v in ml_yes.values())
    return game if (game["ml"] or game["spreads"] or game["totals"] or game["btts"]) else None


def _utc(stamp) -> str:
    """«2026-11-12 00:30:00+00» / «…+00:00» / «…Z» → «2026-11-12T00:30:00Z» (comparável como texto)."""
    s = str(stamp or "").strip().replace(" ", "T").replace("Z", "+00:00")
    if re.search(r"[+-]\d\d$", s):
        s += ":00"
    try:
        d = datetime.fromisoformat(s)
        d = d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
        return d.strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return str(stamp or "")


def series_ids(log: list) -> dict:
    try:
        sports = _get(GAMMA + "/sports")
        found = {str(s.get("sport")).lower(): int(str(s.get("series")).split(",")[0]) for s in sports if s.get("series")}
        return {c: found.get(c, FALLBACK_SERIES.get(c)) for c in SOCCER + list(OTHER) if found.get(c) or FALLBACK_SERIES.get(c)}
    except Exception as exc:
        log.append(f"sports: {type(exc).__name__} (a usar a lista guardada)")
        return dict(FALLBACK_SERIES)


def collect_polymarket(now: datetime, hours_ahead: int = 40) -> dict:
    now = now.astimezone(timezone.utc)
    lo = (now - timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    hi = (now + timedelta(hours=hours_ahead)).strftime("%Y-%m-%dT%H:%M:%SZ")
    log, games, ok, failed = [], [], 0, 0
    for code, ser in series_ids(log).items():
        events, off = [], 0
        long_end = OTHER.get(code) in ("tennis", "mma")        # o fim do evento fica dias depois do jogo
        hi_q = (now + timedelta(hours=hours_ahead + (24 * 9 if long_end else 0))).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            while off < (1200 if long_end else 400):
                q = urllib.parse.urlencode({"series_id": ser, "closed": "false", "limit": 50, "offset": off,
                                            "end_date_min": lo, "end_date_max": hi_q})
                page = _get(f"{GAMMA}/events?{q}")
                events += page
                if len(page) < 50:
                    break
                off += 50
                time.sleep(0.15)
            ok += 1
        except Exception as exc:
            failed += 1
            log.append(f"{code}: {type(exc).__name__}")
            continue
        mains, extras = {}, {}
        for e in events:
            base = str(e.get("title") or "").split(" - ")[0].strip()
            (extras if " - " in str(e.get("title") or "") else mains).setdefault(base, []).append(e)
        for base, ms in mains.items():
            g = normalize_game(ms[0], extras.get(base, []), code)
            if g and (not g.get("start") or lo <= _utc(g["start"]) <= hi):
                games.append(g)
        time.sleep(0.1)
    status = "ok" if ok and not failed else "partial" if ok else "error"
    return {"updated_at": datetime.now(timezone.utc).isoformat(), "status": status, "series_ok": ok, "series_failed": failed,
            "games": sorted(games, key=lambda g: g.get("start") or ""), "log": log[:30],
            "note": "Probabilidades do Polymarket (preço = probabilidade). Só leitura; fonte pública gamma-api.polymarket.com."}


def update_log(old: dict, snap: dict, now: datetime, keep_days: int = 45) -> dict:
    """Guarda, para estudo, o preço de cada mercado na primeira e na última leitura antes do jogo."""
    games = dict((old or {}).get("games", {}))
    stamp = now.isoformat()
    for g in snap.get("games", []):
        try:
            start = datetime.fromisoformat(str(g["start"]).replace("Z", "+00:00"))
        except (KeyError, TypeError, ValueError):
            continue
        if start <= now:
            continue
        cur = games.get(g["id"]) or {"teams": g["teams"], "sport": g["sport"], "league": g["league"], "start": g["start"], "first": None}
        sp = sorted(g["spreads"], key=lambda s: -(s.get("vol") or 0))[:16]      # as linhas com mais dinheiro
        slim = {"ml": g["ml"], "totals": g["totals"], "spreads": sp, "btts": g["btts"], "volume": g["volume"], "at": stamp}
        if g.get("kalshi"):
            slim["kalshi"] = g["kalshi"]
        cur["first"] = cur.get("first") or slim
        cur["last"] = slim
        cur["start"] = g["start"]
        games[g["id"]] = cur
    cutoff = now - timedelta(days=keep_days)
    for k in [k for k, v in games.items() if str(v.get("start") or "") < cutoff.isoformat()]:
        games.pop(k, None)
    return {"updated_at": stamp, "games": games}


def closing_snapshot(log: dict, now: datetime, days: int = 3) -> dict:
    """Último preço antes do jogo dos jogos que começaram nos últimos dias — o Boss compara-o com o preço que viu
    quando decidiu (o mercado mexeu-se a favor ou contra a seleção?)."""
    lo = (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    hi = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    games = []
    for gid, g in (log or {}).get("games", {}).items():
        start = _utc(g.get("start"))
        last = g.get("last") or {}
        if not (lo <= start <= hi) or not last:
            continue
        games.append({"id": gid, "sport": g.get("sport"), "teams": g.get("teams"), "start": start, "volume": last.get("volume"),
                      "ml": last.get("ml") or {}, "spreads": last.get("spreads") or [], "totals": last.get("totals") or [],
                      "btts": last.get("btts"), "kalshi": last.get("kalshi"), "at": last.get("at")})
    return {"updated_at": now.isoformat(), "games": games}
