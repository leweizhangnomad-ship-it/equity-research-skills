import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/industry-valuation-trend/scripts"))
import operating


class IndustryCycleTest(unittest.TestCase):
    ends = operating.quarter_ends("2026-11")

    def row(self, end, published, sales, profit):
        return dict(end=end, period=end, published=published, currency="CNY", revenue=sales, profit=profit)

    def test_pair_uses_available_revision_and_accepts_a_loss(self):
        q = self.row(self.ends[0], "2026-10-15", 125, -5)
        base = self.row(self.ends[4], "2025-10-25", 100, -10)
        values = {"a":{"rows":[base, q, dict(q,published="2026-11-30",profit=500)],"sources":["filing"]}}
        reports = operating.paired_statements(values, "2026-11-30")["a"]
        growth, margin, *_ = operating.pair(reports[self.ends[0]], reports[self.ends[4]])
        self.assertAlmostEqual(growth, 25)
        self.assertAlmostEqual(margin, 6)
        self.assertIsNone(operating.pair(q,dict(base,currency="USD")))
        self.assertIsNone(operating.pair(q,dict(base,period="2025-06-30")))

    def test_partial_latest_disclosures_and_recent_joiners(self):
        roster = {"members":[dict(id=i,memberships=[dict(leaf="sector",start="2024-01-01")]) for i in range(5)]}
        roster["members"].append(dict(id=5,memberships=[dict(leaf="sector",start="2026-10-01")]))
        by_id = {}
        for i in range(3):
            by_id[i] = {end:self.row(end,end,125 if j==1 else 100,20 if j==1 else 8)
                        for j,end in enumerate(self.ends) if j in (1,5)}
        latest, rows = operating.business(roster,by_id,{"sector"},self.ends)
        self.assertEqual((rows[0]["total"],rows[0]["stage"]), (5,"经营数据不足"))
        self.assertEqual((latest["end"], latest["n"],latest["stage"]), (self.ends[1],3,"经营普遍改善"))

    def test_breadth_uses_six_matched_months_and_separate_pe_ps(self):
        days = [f"2026-{m:02d}-01" for m in range(1,7)]
        q = {d: (10 if i<3 else 12, 4 if i<3 else 2) for i,d in enumerate(days)}
        intervals = [dict(leaf="x",start="2025-01-01")]
        changed = [dict(leaf="x",start="2026-03-01")]
        result = operating.breadth(days,{"x"},[(intervals,q),(changed,q),(intervals,dict(q,**{days[0]:(-1,4)}))])
        self.assertEqual(result,dict(eligible=2,pe=[1,0,0],ps=[0,0,2]))

if __name__ == "__main__":
    unittest.main()
