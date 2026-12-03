from datetime import datetime
from pathlib import Path
from .core import UTC, analyse, upcoming_previews
from .sources import collect
from .history import load_json, record, apply_results, auto_results, summary
from .free_results import collect_free_results
from .espn_results import collect_public_results
from .fixture_catalog import collect_fixture_catalog, verify_fixture
from .oddspedia import collect_oddspedia_feed
from scripts.pipeline_health import collect_pipeline_health
import argparse
import json
import os


def main():
    parser = argparse.ArgumentParser(description="Recolher e filtrar prognósticos de hoje")
    parser.add_argument("--output", default="web/data/consenso_hoje.json")
    parser.add_argument("--history", default="web/data/history.json")
    parser.add_argument("--settings", default="config/settings.json")
    parser.add_argument("--results", default="config/results.json")
    args = parser.parse_args()
    now = datetime.now(UTC)
    # Polymarket primeiro e à parte: uma falha aqui nunca impede a análise do dia
    try:
        from .polymarket import collect_polymarket, update_log
        poly = collect_polymarket(now)
    except Exception as exc:
        poly = {"updated_at": now.isoformat(), "status": "error", "games": [], "log": [type(exc).__name__]}
    # Kalshi: segunda opinião sobre os mesmos jogos; se falhar, o Polymarket segue sozinho
    try:
        from .kalshi import collect_kalshi, attach_kalshi
        kal = collect_kalshi(now)
        poly["kalshi"] = {"status": kal["status"], "events": len(kal["events"]), "matched": attach_kalshi(poly, kal),
                          "series_failed": kal["series_failed"], "log": kal["log"][:10]}
    except Exception as exc:
        poly["kalshi"] = {"status": "error", "events": 0, "matched": 0, "log": [type(exc).__name__]}
    try:
        old_log = load_json("web/data/polymarket_log.json", {"games": {}})
        new_log = update_log(old_log, poly, now)
        Path("web/data/polymarket_log.json").write_text(json.dumps(new_log, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        from .polymarket import closing_snapshot
        Path("web/data/fecho.json").write_text(json.dumps(closing_snapshot(new_log, now), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception:
        pass
    Path("web/data/polymarket.json").write_text(json.dumps(poly, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # Mister Mi · Mercado: seleções a 85%+ pelo preço do mercado, registadas antes do jogo e conferidas depois
    try:
        from .mercado import update_history, settle, build
        hist = update_history(load_json("web/data/mercado_hist.json", {"picks": {}}), poly, now)
        settle(hist, now)
        from .mercado import usd_eur
        usd_eur(hist)
        Path("web/data/mercado_hist.json").write_text(json.dumps(hist, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        Path("web/data/mercado.json").write_text(json.dumps(build(poly, hist, now), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception as exc:
        print("mercado:", type(exc).__name__, exc)
    tips, sources = collect(now)
    now = datetime.now(UTC)
    settings = load_json(args.settings, {})
    payload = analyse(tips, now, settings)
    payload["previews"] = upcoming_previews(tips, now, settings)
    api_candidates = payload.get("data", []) + [pick for snapshot in payload["previews"]
                      for key in ("data", "candidates", "watchlist") for pick in snapshot.get(key, [])]
    prior_history = load_json(args.history, {"schema_version": 1, "records": []})
    payload["oddspedia_feed"] = collect_oddspedia_feed(now, queries=[pick.get("home") for pick in api_candidates],
                              previous=prior_history.get("oddspedia_feed"), force=bool(os.environ.get("REQUEST_ID")))
    catalog = collect_fixture_catalog(prior_history.get("fixture_catalog"), now)
    payload["fixture_catalog"] = catalog
    for snapshot in [payload, *payload["previews"]]:
        for pick in [*snapshot.get("data", []), *snapshot.get("candidates", []), *snapshot.get("watchlist", [])]:
            pick["fixture_verification"] = verify_fixture(pick, catalog)
    history = record(prior_history, payload)
    history["fixture_catalog"] = catalog
    history["oddspedia_feed"] = payload["oddspedia_feed"]
    free_results, free_statuses = collect_free_results(history, now)
    public_results, public_statuses = collect_public_results(history, now)
    free_results += public_results
    free_statuses = free_statuses + public_statuses
    history["result_sources"] = free_statuses
    automatic, outcome_note = auto_results(history, now)
    # Conflicting final score evidence remains pending, rather than settling from whichever arrived first.
    candidates = free_results + automatic + load_json(args.results, {"results": []})["results"]
    conflicts = {r["id"] for r in candidates if len({(x.get("status"), x.get("home_score"), x.get("away_score")) for x in candidates if x["id"] == r["id"]}) > 1}
    apply_results(history, [r for r in candidates if r["id"] not in conflicts], now)
    # sem resultado em nenhuma fonte pública ao fim de 10 dias → «devolvida (sem resultado público)», para não ficar pendente para sempre
    from datetime import timedelta
    from .core import iso_time
    for r in history["records"]:
        try:
            if r["result"] == "pending" and iso_time(r["kickoff"]) < now - timedelta(days=10) and r["id"] not in conflicts:
                r.update(result="void", settled_at=now.isoformat(), settlement_source="sem_resultado_publico")
        except (KeyError, TypeError, ValueError):
            continue
    payload["performance"] = summary(history, settings)
    payload["settlement_note"] = outcome_note
    payload["result_sources"] = free_statuses
    payload["analyst"] = "Mister Mi"
    payload["sources"] = sources
    source_counts = {s["id"]: s for s in payload["diagnostics"]["by_source"]}
    for source in sources:
        counts = source_counts.get(source["id"], {})
        source["today"] = counts.get("today", 0)
        source["eligible"] = counts.get("eligible", 0)
    payload["request_id"] = os.environ.get("REQUEST_ID", "")[:100]
    payload["run_url"] = os.environ.get("RUN_URL", "")
    configured = [s for s in sources if s["status"] != "not_configured"]
    payload["status"] = "error" if all(s["status"] == "error" for s in configured) else "partial" if any(s["status"] != "ok" for s in configured) else "ok"
    payload["pipeline_health"] = collect_pipeline_health(now=now)
    payload["run_event"] = os.environ.get("RUN_EVENT", "unknown")
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)
    history_path = Path(args.history)
    history_path.parent.mkdir(parents=True, exist_ok=True)
    history_temp = history_path.with_suffix(".tmp")
    history_temp.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    history_temp.replace(history_path)
    print(json.dumps({"date": payload["date"], "selected": payload["total_selected"], "collected": len(tips),
                      "sources": [{"id": s["id"], "status": s["status"], "collected": s["collected"]} for s in sources],
                      "oddspedia_feed": payload["oddspedia_feed"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
