import unittest

from consensus.kalshi import attach_kalshi, market_price, name_sim, normalize_event


def km(ticker, name, bid, ask, vol=5000, last=None, end="2026-12-04T06:30:00Z"):
    return {"ticker": ticker, "yes_sub_title": name, "yes_bid_dollars": f"{bid:.4f}", "yes_ask_dollars": f"{ask:.4f}",
            "last_price_dollars": f"{(last if last is not None else bid):.4f}", "volume_fp": str(vol), "status": "active",
            "expected_expiration_time": end}


class KalshiTests(unittest.TestCase):
    def test_price(self):
        self.assertEqual(market_price(km("X-A", "A", 0.60, 0.62))[:2], (0.61, True))
        self.assertEqual(market_price(km("X-A", "A", 0.10, 0.90, last=0.55))[:2], (0.55, False))

    def test_two_way_and_soccer(self):
        nba = normalize_event({"event_ticker": "KXNBAGAME-26DEC03MINLAC", "markets": [
            km("KXNBAGAME-26DEC03MINLAC-MIN", "Minnesota", 0.40, 0.42), km("KXNBAGAME-26DEC03MINLAC-LAC", "Los Angeles C", 0.58, 0.60)]}, "basketball")
        self.assertEqual((nba["teams"], nba["codes"], nba["q"]), (["Minnesota", "Los Angeles C"], ["min", "lac"], 1))
        self.assertAlmostEqual(nba["ml"]["Minnesota"] + nba["ml"]["Los Angeles C"], 1, places=3)
        epl = normalize_event({"event_ticker": "KXEPLGAME-26DEC03NEWMUN", "markets": [
            km("KXEPLGAME-26DEC03NEWMUN-TIE", "Tie", 0.25, 0.27), km("KXEPLGAME-26DEC03NEWMUN-NEW", "Newcastle", 0.45, 0.47),
            km("KXEPLGAME-26DEC03NEWMUN-MUN", "Manchester United", 0.28, 0.30)]}, "football")
        self.assertIn("draw", epl["ml"])
        self.assertAlmostEqual(sum(epl["ml"].values()), 1, places=3)

    def test_attach_by_name_and_code(self):
        poly = {"games": [
            {"sport": "basketball", "teams": ["Timberwolves", "Clippers"], "codes": ["min", "lac"], "start": "2026-12-04T03:30:00Z"},
            {"sport": "football", "teams": ["Newcastle United FC", "Manchester United FC"], "codes": ["new", "mun"], "start": "2026-12-03T20:15:00Z"},
            {"sport": "hockey", "teams": ["Golden Knights", "Oilers"], "codes": ["las", "edm"], "start": "2026-12-04T03:00:00Z"},
            {"sport": "hockey", "teams": ["Kings", "Sharks"], "codes": ["la", "sj"], "start": "2026-12-04T03:00:00Z"}]}
        kal = {"events": [
            {"sport": "basketball", "end": "2026-12-04T06:30:00Z", "teams": ["Minnesota", "Los Angeles C"], "codes": ["min", "lac"], "ml": {"Minnesota": 0.41, "Los Angeles C": 0.59}, "q": 1, "vol": 9000, "ticker": "A"},
            {"sport": "football", "end": "2026-12-03T23:15:00Z", "teams": ["Manchester United", "Newcastle"], "codes": ["mun", "new"], "ml": {"Newcastle": 0.46, "Manchester United": 0.29, "draw": 0.25}, "q": 1, "vol": 9000, "ticker": "B"},
            {"sport": "hockey", "end": "2026-12-04T06:00:00Z", "teams": ["Vegas", "Edmonton"], "codes": ["vgk", "edm"], "ml": {"Vegas": 0.55, "Edmonton": 0.45}, "q": 1, "vol": 9000, "ticker": "C"},
            {"sport": "hockey", "end": "2026-12-05T06:00:00Z", "teams": ["Los Angeles", "San Jose"], "codes": ["la", "sj"], "ml": {"Los Angeles": 0.6, "San Jose": 0.4}, "q": 1, "vol": 9000, "ticker": "D"}]}
        self.assertEqual(attach_kalshi(poly, kal), 3)
        g = poly["games"]
        self.assertEqual(g[0]["kalshi"]["ml"], {"Timberwolves": 0.41, "Clippers": 0.59})
        self.assertEqual(g[1]["kalshi"]["ml"]["Newcastle United FC"], 0.46)        # ordem trocada no Kalshi
        self.assertEqual(g[2]["kalshi"]["ml"]["Golden Knights"], 0.55)            # um código (EDM) + hora certa
        self.assertNotIn("kalshi", g[3])                                          # dia seguinte: não casa

    def test_names(self):
        self.assertGreaterEqual(name_sim("Newcastle", "Newcastle United FC"), 0.8)
        self.assertEqual(name_sim("Minnesota", "Clippers"), 0)


if __name__ == "__main__":
    unittest.main()
