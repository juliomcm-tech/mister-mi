import unittest
from datetime import datetime, timezone
from consensus.polymarket import market_price, normalize_game, split_title, update_log


def m(kind, title, outcomes, prices, bid=None, ask=None, vol=5000, last=None, gst="2026-12-05 20:00:00+00"):
    return {"sportsMarketType": kind, "groupItemTitle": title, "outcomes": str(outcomes).replace("'", '"'),
            "outcomePrices": str(prices).replace("'", '"'), "bestBid": bid, "bestAsk": ask, "volume": vol,
            "lastTradePrice": last, "gameStartTime": gst}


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
        self.assertEqual((g["sport"], g["teams"], g["start"]), ("football", ["Manchester City FC", "Fulham FC"], "2026-12-05T20:00:00+00:00"))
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

    def test_log_keeps_first_and_last_reading_before_kickoff(self):
        snap = {"games": [{"id": "1", "teams": ["A", "B"], "sport": "football", "league": "epl", "start": "2026-12-05T20:00:00+00:00",
                           "ml": {"A": 0.5}, "totals": [], "spreads": [], "btts": None, "volume": 1}]}
        a = update_log({}, snap, datetime(2026, 12, 5, 10, tzinfo=timezone.utc))
        snap["games"][0]["ml"] = {"A": 0.6}
        b = update_log(a, snap, datetime(2026, 12, 5, 19, tzinfo=timezone.utc))
        self.assertEqual((b["games"]["1"]["first"]["ml"]["A"], b["games"]["1"]["last"]["ml"]["A"]), (0.5, 0.6))
        c = update_log(b, {"games": [{**snap["games"][0], "ml": {"A": 0.9}}]}, datetime(2026, 12, 5, 21, tzinfo=timezone.utc))
        self.assertEqual(c["games"]["1"]["last"]["ml"]["A"], 0.6)   # depois do início não se mexe


if __name__ == "__main__":
    unittest.main()
