import unittest
from datetime import datetime, timezone
from consensus.polymarket import closing_snapshot, market_price, normalize_game, split_title, update_log


def m(kind, title, outcomes, prices, bid=None, ask=None, vol=5000, last=None, gst="2026-12-05 20:00:00+00"):
    return {"sportsMarketType": kind, "groupItemTitle": title, "outcomes": str(outcomes).replace("'", '"'),
            "outcomePrices": str(prices).replace("'", '"'), "bestBid": bid, "bestAsk": ask, "volume": vol,
            "lastTradePrice": last, "gameStartTime": gst}


def mk(kind, outcomes, bid, ask, volume=5000, **extra):
    return {"sportsMarketType": kind, "outcomes": str(outcomes).replace("'", '"'), "bestBid": bid, "bestAsk": ask,
            "volume": volume, **extra}


class PolymarketTests(unittest.TestCase):
    def test_price_uses_mid_when_tight_and_flags_thin_markets(self):
        self.assertEqual(market_price(m("moneyline", "x", ["Yes", "No"], ["0.6", "0.4"], 0.58, 0.62)), (0.6, 1))
        p, q = market_price(m("moneyline", "x", ["Yes", "No"], ["0.6", "0.4"], 0.40, 0.70, last=0.55))
        self.assertEqual((p, q), (0.55, 0))
        self.assertEqual(market_price(m("moneyline", "x", ["Yes", "No"], ["0.6", "0.4"], 0.58, 0.62, vol=50))[1], 0)

    def test_soccer_three_way_is_normalised_and_more_markets_join(self):
        main = {"id": 1, "title": "Manchester City FC vs. Fulham FC", "volume": 200000, "markets": [
            m("moneyline", "Manchester City FC", ["Yes", "No"], ["0.70", "0.30"], 0.69, 0.71),
            m("moneyline", "Draw (Manchester City FC vs. Fulham FC)", ["Yes", "No"], ["0.20", "0.80"], 0.19, 0.21),
            m("moneyline", "Fulham FC", ["Yes", "No"], ["0.15", "0.85"], 0.14, 0.16)]}
        extra = [{"title": "Manchester City FC vs. Fulham FC - More Markets", "markets": [
            m("totals", "O/U 2.5", ["Over", "Under"], ["0.6", "0.4"], 0.59, 0.61),
            m("spreads", "Manchester City FC (-1.5)", ["Manchester City FC", "Fulham FC"], ["0.45", "0.55"], 0.44, 0.46),
            m("both_teams_to_score", "BTTS", ["Yes", "No"], ["0.5", "0.5"], 0.49, 0.51)]}]
        g = normalize_game(main, extra, "epl")
        self.assertEqual((g["sport"], g["teams"], g["start"]), ("football", ["Manchester City FC", "Fulham FC"], "2026-12-05T20:00:00Z"))
        self.assertAlmostEqual(g["ml"]["Manchester City FC"] + g["ml"]["draw"] + g["ml"]["Fulham FC"], 1.0, places=3)
        self.assertAlmostEqual(g["ml"]["Manchester City FC"], 0.7 / 1.05, places=3)
        self.assertEqual(g["totals"][0], {"line": 2.5, "over": 0.6, "q": 1, "vol": 5000})
        self.assertEqual((g["spreads"][0]["team"], g["spreads"][0]["line"]), ("Manchester City FC", -1.5))
        self.assertEqual(g["btts"]["yes"], 0.5)

    def test_two_way_moneyline(self):
        g = normalize_game({"id": 2, "title": "Celtics vs. Nuggets", "markets": [
            m("moneyline", "Celtics vs. Nuggets", ["Celtics", "Nuggets"], ["0.62", "0.38"], 0.61, 0.63)]}, [], "nba")
        self.assertEqual((g["sport"], g["ml"]["Celtics"], g["ml"]["Nuggets"]), ("basketball", 0.62, 0.38))

    def test_titles(self):
        self.assertEqual(split_title("UFC 310: Pantoja vs. Asakura"), ("Pantoja", "Asakura"))
        self.assertEqual(split_title("Lakers @ Celtics"), ("Lakers", "Celtics"))
        self.assertIsNone(split_title("Premier League Winner"))

    def test_us_sports_tennis_and_ufc_layouts(self):
        """Formatos reais vistos a 03/12: NBA (linha no campo «line»), ténis (handicap de jogos, totais), UFC (título com peso)."""
        nba = {"id": 1, "title": "Lakers vs. Bucks", "volume": 2.6e6, "markets": [
            mk("moneyline", ["Lakers", "Bucks"], 0.30, 0.32, gameStartTime="2026-12-04 00:30:00+00"),
            mk("spreads", ["Bucks", "Lakers"], 0.50, 0.52, groupItemTitle="Spread -6.5", line=-6.5),
            mk("spreads", ["Lakers", "Bucks"], 0.01, 0.99, groupItemTitle="Spread -39.5", line=-39.5, volume=40),
            mk("totals", ["Over", "Under"], 0.48, 0.50, groupItemTitle="O/U 230.5", line=230.5)]}
        g = normalize_game(nba, [], "nba")
        self.assertEqual((g["sport"], g["start"], g["teams"]), ("basketball", "2026-12-04T00:30:00Z", ["Lakers", "Bucks"]))
        self.assertEqual([(s["team"], s["line"]) for s in g["spreads"]], [("Bucks", -6.5)])   # linha extrema sem dinheiro sai
        self.assertEqual(g["totals"][0]["line"], 230.5)
        ten = {"id": 2, "title": "Taipei: Coleman Wong vs Chun-Chien Hou", "volume": 9000, "markets": [
            mk("moneyline", ["Coleman Wong", "Chun-Chien Hou"], 0.70, 0.72, gameStartTime="2026-12-04 11:45:00+00"),
            mk("tennis_set_handicap", ["Coleman Wong", "Chun-Chien Hou"], 0.5, 0.52, line=-1.5),
            mk("tennis_game_handicap", ["Coleman Wong", "Chun-Chien Hou"], 0.55, 0.57, line=-3.5),
            mk("tennis_match_totals", ["Over", "Under"], 0.45, 0.47, line=21.5),
            mk("tennis_set_totals", ["Over 2.5", "Under 2.5"], 0.3, 0.32, line=2.5)]}
        g = normalize_game(ten, [], "atp")
        self.assertEqual(g["teams"], ["Coleman Wong", "Chun-Chien Hou"])
        self.assertEqual([(s["team"], s["line"]) for s in g["spreads"]], [("Coleman Wong", -3.5)])   # só jogos, não sets
        self.assertEqual([t["line"] for t in g["totals"]], [21.5])
        ufc = {"id": 3, "title": "UFC Fight Night: Shamil Gaziev vs. Tallison Teixeira (Heavyweight, Prelims)", "volume": 50000, "markets": [
            mk("moneyline", ["Shamil Gaziev", "Tallison Teixeira"], 0.4, 0.42, gameStartTime="2026-12-06 15:00:00+00"),
            mk("totals", ["Over", "Under"], 0.6, 0.62, groupItemTitle="O/U 1.5 Rounds", line=1.5)]}
        g = normalize_game(ufc, [], "ufc")
        self.assertEqual((g["sport"], g["teams"], g["totals"][0]["line"]), ("mma", ["Shamil Gaziev", "Tallison Teixeira"], 1.5))
        self.assertEqual(split_title("UFC 334: Josh Hokit vs. Ciryl Gane (Heavyweight, Main Card)"), ("Josh Hokit", "Ciryl Gane"))
        self.assertEqual(split_title("WTA Finals, Group B: Aryna Sabalenka vs Mirra Andreeva"), ("Aryna Sabalenka", "Mirra Andreeva"))

    def test_log_keeps_first_and_last_reading_before_kickoff(self):
        snap = {"games": [{"id": "1", "teams": ["A", "B"], "sport": "football", "league": "epl", "start": "2026-12-05T20:00:00+00:00",
                           "ml": {"A": 0.5}, "totals": [], "spreads": [], "btts": None, "volume": 1}]}
        a = update_log({}, snap, datetime(2026, 12, 5, 10, tzinfo=timezone.utc))
        snap["games"][0]["ml"] = {"A": 0.6}
        b = update_log(a, snap, datetime(2026, 12, 5, 19, tzinfo=timezone.utc))
        self.assertEqual((b["games"]["1"]["first"]["ml"]["A"], b["games"]["1"]["last"]["ml"]["A"]), (0.5, 0.6))
        c = update_log(b, {"games": [{**snap["games"][0], "ml": {"A": 0.9}}]}, datetime(2026, 12, 5, 21, tzinfo=timezone.utc))
        self.assertEqual(c["games"]["1"]["last"]["ml"]["A"], 0.6)   # depois do início não se mexe


class ClosingTests(unittest.TestCase):
    def test_closing_keeps_recent_started_games(self):
        from datetime import datetime, timezone
        now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
        log = {"games": {
            "a": {"teams": ["A", "B"], "sport": "hockey", "start": "2026-12-04T01:00:00Z", "last": {"ml": {"A": 0.6, "B": 0.4, "q": 1}, "at": "x"}},
            "b": {"teams": ["C", "D"], "sport": "hockey", "start": "2026-12-04T20:00:00Z", "last": {"ml": {"C": 0.5}, "at": "x"}},
            "c": {"teams": ["E", "F"], "sport": "hockey", "start": "2026-11-20T20:00:00Z", "last": {"ml": {"E": 0.5}, "at": "x"}}}}
        snap = closing_snapshot(log, now)
        self.assertEqual([g["id"] for g in snap["games"]], ["a"])
        self.assertEqual(snap["games"][0]["ml"]["A"], 0.6)


if __name__ == "__main__":
    unittest.main()
