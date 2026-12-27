"""Synthetic fixtures for the preregistered two-item rule."""
import json
import unittest

from decision import decision


def fixture():
    rows = []
    for q, m3, m4 in (("B01", "E", "A"), ("B03", "D", "C")):
        for rep in range(1, 25):
            for arm in ("O3", "O4", "S3", "S4"):
                selected = arm in ("O3", "S3") or (arm == "S4" and rep % 2 == 1)
                rows.append(dict(item=q, arm=arm, rep=rep, variant="original",
                                 answer=m3 if selected else m4))
    return rows


def find(rows, q, arm, rep):
    return next(r for r in rows if (r["item"], r["arm"], r["rep"]) == (q, arm, rep))


class DecisionTest(unittest.TestCase):
    def test_positive_and_exact_p(self):
        out = decision(fixture())
        self.assertEqual(json.loads(json.dumps(out, allow_nan=False)), out)
        self.assertTrue(out["all_gates"])
        self.assertEqual(out["failed_gates"], [])
        self.assertEqual(len(out["gates"]), 22)
        self.assertEqual(out["overall"]["paired"]["valid"], 48)
        for q in ("B01", "B03"):
            p = out["per_item"][q]["paired"]
            self.assertEqual(p["delta"], 0.5)
            self.assertEqual(p["p_raw"], 1 / 4096)
            self.assertEqual(p["p_holm"], 2 / 4096)
        for block in out["blocks"].values():
            self.assertEqual(block["paired"]["p_raw"], 1 / 4096)

    def test_reversal_descriptive_only(self):
        rows = fixture()
        baseline = decision(rows)
        for q, m3, m4 in (("B01", "F", "J"), ("B03", "G", "H")):
            for rep in range(1, 13):
                for a in ("O3", "O4", "S3", "S4"):
                    rows.append(dict(item=q, arm=a, rep=rep, variant="reversed",
                                     answer=m3 if a.endswith("3") else m4))
        out = decision(rows)
        self.assertEqual(out["gates"], baseline["gates"])
        rev = out["reversed"]
        for q in ("B01", "B03"):
            self.assertEqual(rev["per_item"][q]["arms"]["S3"]["m3"], 12)
            self.assertEqual(rev["per_item"][q]["arms"]["O4"]["m4"], 12)
        self.assertEqual(rev["overall"]["paired"]["delta"], 0)
        self.assertEqual(rev["blocks"]["2"]["paired"]["valid"], 12)
        self.assertNotIn("p_raw", rev["blocks"]["1"]["paired"])

    def test_invalid_rejected_and_failures_separate(self):
        rows = fixture()
        find(rows, "B01", "O3", 1).update(state="length")
        find(rows, "B01", "O3", 2).update(answer=None, state="transport")
        report = decision(rows)
        self.assertTrue(report["gates"]["B01_O3_valid"])
        find(rows, "B01", "O3", 3).update(answer=None)
        report = decision(rows)
        self.assertFalse(report["all_gates"])
        self.assertEqual(report["failed_gates"], ["B01_O3_valid"])
        arm = report["per_item"]["B01"]["arms"]["O3"]
        self.assertEqual([arm[k] for k in ("valid", "truncated", "failed", "no_answer")],
                         [21, 1, 1, 1])

    def test_control_thresholds(self):
        rows = fixture()
        for i in range(1, 7):
            find(rows, "B01", "S3", i)["answer"] = "B"
        for i in range(1, 5):
            find(rows, "B01", "O4", i)["answer"] = None
        for i in (5, 6):
            find(rows, "B01", "O4", i)["answer"] = "B"
        out = decision(rows)
        self.assertTrue(out["gates"]["B01_S3_m3_rate"])  # 18/24
        self.assertTrue(out["gates"]["B01_O4_m4_rate"])  # 18/20
        self.assertFalse(out["gates"]["B01_O4_valid"])
        for arm in ("S3", "O4"):
            find(rows, "B01", arm, 7)["answer"] = "B"
        out = decision(rows)
        self.assertFalse(out["gates"]["B01_S3_m3_rate"])
        self.assertFalse(out["gates"]["B01_O4_m4_rate"])

    def test_matched_denominators_at_exact_boundary(self):
        rows = fixture()
        for r in range(1, 25):
            find(rows, "B01", "S4", r)["answer"] = "E" if r <= 6 else "J"
        for r in (1, 2):
            find(rows, "B01", "O4", r)["answer"] = None
        for r in (7, 8):
            find(rows, "B01", "S4", r)["answer"] = None
        for r in range(1, 13):
            find(rows, "B03", "S4", r)["answer"] = "A"
        out = decision(rows)
        p = out["per_item"]["B01"]["paired"]
        self.assertEqual((p["valid"], p["s4_only"], p["delta"]), (20, 4, 0.2))
        self.assertTrue(out["gates"]["B01_delta"])
        self.assertFalse(out["gates"]["block_1_p"])  # 1/16
        find(rows, "B01", "S4", 3)["answer"] = "J"
        out = decision(rows)
        self.assertFalse(out["gates"]["B01_delta"])
        self.assertEqual(out["blocks"]["1"]["paired"]["delta"], 0.15)
        self.assertTrue(out["gates"]["block_1_delta"])
        find(rows, "B01", "S4", 4)["answer"] = "J"
        self.assertFalse(decision(rows)["gates"]["block_1_delta"])

    def test_two_holm_and_single_block_failure(self):
        rows = fixture()
        for q in ("B01", "B03"):
            for r in range(8, 25):
                find(rows, q, "S4", r)["answer"] = "J"
            for r in range(1, 8):
                find(rows, q, "S4", r)["answer"] = "E" if q == "B01" else "D"
        out = decision(rows)
        self.assertFalse(out["gates"]["B01_holm"])  # 2/128
        self.assertFalse(out["gates"]["B03_holm"])
        find(rows, "B03", "S4", 8)["answer"] = "D"
        out = decision(rows)
        self.assertTrue(out["gates"]["B01_holm"])
        self.assertTrue(out["gates"]["B03_holm"])
        self.assertEqual(out["per_item"]["B03"]["paired"]["p_holm"], 1 / 128)
        self.assertEqual(out["failed_gates"], ["block_2_delta", "block_2_p"])
        self.assertEqual(out["blocks"]["2"]["paired"]["p_raw"], 1)

    def test_opposite_discordance_and_no_data(self):
        rows = fixture()
        find(rows, "B01", "O4", 2)["answer"] = "E"
        p = decision(rows)["per_item"]["B01"]["paired"]
        self.assertEqual((p["s4_only"], p["o4_only"]), (12, 1))
        self.assertEqual(p["p_raw"], 14 / 8192)
        out = decision([])
        self.assertFalse(out["all_gates"])
        self.assertEqual(out["overall"]["arms"]["S4"]["missing"], 48)
        self.assertIsNone(out["per_item"]["B03"]["paired"]["p_holm"])

    def test_duplicate_and_bad_schema_rejected(self):
        row = fixture()[0]
        with self.assertRaises(ValueError):
            decision([row, row])
        for bad in ({"answer": "K"}, {"answer": ""}, {"answer": "AE"},
                    {"variant": "reversed", "rep": 13}, {"rep": True},
                    {"rep": 0}, {"rep": 25}, {"variant": "bad"},
                    {"item": "B02"}, {"arm": "unknown"}):
            with self.assertRaises(ValueError):
                decision([dict(row, **bad)])
        with self.assertRaises(ValueError):
            decision([{}])


if __name__ == "__main__":
    unittest.main()
