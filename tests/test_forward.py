import unittest
from forward import ratings, forecast, digest, select

class ForwardTests(unittest.TestCase):
    def fixture(self, i, league="NBA"):
        return {"id": league+":"+str(i), "date": f"2025-01-{i:02d}", "league": league,
                "home_id": "H", "away_id": "A", "neutral": False, "actual": 1}
    def test_cold_start_and_reproducibility(self):
        g = self.fixture(6)
        r, n = ratings([self.fixture(i) for i in range(1, 5)])
        self.assertIsNone(forecast(g, r, n, g["date"]))
        r, n = ratings([self.fixture(i) for i in range(1, 6)])
        f = forecast(g, r, n, g["date"])
        self.assertGreater(f["p_home"], .5)
        self.assertEqual(digest(f), digest(forecast({**g, "actual": 0}, r, n, g["date"])))
        self.assertNotEqual(digest(f), digest({**f, "p_home": .5}))
    def test_round_robin(self):
        rows = [self.fixture(i, k) for k in ("NBA", "NFL", "NHL") for i in range(1, 6)]
        sample = select(rows)
        self.assertEqual(len(sample), 10)
        self.assertEqual(len({g["league"] for g in sample[:3]}), 3)
        self.assertEqual(sample, select(list(reversed(rows))))
