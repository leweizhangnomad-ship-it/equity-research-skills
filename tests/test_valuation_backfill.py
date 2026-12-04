import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/peer-valuation/scripts"))
import quotes
import report


class ValuationBackfillTest(unittest.TestCase):
    def test_missing_pe_keeps_current_ps_and_selects_nearest_observation(self):
        t = "2026-10-02"
        now = [{"ticker": "ABC", "date": t, "pe": None, "ps": 3}]
        history = [
            {"ticker": "ABC", "date": "2026-09-29", "pe": 9, "ps": 1},
            {"ticker": "ABC", "date": "2026-10-01", "pe": 11, "ps": 2},
        ]
        with patch.object(quotes, "us_rows", side_effect=[now, history]):
            q = quotes.usa(t, ["ABC"])["ABC"]
        self.assertEqual((q["pe"], q["pe_date"]), (11, "2026-10-01"))
        self.assertEqual((q["ps"], q["ps_date"]), (3, t))
        self.assertIsNone(q["date"])

    def test_no_positive_substitution_or_future_leak(self):
        row = quotes.quote("2026-10-02", "test")
        quotes.accept(row, [
            {"date": "2026-10-05", "pe": 6, "ps": 1},
            {"date": "2026-10-02", "pe": -1, "ps": None},
            {"date": "2026-09-30", "pe": 7, "ps": "NaN"},
        ])
        self.assertEqual(row["pe"], -1)
        self.assertIsNone(row["ps_date"])
        d = datetime.fromisoformat("2026-10-02T16:00:00-04:00")
        data = {"date": row["pe_date"], "value": row["pe"], "url": "https://example.org", "basis": "test"}
        for day, value, expected in [(row["pe_date"], -1, report.LOSS_SORT_KEY), ("2026-10-05", 6, None), ("2026-10-01", 7, 7)]:
            pe, _ = report.metric({"pe": dict(data, date=day, value=value)}, "pe", d, {"pe": "test"})
            self.assertEqual(pe, expected)

    def test_china_skips_suspension_and_preserves_the_latest_nonpositive_pe(self):
        bs = Mock()
        bs.login.return_value.error_code = "0"
        def query(rows):
            response = Mock(error_code="0")
            response.next.side_effect = [True] * len(rows) + [False]
            response.get_row_data.side_effect = rows
            return response
        bs.query_history_k_data_plus.side_effect = [
            query([("2025-05-09", "sh.600519", "0", 90, 9)]),
            query([("2025-05-06", "sh.600519", "1", 30, 4),
                   ("2025-05-08", "sh.600519", "1", -2, "")]),
        ]
        with patch.dict(sys.modules, {"baostock": bs}):
            row = quotes.china("2025-05-09", ["600519.SH"])["600519.SH"]
        self.assertEqual((row["pe"], row["pe_date"]), (-2, "2025-05-08"))
        self.assertEqual((row["ps"], row["ps_date"]), (4, "2025-05-06"))
        bs.logout.assert_called_once()

    def test_walks_past_an_empty_page_of_metrics(self):
        t = "2026-10-02"
        blanks = [{"ticker": "ABC", "date": "2026-09-30", "pe": None, "ps": 5}] * 128
        previous = [{"ticker": "ABC", "date": "2026-02-02", "pe": 12, "ps": 4}]
        with patch.object(quotes, "us_rows", side_effect=[[], blanks, previous]) as fetch:
            row = quotes.usa(t, ["ABC"])["ABC"]
        self.assertEqual(fetch.call_args.args[-1], 128)
        self.assertEqual((row["pe_date"], row["ps_date"]), ("2026-02-02", "2026-09-30"))
