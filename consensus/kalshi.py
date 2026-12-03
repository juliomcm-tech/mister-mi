"""Leitor do Kalshi (só leitura, API pública, sem chave) — segunda opinião de mercado ao lado do Polymarket.

O Kalshi é uma bolsa de previsões regulada nos EUA. Para cada jogo há um mercado sim/não por resultado
(«Minnesota wins», «Los Angeles C wins», e no futebol também «Tie»). O preço do «sim» é a probabilidade.

O Kalshi não diz a hora do jogo nem o nome completo das equipas («Los Angeles C», «Vegas»). Por isso cada jogo do
Kalshi é casado com um jogo do Polymarket já lido: mesmo desporto, data compatível (o Kalshi dá a hora prevista do
FIM, ~3 h depois do início) e equipas iguais pelo nome ou pelo código («LAC» no Kalshi, «nba-min-lac-…» no Polymarket).
Jogos do Kalshi sem par no Polymarket ficam de fora — a ideia é ter duas opiniões sobre o mesmo jogo.
Se o Kalshi falhar, o Polymarket segue sozinho como antes.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request

API = "https://api.elections.kalshi.com/trade-api/v2"
UA = "MisterMi/1.0 (+https://github.com/juliomcm-tech/mister-mi)"
SERIES = {
    "KXNBAGAME": "basketball", "KXEUROLEAGUEGAME": "basketball", "KXNHLGAME": "hockey", "KXNFLGAME": "american_football",
    "KXUFCFIGHT": "mma", "KXATPGAME": "tennis", "KXWTAGAME": "tennis", "KXATPCHALLENGERMATCH": "tennis",
    "KXEPLGAME": "football", "KXEFLCHAMPIONSHIPGAME": "football", "KXLALIGAGAME": "football", "KXLALIGA2GAME": "football",
    "KXSERIEAGAME": "football", "KXSERIEBGAME": "football", "KXBUNDESLIGAGAME": "football", "KXBUNDESLIGA2GAME": "football",
    "KXLIGUE1GAME": "football", "KXLIGUE2GAME": "football", "KXUCLGAME": "football", "KXUELGAME": "football",
    "KXUECLGAME": "football", "KXEREDIVISIEGAME": "football", "KXLIGAPORTUGALGAME": "football", "KXMLSGAME": "football",
    "KXBRASILEIROGAME": "football", "KXSAUDIPLGAME": "football", "KXLIGAMXGAME": "football", "KXSUPERLIGGAME": "football",
    "KXBELGIANPLGAME": "football", "KXJLEAGUEGAME": "football", "KXARGPREMDIVGAME": "football",
    "KXACBGAME": "basketball", "KXBBLGAME": "basketball", "KXRUGBYFRA14MATCH": "rugby", "KXURCMATCH": "rugby",
}
MAX_SPREAD = 0.10
MIN_VOLUME = 1000        # contratos (≈ $) para o preço contar como fiável
STOP = {"fc", "cf", "sc", "afc", "ac", "as", "ss", "us", "cd", "ud", "rc", "rcd", "sd", "club", "de", "the", "and", "saudi"}


def _get(url, retries=3, pause=1.0):
    err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 — rede: tenta outra vez e no fim devolve o erro
            err = exc
            time.sleep(pause * (attempt + 1))
    raise err


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _utc_dt(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def market_price(m: dict) -> tuple[float | None, bool, float]:
    """(probabilidade do «sim», intervalo apertado?, volume)."""
    bid, ask = _num(m.get("yes_bid_dollars")), _num(m.get("yes_ask_dollars"))
    vol = _num(m.get("volume_fp")) or _num(m.get("volume")) or 0
    if bid is not None and ask is not None and 0 < bid <= ask < 1 and ask - bid <= MAX_SPREAD:
        return round((bid + ask) / 2, 4), True, vol
    last = _num(m.get("last_price_dollars"))
    return (round(last, 4) if last is not None and 0 < last < 1 else None), False, vol


def normalize_event(ev: dict, sport: str) -> dict | None:
    """Um evento do Kalshi → {sport, end, teams:[…], codes:[…], ml:{team:p, draw?}, q, vol, ticker}."""
    teams, codes, probs, tight, vol, draw = [], [], [], True, 0.0, None
    for m in ev.get("markets") or []:
        if m.get("status") not in (None, "active", "open", "initialized"):
            continue
        p, t, v = market_price(m)
        if p is None:
            return None
        name = str(m.get("yes_sub_title") or "").strip()
        code = str(m.get("ticker") or "").rsplit("-", 1)[-1]
        tight, vol = tight and t, vol + v
        if name.lower() in ("tie", "draw") or code in ("TIE", "DRAW"):
            draw = p
        else:
            teams.append(name), codes.append(code.lower()), probs.append(p)
    if len(teams) != 2:
        return None
    total = sum(probs) + (draw or 0)
    if not 0.85 <= total <= 1.2:
        return None
    ml = {teams[i]: round(probs[i] / total, 4) for i in range(2)}
    if draw is not None:
        ml["draw"] = round(draw / total, 4)
    end = None
    for m in ev.get("markets") or []:
        end = m.get("expected_expiration_time") or m.get("occurrence_datetime") or end
    return {"sport": sport, "end": end, "teams": teams, "codes": codes, "ml": ml, "q": int(tight and vol >= MIN_VOLUME),
            "vol": round(vol), "ticker": ev.get("event_ticker")}


def collect_kalshi(now: datetime, hours_ahead: int = 40) -> dict:
    out = {"status": "ok", "events": [], "series_ok": 0, "series_failed": [], "log": []}
    hi = now + timedelta(hours=hours_ahead + 12)
    for series, sport in SERIES.items():
        cursor, pages = "", 0
        try:
            while pages < 6:
                q = {"series_ticker": series, "status": "open", "with_nested_markets": "true", "limit": 100}
                if cursor:
                    q["cursor"] = cursor
                data = _get(f"{API}/events?{urllib.parse.urlencode(q)}")
                for ev in data.get("events") or []:
                    g = normalize_event(ev, sport)
                    end = _utc_dt(g["end"]) if g and g.get("end") else None
                    if g and end and now - timedelta(hours=4) <= end <= hi:
                        out["events"].append(g)
                cursor, pages = data.get("cursor") or "", pages + 1
                if not cursor:
                    break
                time.sleep(0.15)
            out["series_ok"] += 1
        except Exception as exc:  # noqa: BLE001
            out["series_failed"].append(series)
            out["log"].append(f"{series}: {type(exc).__name__}: {str(exc)[:120]}")
        time.sleep(0.15)
    if out["series_failed"]:
        out["status"] = "partial" if out["series_ok"] else "error"
    return out


def _toks(s: str) -> list[str]:
    s = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()
    t = [x for x in re.split(r"[^a-z0-9]+", s) if x]
    k = [x for x in t if x not in STOP]
    return k or t


def name_sim(a: str, b: str) -> float:
    A, B = _toks(a), _toks(b)
    if not A or not B:
        return 0.0
    sa, sb = " ".join(A), " ".join(B)
    if sa == sb:
        return 1.0
    if f" {sa} " in f" {sb} " or f" {sb} " in f" {sa} ":
        return 0.95
    if A[-1] == B[-1] and len(A[-1]) >= 4:
        return 0.9
    if A[0] == B[0] and len(A[0]) >= 4:
        return 0.8
    return 0.0


def _same_team(k_name: str, k_code: str, pm_name: str, pm_code: str | None) -> bool:
    return name_sim(k_name, pm_name) >= 0.8 or (bool(pm_code) and k_code == pm_code and len(k_code) >= 2)


def attach_kalshi(poly: dict, kal: dict) -> int:
    """Junta a cada jogo do Polymarket a opinião do Kalshi sobre o mesmo jogo. Devolve quantos casaram."""
    used, n = set(), 0
    for g in poly.get("games", []):
        start = _utc_dt(g.get("start") or "")
        if not start or len(g.get("teams") or []) != 2:
            continue
        codes = (g.get("codes") or []) + [None, None]
        best = None
        for i, k in enumerate(kal.get("events", [])):
            end = _utc_dt(k.get("end") or "")
            if i in used or k["sport"] != g["sport"] or not end:
                continue
            gap_h = (end - start).total_seconds() / 3600
            if not -1 <= gap_h <= (30 if g["sport"] in ("tennis", "mma") else 8):   # o fim previsto vem depois do início
                continue
            for flip in (False, True):
                kt = k["teams"][::-1] if flip else k["teams"]
                kc = k["codes"][::-1] if flip else k["codes"]
                hits = sum(_same_team(kt[j], kc[j], g["teams"][j], codes[j]) for j in range(2))
                near = abs(gap_h - 3) <= 0.5 and g["sport"] not in ("tennis", "mma")
                if hits == 2 or (hits == 1 and near):
                    score = hits * 10 - abs(gap_h - 3)
                    if not best or score > best[0]:
                        best = (score, i, kt, k)
        if best:
            _, i, kt, k = best
            used.add(i)
            ml = {g["teams"][j]: k["ml"][kt[j]] for j in range(2)}
            if "draw" in k["ml"]:
                ml["draw"] = k["ml"]["draw"]
            g["kalshi"] = {"ml": ml, "q": k["q"], "vol": k["vol"], "ticker": k["ticker"]}
            n += 1
    return n
