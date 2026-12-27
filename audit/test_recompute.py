"""Offline checks. No fixture files or external connections are needed."""
import csv
import json
import unittest

import recompute as r


def aggregate():
    return json.loads((r.BASE / "aggregate.json").read_bytes())


def counts():
    with (r.BASE / "input-counts.csv").open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))[1:]


class ReplayTest(unittest.TestCase):
    def test_report(self):
        report = r.recompute()
        self.assertEqual(report["strict"]["passed"], 237)
        self.assertEqual(report["strict"]["valid"], 237)
        self.assertEqual(report["strict"]["observed"], 240)
        self.assertEqual(report["complete_tasks"], 5)
        self.assertEqual(len(report["comparisons"]), 6)
        self.assertEqual(sorted(x["p_holm"] for x in report["comparisons"].values()),
                         [0.0006, 0.0006, 0.0012, 0.0087, 0.016, 0.0365])
        m3 = report["input_counts"]["M3"]
        self.assertEqual((m3["high_count"], m3["pairs"]), (42, 60))
        self.assertEqual(m3["high_delta_range"], [1089, 1105])
        self.assertEqual(m3["group_1"], {"original": 224, "platform_min": 224,
                                        "platform_max": 1329})
        self.assertEqual(report["input_counts"]["M4"]["equal"], 55)

    def test_frequency_validation(self):
        for value in ("224 × 9", "224 × 6 / 224 × 4", "224 × 10 / 225 × 1", ""):
            with self.assertRaises(ValueError):
                r.expand(value)
        with self.assertRaises(ValueError):
            r.input_counts(counts()[:-1])

    def test_unidentified_pairing(self):
        rows = counts()
        rows[0][2] = "224 × 5 / 225 × 5"
        with self.assertRaisesRegex(ValueError, "unidentified"):
            r.input_counts(rows)

    def test_changed_input_count(self):
        rows = counts()
        rows[0][3] = rows[0][3].replace("1329", "1328")
        with self.assertRaises(ValueError):
            r.input_counts(rows)

    def test_invalid_matrix(self):
        data = aggregate()
        mat = data["blocks"][0]["equal_positions"]
        mat[0][1] = (mat[1][0] + 1) % 129
        with self.assertRaisesRegex(ValueError, "matrix"):
            r.validate_aggregate(data)

    def test_invalid_task_counts(self):
        data = aggregate()
        data["tasks"][0]["arms"]["O4"]["passed"] -= 1
        with self.assertRaisesRegex(ValueError, "strict totals"):
            r.validate_aggregate(data)

    def test_equal_and_separated_outputs(self):
        labels = ["O4"] * 10 + ["S4"] * 10
        for different, expected in ((False, 0), (True, 256)):
            matrix = [[128 if not different or i == j else 0 for j in labels]
                      for i in labels]
            block = {"groups": labels, "equal_positions": matrix}
            value, draws = r.estimate(block, "O4", "S4", [tuple(range(10, 20))])
            self.assertEqual(value, expected * 450)
            self.assertEqual(list(draws), [value])


if __name__ == "__main__":
    unittest.main()
