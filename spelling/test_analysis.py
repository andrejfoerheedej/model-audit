"""Synthetic tests for the spelling analysis. No sampling or file access."""
import json
import unittest

from analysis import summarize


def fixture():
    rows = []
    for s in ("canonical", "lower"):
        for q, first, reverse in (("B01", "EA", "FJ"), ("B03", "DC", "GH")):
            for r in range(1, 25):
                pair = first if r % 2 else reverse
                for a in ("O3", "O4", "S3", "S4"):
                    m3 = a in ("O3", "S3") or (a == "S4" and r % 4 in (1, 2))
                    rows.append(dict(spelling=s, item=q, arm=a, rep=r, state="ok",
                                     variant="original" if r % 2 else "reversed",
                                     answer=pair[0 if m3 else 1]))
    return rows


def find(rows, a, r, q="B01", s="canonical"):
    return next(x for x in rows if (x["arm"], x["rep"], x["item"], x["spelling"])
                == (a, r, q, s))


class SpellingTests(unittest.TestCase):
    def test_complete(self):
        rows = fixture()
        self.assertEqual(len(rows), 384)
        out = summarize(rows)
        self.assertEqual(out, summarize(reversed(rows)))
        self.assertEqual(out, json.loads(json.dumps(out, allow_nan=False)))
        self.assertEqual(set(out), {"canonical", "lower"})
        for report in out.values():
            self.assertTrue(report["all_gates"])
            self.assertEqual(len(report["gates"]), 26)
            self.assertEqual(report["failed_gates"], [])
            self.assertEqual(report["overall"]["paired"]["valid"], 48)
            for unit in report["per_item"].values():
                pair = unit["paired"]
                self.assertEqual(pair["p_raw"], 1 / 4096)
                self.assertEqual(pair["p_holm"], 4 / 4096)
                for part in unit["variants"].values():
                    self.assertEqual(part["arms"]["O3"]["m3"], 12)
                    self.assertEqual(part["arms"]["O4"]["m4"], 12)
            for unit in report["blocks"].values():
                self.assertEqual(unit["paired"]["delta"], 0.5)
                self.assertEqual(unit["paired"]["p_raw"], 1 / 4096)

    def test_one_holm_family(self):
        rows = fixture()
        targets = iter((12, 10, 8, 7))
        for s in ("canonical", "lower"):
            for q in ("B01", "B03"):
                for i in (1, 2, 5, 6, 9)[:12 - next(targets)]:
                    find(rows, "S4", i, q, s)["answer"] = "B"
        out = summarize(rows)
        ps = [item["paired"]["p_holm"] for report in out.values()
              for item in report["per_item"].values()]
        self.assertEqual(ps, [4 / 4096, 3 / 1024, 2 / 256, 1 / 128])
        for row in rows:
            if row["arm"] == "S4" and row["rep"] <= 6:
                row["answer"] = "B"
        # Four equal raw p values of 1/256 pass separately but fail together.
        out = summarize(rows)
        for report in out.values():
            self.assertFalse(report["gates"]["B01_holm"])
            self.assertEqual(report["per_item"]["B01"]["paired"]["p_holm"], 4 / 256)

    def test_pairing_and_invalid(self):
        rows = fixture()
        find(rows, "S4", 1).update(state="rejected")
        find(rows, "S4", 2).update(echo="MiniMax-M3")
        rows.remove(find(rows, "O4", 3))
        find(rows, "O4", 4).update(answer=None)
        out = summarize(rows)
        self.assertTrue(out["lower"]["all_gates"])
        report = out["canonical"]
        unit = report["per_item"]["B01"]
        self.assertEqual(unit["arms"]["S4"]["rejected"], 1)
        self.assertEqual(unit["arms"]["S4"]["invalid"], 1)
        self.assertEqual(unit["arms"]["O4"]["missing"], 1)
        self.assertEqual(unit["arms"]["O4"]["invalid"], 1)
        self.assertTrue(report["gates"]["B01_S4_valid"])
        self.assertTrue(report["gates"]["B01_O4_valid"])
        self.assertFalse(report["gates"]["B01_paired_valid"])
        self.assertEqual(unit["paired"]["valid"], 20)
        self.assertEqual(unit["paired"]["delta"], 10 / 20)
        find(rows, "S4", 5).update(state="echo_mismatch")
        self.assertFalse(summarize(rows)["canonical"]["gates"]["B01_S4_valid"])

    def test_controls_and_pair_count_boundary(self):
        rows = fixture()
        for i in range(1, 7):
            find(rows, "S3", i)["answer"] = "B"
        for i in (1, 2):
            find(rows, "O4", i)["answer"] = None
        for i in (3, 4):
            find(rows, "O4", i)["answer"] = "B"
        report = summarize(rows)["canonical"]
        self.assertTrue(report["gates"]["B01_paired_valid"])  # 22
        self.assertTrue(report["gates"]["B01_S3_m3_rate"])  # 18/24
        self.assertTrue(report["gates"]["B01_O4_m4_rate"])  # 20/22
        find(rows, "S3", 7)["answer"] = "B"
        find(rows, "O4", 5)["answer"] = "B"
        report = summarize(rows)["canonical"]
        self.assertFalse(report["gates"]["B01_S3_m3_rate"])
        self.assertFalse(report["gates"]["B01_O4_m4_rate"])

    def test_strict_variant_positivity(self):
        rows = fixture()
        for row in rows:
            if row["arm"] == "S4" and row["spelling"] == "lower":
                if row["rep"] % 2 == 0:
                    row["answer"] = "B"
                else:
                    row["answer"] = "E" if row["item"] == "B01" else "D"
        report = summarize(rows)["lower"]
        self.assertEqual(report["failed_gates"], ["reversed_positive"])
        self.assertEqual(report["variants"]["reversed"]["paired"]["delta"], 0)

    def test_block_discordance_and_direction(self):
        rows = fixture()
        find(rows, "O4", 3)["answer"] = "E"
        p = summarize(rows)["canonical"]["per_item"]["B01"]["paired"]
        self.assertEqual((p["s4_only"], p["o4_only"]), (12, 1))
        self.assertEqual(p["p_raw"], 14 / 8192)
        for row in rows:
            if row["arm"] == "S4" and row["rep"] > 12:
                row["answer"] = "B"
        report = summarize(rows)["canonical"]
        self.assertTrue(report["gates"]["block_1_p"])
        self.assertFalse(report["gates"]["block_2_p"])
        self.assertFalse(report["gates"]["block_2_delta"])
        self.assertEqual(report["blocks"]["2"]["paired"]["p_raw"], 1)

    def test_missing_test_keeps_holm_family(self):
        rows = [r for r in fixture() if r["spelling"] == "canonical"]
        out = summarize(rows)
        self.assertFalse(out["lower"]["all_gates"])
        self.assertIsNone(out["lower"]["per_item"]["B01"]["paired"]["p_holm"])
        self.assertEqual(out["canonical"]["per_item"]["B01"]["paired"]["p_holm"], 4 / 4096)
        self.assertIsNone(summarize([])["lower"]["overall"]["paired"]["delta"])

    def test_bad_schema(self):
        r = fixture()[0]
        for invalid in ({"rep": 25}, {"rep": True}, {"arm": "unknown"},
                        {"spelling": "other"}, {"variant": "reversed"}, {"item": "B02"}):
            with self.assertRaises(ValueError):
                summarize([dict(r, **invalid)])
        with self.assertRaises(ValueError):
            summarize([r, r])


if __name__ == "__main__":
    unittest.main()
