"""Mister Mi · Mercado — o que o dinheiro do Polymarket e do Kalshi dá como muito provável.

Não há modelo nem opinião: a probabilidade é o preço do mercado (só quando o preço é fiável). O estudo de 03/12/2026
(4800 jogos) mostrou que estes preços acertam o que prometem: um favorito a 85% ganha ~85% das vezes. Por isso o
Mister Mi passa a mostrar só isso, regista cada seleção antes do jogo e confere-a depois com a resolução do
Polymarket — para se ver, com números, se acerta mesmo o que promete (por faixa, desporto e volume).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import time
import urllib.request

GAMMA = "https://gamma-api.polymarket.com"
UA = "MisterMi/1.0 (+https://github.com/juliomcm-tech/mister-mi)"
MIN_P = 0.85           # só entra o que o mercado dá a 85% ou mais
KEEP_DAYS = 60
SETTLE_AFTER_H = {"tennis": 6, "mma": 8, "rugby": 4}   # quanto esperar depois do início antes de conferir (o resto: 3 h)
LEAGUE_NAMES = {
    "epl": "Premier League", "elc": "Championship", "el1": "League One", "el2": "League Two", "lal": "La Liga", "es2": "La Liga 2",
    "sea": "Serie A", "itsb": "Serie B", "bun": "Bundesliga", "bl2": "2. Bundesliga", "fl1": "Ligue 1", "fr2": "Ligue 2",
    "ere": "Eredivisie", "por": "Liga Portugal", "ucl": "Liga dos Campeões", "uel": "Liga Europa", "conl": "Conference League",
    "tur": "Super Lig", "spl": "Saudi Pro League", "den": "Superliga (DIN)", "aut": "Bundesliga (AUT)", "sui": "Super League (SUI)",
    "gre1": "Super League (GRE)", "mls": "MLS", "bra": "Brasileirão", "arg": "Liga Argentina", "jap": "J1 League", "mex": "Liga MX",
    "nba": "NBA", "euroleague": "Euroliga", "bkligend": "Liga Endesa", "bkbbl": "BBL (Alemanha)",
    "rutopft": "Top 14", "ruprem": "Premiership Rugby", "ruurc": "URC", "rueuchamp": "Champions Cup", "nfl": "NFL", "nhl": "NHL", "ufc": "UFC", "atp": "ATP", "wta": "WTA",
}


def _utc(s) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def best_pick(g: dict) -> dict | None:
    """A seleção mais provável de um jogo, se o mercado (fiável) lhe der 85% ou mais.
    Vitória primeiro; no futebol, se nenhuma vitória chegar lá, a dupla hipótese do favorito."""
    ml, k = g.get("ml") or {}, g.get("kalshi") or {}
    if ml.get("q"):
        src, M = "polymarket", ml
    elif k.get("q"):
        src, M = "kalshi", k.get("ml") or {}
    else:
        return None
    teams = [t for t in g.get("teams") or [] if M.get(t) is not None]
    if len(teams) != 2:
        return None
    fav = max(teams, key=lambda t: M[t])
    draw = M.get("draw")
    if M[fav] >= MIN_P:
        kind, p, label = "win", M[fav], f"{fav} ganha"
    elif draw is not None and M[fav] + draw >= MIN_P:
        kind, p, label = "dc", M[fav] + draw, f"{fav} ou empate"
    else:
        return None
    sel = lambda D: None if D.get(fav) is None else round(D[fav] + ((D.get("draw") or 0) if kind == "dc" else 0), 4)
    return {"kind": kind, "team": fav, "label": label, "p": round(min(p, 0.995), 4), "src": src,
            "pm": sel(ml), "k": sel(k.get("ml") or {})}


def game_view(g: dict) -> dict:
    return {"id": g["id"], "sport": g["sport"], "league": g.get("league"), "league_name": LEAGUE_NAMES.get(g.get("league"), g.get("league")),
            "title": f'{g["teams"][0]} – {g["teams"][1]}', "teams": g["teams"], "start": g.get("start"), "volume": g.get("volume") or 0,
            "k_volume": (g.get("kalshi") or {}).get("vol")}


def update_history(hist: dict, poly: dict, now: datetime) -> dict:
    """Regista (e vai atualizando até ao início) a seleção de cada jogo. Ao começar, fica congelada."""
    H = dict((hist or {}).get("picks", {}))
    for g in poly.get("games", []):
        st = _utc(g.get("start"))
        if not st or st <= now:
            continue
        pk = best_pick(g)
        cur = H.get(g["id"])
        if not pk:
            if cur and cur.get("result") is None:
                del H[g["id"]]            # o preço desceu abaixo de 85% antes do jogo: já não é seleção
            continue
        H[g["id"]] = {**game_view(g), **pk, "at": now.isoformat(), "first_p": (cur or {}).get("first_p", pk["p"]), "result": None}
    lo = now - timedelta(days=KEEP_DAYS)
    H = {k: v for k, v in H.items() if (_utc(v.get("start")) or now) >= lo}
    return {"picks": H}


def _resolved_winner(ev: dict, pick: dict) -> str | None:
    """'won' / 'lost' / None (ainda por resolver) a partir dos mercados do evento no Polymarket."""
    def L(v):
        return json.loads(v) if isinstance(v, str) else (v or [])
    mls = [m for m in ev.get("markets") or [] if m.get("sportsMarketType") == "moneyline"]
    if not mls:
        return None
    team = pick["team"]
    yes = {}
    for m in mls:
        outs, prices = L(m.get("outcomes")), [float(x) for x in L(m.get("outcomePrices")) or []]
        if not prices or not all(x in (0.0, 1.0) for x in prices) or not m.get("closed"):
            return None
        if outs[:2] == ["Yes", "No"]:
            key = "draw" if str(m.get("groupItemTitle") or m.get("question") or "").lower().startswith("draw") else (m.get("groupItemTitle") or "")
            yes[key] = prices[0] == 1.0
        elif len(outs) == 2:
            win = outs[prices.index(1.0)]
            return "won" if win == team else "lost"
    if not yes:
        return None
    tw = yes.get(team)
    if tw is None:
        return None
    if pick["kind"] == "dc":
        return "won" if tw or yes.get("draw") else "lost"
    return "won" if tw else "lost"


def settle(hist: dict, now: datetime, max_calls: int = 40) -> int:
    n = 0
    for gid, p in sorted(hist.get("picks", {}).items(), key=lambda kv: kv[1].get("start") or ""):
        if p.get("result") is not None or n >= max_calls:
            continue
        st = _utc(p.get("start"))
        if not st or now < st + timedelta(hours=SETTLE_AFTER_H.get(p.get("sport"), 3)):
            continue
        try:
            req = urllib.request.Request(f"{GAMMA}/events/{gid}", headers={"User-Agent": UA, "Accept": "application/json", "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=20) as r:
                ev = json.loads(r.read().decode("utf-8"))
            n += 1
            res = _resolved_winner(ev, p)
            if res:
                p["result"], p["settled_at"] = res, now.isoformat()
            elif now > st + timedelta(days=4):
                p["result"] = "void"          # nunca resolvido (adiado/cancelado): não conta
            time.sleep(0.2)
        except Exception:  # noqa: BLE001 — tenta na próxima recolha
            n += 1
    return n


def _agg(rows):
    n = len(rows)
    w = sum(1 for r in rows if r["result"] == "won")
    return {"n": n, "w": w, "promised": round(sum(r["p"] for r in rows) / n, 4) if n else None, "hit": round(w / n, 4) if n else None}


def stats(hist: dict) -> dict:
    done = [p for p in hist.get("picks", {}).values() if p.get("result") in ("won", "lost")]
    bands = {"85–90%": (0.85, 0.90), "90–95%": (0.90, 0.95), "95%+": (0.95, 1.01)}
    vols = {"menos de 50 mil $": (0, 5e4), "50–500 mil $": (5e4, 5e5), "500 mil $ ou mais": (5e5, 1e15)}
    by_sport, by_league = {}, {}
    for p in done:
        by_sport.setdefault(p["sport"], []).append(p)
        by_league.setdefault(p.get("league_name") or p.get("league") or p["sport"], []).append(p)
    recent = sorted(done, key=lambda p: p.get("start") or "", reverse=True)[:40]
    return {"all": _agg(done),
            "bands": {k: _agg([p for p in done if lo <= p["p"] < hi]) for k, (lo, hi) in bands.items()},
            "volume": {k: _agg([p for p in done if lo <= (p.get("volume") or 0) < hi]) for k, (lo, hi) in vols.items()},
            "sports": {k: _agg(v) for k, v in by_sport.items()},
            # por liga (as com mais jogos primeiro), com o desporto para o ícone
            "leagues": {k: {**_agg(v), "sport": v[0]["sport"]} for k, v in sorted(by_league.items(), key=lambda kv: -len(kv[1]))},
            "recent": [{k: p.get(k) for k in ("title", "label", "p", "sport", "league_name", "start", "volume", "result")} for p in recent]}


def usd_eur(hist: dict) -> dict | None:
    """Câmbio do dia do Banco Central Europeu (o Polymarket e o Kalshi contam em dólares). Guarda o último no histórico."""
    try:
        req = urllib.request.Request("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=15) as r:
            xml = r.read().decode("utf-8")
        import re
        rate = float(re.search(r"currency=.USD.\s+rate=.([0-9.]+)", xml).group(1))      # 1 € = rate $
        day = re.search(r"time=.([0-9-]{10})", xml).group(1)
        hist["fx"] = {"usd_eur": round(1 / rate, 5), "date": day}
    except Exception:  # noqa: BLE001 — fica o último câmbio guardado
        pass
    return hist.get("fx")


def build(poly: dict, hist: dict, now: datetime) -> dict:
    games = [g for g in poly.get("games", []) if (_utc(g.get("start")) or now) > now]
    picks = []
    for g in games:
        pk = best_pick(g)
        if pk:
            picks.append({**game_view(g), **pk})
    picks.sort(key=lambda x: -x["p"])
    top = sorted(games, key=lambda g: -(g.get("volume") or 0))[:12]
    top_view = []
    for g in top:
        v = game_view(g)
        M = g.get("ml") or {}
        fav = max((t for t in g["teams"] if M.get(t) is not None), key=lambda t: M[t], default=None)
        v.update({"fav": fav, "fav_p": M.get(fav) if fav else None, "draw": M.get("draw"), "q": M.get("q", 0)})
        top_view.append(v)
    return {"updated_at": now.isoformat(), "status": poly.get("status"), "min_p": MIN_P, "picks": picks, "top": top_view, "stats": stats(hist),
            "fx": hist.get("fx")}
