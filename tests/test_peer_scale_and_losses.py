import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/peer-valuation/scripts"))
import report


class ScaleAndLossTest(unittest.TestCase):
    cutoff = datetime.fromisoformat("2026-11-30T16:00:00-05:00")

    def pe(self, **fields):
        item = dict(date="2026-11-30", basis="TTM", url="https://example.org")
        return report.metric({"pe": dict(item, **fields)}, "pe", self.cutoff, {"pe": "TTM"})[0]

    def size(self, **fields):
        q = dict(start="2026-07-01", end="2026-09-30", revenue="12.5", unit="USD 百万",
                 published="2026-11-01", url="https://example.org")
        return report.metric({"market": "US", "quarter": dict(q, **fields)}, "size", self.cutoff, {})[0]

    def test_losses_always_share_last_place_and_enter_denominator(self):
        loss = self.pe(value=-25)
        self.assertEqual(loss, self.pe(earnings_status="loss"))
        for others in [[1, 2, self.pe(value=-1)], [loss]*3]:
            self.assertEqual(report.rank(loss, others, True), (4, 4, 100))
        self.assertEqual(report.rank(2, [1, loss, loss], True), (2, 4, 50))
        self.assertIsNone(self.pe(reason="TTM 亏损", url=""))
        self.assertIsNone(self.pe(reason="可能亏损"))
        self.assertIsNone(self.pe(value=0))
        self.assertIsNone(self.pe(value=-5, date="2026-12-01"))

    def test_size_is_independent_of_yoy_and_scaled_before_ranking(self):
        self.assertEqual(self.size(), 12500000)
        self.assertEqual(self.size(prior=0), self.size())
        self.assertEqual(self.size(revenue=0), 0)
        self.assertIsNone(self.size(start="2026-01-01"))
        self.assertIsNone(self.size(published="2026-12-01"))
        self.assertEqual(report.rank(self.size(), [5, 3000, 12500000], False), (1, 4, 25))

    def test_currency_conversion_requires_a_rate_known_by_the_cutoff(self):
        fx = dict(rate="1.20", date="2026-09-30", published="2026-10-02", url="https://example.org",
                  **{"from": "EUR", "to": "USD"})
        self.assertEqual(self.size(unit="EUR 百万", fx=fx), 15000000)
        self.assertIsNone(self.size(unit="EUR 百万"))
        self.assertIsNone(self.size(unit="EUR 百万", fx=dict(fx, published="2026-12-01")))
        self.assertIsNone(self.size(unit="人民币万元"))
