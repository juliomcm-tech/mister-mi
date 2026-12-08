import unittest
from datetime import datetime, timezone, timedelta

from consensus.mercado import best_pick, update_history, _resolved_winner, stats, build

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def game(gid, teams, ml, start_h=5, kalshi=None, sport="football", vol=100000):
    return {"id": gid, "sport": sport, "league": "epl", "teams": teams, "ml": ml, "start": (NOW + timedelta(hours=start_h)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "volume": vol, "kalshi": kalshi}


class MercadoTests(unittest.TestCase):
    def test_pick_rules(self):
        self.assertEqual(best_pick(game("1", ["A", "B"], {"A": 0.88, "draw": 0.08, "B": 0.04, "q": 1}))["kind"], "win")
        dc = best_pick(game("2", ["A", "B"], {"A": 0.70, "draw": 0.18, "B": 0.12, "q": 1}))
        self.assertEqual((dc["kind"], dc["label"], dc["p"]), ("dc", "A ou empate", 0.88))
        self.assertIsNone(best_pick(game("3", ["A", "B"], {"A": 0.60, "draw": 0.2, "B": 0.2, "q": 1})))
        self.assertIsNone(best_pick(game("4", ["A", "B"], {"A": 0.95, "B": 0.05, "q": 0})))           # preço pouco fiável
        k = best_pick(game("5", ["A", "B"], {"A": 0.95, "B": 0.05, "q": 0}, kalshi={"ml": {"A": 0.93, "B": 0.07}, "q": 1}))
        self.assertEqual((k["src"], k["p"], k["pm"]), ("kalshi", 0.93, 0.95))

    def test_history_and_settle(self):
        g = game("9", ["A", "B"], {"A": 0.90, "B": 0.10, "q": 1}, sport="basketball")
        h = update_history({}, {"games": [g]}, NOW)
        self.assertIn("9", h["picks"])
        g2 = dict(g, ml={"A": 0.80, "B": 0.20, "q": 1})                                                # caiu abaixo de 85% antes do jogo
        self.assertNotIn("9", update_history(h, {"games": [g2]}, NOW)["picks"])
        ev = {"markets": [{"sportsMarketType": "moneyline", "outcomes": '["A","B"]', "outcomePrices": '["1","0"]', "closed": True}]}
        self.assertEqual(_resolved_winner(ev, {"team": "A", "kind": "win"}), "won")
        ev2 = {"markets": [{"sportsMarketType": "moneyline", "outcomes": '["Yes","No"]', "outcomePrices": '["0","1"]', "closed": True, "groupItemTitle": "A"},
                           {"sportsMarketType": "moneyline", "outcomes": '["Yes","No"]', "outcomePrices": '["1","0"]', "closed": True, "groupItemTitle": "Draw (A vs. B)"},
                           {"sportsMarketType": "moneyline", "outcomes": '["Yes","No"]', "outcomePrices": '["0","1"]', "closed": True, "groupItemTitle": "B"}]}
        self.assertEqual(_resolved_winner(ev2, {"team": "A", "kind": "dc"}), "won")
        self.assertEqual(_resolved_winner(ev2, {"team": "A", "kind": "win"}), "lost")
        open_ev = {"markets": [{"sportsMarketType": "moneyline", "outcomes": '["A","B"]', "outcomePrices": '["0.6","0.4"]', "closed": False}]}
        self.assertIsNone(_resolved_winner(open_ev, {"team": "A", "kind": "win"}))

    def test_stats_and_build(self):
        hist = {"picks": {str(i): {"p": 0.9, "result": "won" if i < 9 else "lost", "sport": "hockey", "volume": 60000, "start": "2026-12-01T00:00:00Z"} for i in range(10)}}
        s = stats(hist)
        self.assertEqual((s["all"]["n"], s["all"]["hit"]), (10, 0.9))
        self.assertEqual(s["bands"]["90–95%"]["n"], 10)
        self.assertEqual(s["leagues"]["hockey"]["n"], 10)            # sem nome de liga: fica o desporto
        hist["picks"]["0"]["league_name"] = "NHL"
        self.assertEqual((stats(hist)["leagues"]["NHL"]["n"], stats(hist)["leagues"]["NHL"]["sport"]), (1, "hockey"))
        out = build({"games": [game("1", ["A", "B"], {"A": 0.88, "draw": 0.08, "B": 0.04, "q": 1})]}, hist, NOW)
        self.assertEqual(len(out["picks"]), 1)
        self.assertEqual(out["top"][0]["fav"], "A")


if __name__ == "__main__":
    unittest.main()
