import json
import unittest

import classifier as c


def row(q, a, r, v):
    return {"item": q, "arm": a, "rep": r, "features": v, "ignored": True}


A, B, TIE = [1, 0], [0, 1], [1, 1]
ITEMS = [f"I{i:02}" for i in range(1, 9)]


def calibration(items=ITEMS):
    return [row(q, a, r, v) for q in items for a, v in (("O3", A), ("O4", B))
            for r in range(1, 6)]


class ClassifierTests(unittest.TestCase):
    def test_selection_complete_balanced_and_ordered(self):
        items = [f"I{i:02}" for i in range(1, 37)]
        data = calibration(items)
        for x in data:
            if x["item"] == "I01" and x["arm"] == "O4":
                x["features"] = TIE  # still perfect LOO but smaller MMD
            if x["item"] == "I02" and x["rep"] == 2:
                x["features"] = None
            if x["item"] == "I03":
                x["features"] = A
        data.extend(row(q, "S3", 1, B) for q in items)
        self.assertEqual(c.select(reversed(data)), items[3:11])
        self.assertEqual(c.select(calibration()), ITEMS)
        with self.assertRaises(ValueError):
            c.select(calibration()[1:])

    def test_leave_one_out_and_negative_mmd(self):
        # Both empirical groups are identical. Holding out one sample makes
        # its own class strictly less similar than the other class every time.
        data = calibration(["I01"])
        for x in data:
            x["features"] = A if x["rep"] <= 3 else B
        acc, mmd = c._rank(c._training(data)["I01"])
        self.assertEqual(acc, 0)
        self.assertAlmostEqual(float(mmd), -0.24)
        for x in data:
            x["features"] = A
        self.assertEqual(c._rank(c._training(data)["I01"]), (0.5, 0))

    def test_single_row_uses_only_features_and_item(self):
        train = calibration()
        for vec, label in [([9, 1], 3), ([1, 10], 4), (TIE, 0), ([0, 0], 0), (None, 0)]:
            self.assertEqual(c.classify(train, {"item": ITEMS[0], "features": vec}), label)
        for x in train:
            x["features"] = [0] * 8 + x["features"]
        self.assertEqual(c.classify(train, row(ITEMS[0], "S4", 5, [0] * 8 + B)), 4)

    def test_blocks_and_exact_tests(self):
        # Block 1 has one upward discordance per item. Block 2 reverses it
        # for the first two items, leaving six increases and two tied items.
        valid = []
        for i, q in enumerate(ITEMS):
            for r in range(1, 13):
                valid.extend([row(q, "O3", r, A), row(q, "S3", r, A),
                              row(q, "O4", r, A if i < 2 and r == 7 else B),
                              row(q, "S4", r, A if r == 1 else B)])
        out = c.summary(calibration(), valid)
        self.assertEqual(json.loads(json.dumps(out, allow_nan=False)), out)
        seg = out["overall"]
        self.assertEqual(seg["sensitivity_O3"], 1)
        self.assertEqual(seg["specificity_O4"], 94 / 96)
        self.assertEqual(seg["positive_control_S3"], 1)
        mc = seg["mcnemar"]
        self.assertEqual(mc["paired"], 96)
        self.assertEqual(mc["paired_delta"], 6 / 96)
        self.assertEqual(mc["p_one_sided"], (45 + 10 + 1) / 1024)
        self.assertEqual(seg["sign"]["p_one_sided"], 1 / 64)
        self.assertEqual(out["blocks"]["1"]["mcnemar"]["p_one_sided"], 1 / 256)
        self.assertEqual(out["blocks"]["2"]["mcnemar"]["p_one_sided"], 1)
        self.assertEqual(out["per_item"][ITEMS[0]]["sign"]["unchanged"], 1)
        self.assertEqual(out["per_item_blocks"][ITEMS[0]]["2"]["arms"]["O4"]["vote3"], 1)

    def test_invalid_unpaired_and_tie(self):
        q = ITEMS[0]
        v = [row(q, "S4", 1, A), row(q, "O4", 1, TIE),
             row(q, "S4", 2, A), row(q, "O4", 2, None),
             row(q, "O4", 3, A), row(q, "S4", 3, [0, 0]),
             row(q, "S4", 4, A), row(q, "O4", 5, B)]
        out = c.summary(calibration(), v)
        seg = out["overall"]
        self.assertEqual(seg["mcnemar"]["paired"], 1)
        self.assertEqual(seg["mcnemar"]["p_one_sided"], 0.5)
        self.assertEqual(seg["sign"]["missing"], 7)
        self.assertEqual(seg["arms"]["O4"]["tie"], 1)
        self.assertEqual(seg["arms"]["O4"]["invalid"], 1)
        self.assertEqual(seg["arms"]["O4"]["missing"], 92)
        self.assertEqual(seg["specificity_O4"], 1 / 3)
        self.assertEqual(seg["non3_rate_O4"], 2 / 3)
        self.assertIsNone(out["blocks"]["2"]["mcnemar"]["p_one_sided"])
        self.assertIsNone(seg["sensitivity_O3"])

    def test_no_discordance(self):
        v = [row(ITEMS[0], a, 1, TIE) for a in ("S4", "O4")]
        seg = c.summary(calibration(), v)["overall"]
        self.assertEqual(seg["sign"]["p_one_sided"], 1)
        self.assertEqual(seg["mcnemar"]["p_one_sided"], 1)

    def test_bad_schema_and_duplicate(self):
        data = calibration()
        for invalid in ([True, 2], [-1, 0], [0.1], [], [1] * 257, [1, 0, 1]):
            with self.assertRaises(ValueError):
                c.classify(data, row(ITEMS[0], "S4", 1, invalid))
        with self.assertRaises(ValueError):
            c.select(data + [data[0]])
        with self.assertRaises(ValueError):
            c.summary(data, [row(ITEMS[0], "S4", 13, A)])
        with self.assertRaises(ValueError):
            c.summary(data, [row("outside", "S4", 1, A)])


if __name__ == "__main__":
    unittest.main()
