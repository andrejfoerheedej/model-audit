"""Recompute six stratified Hamming tests and input count summaries offline."""
import csv
from itertools import combinations
import json
from pathlib import Path
import random
import re
from statistics import median


BASE = Path(__file__).resolve().parent
ARMS = ("O4", "O3", "S4", "S3")
PAIRS = tuple(combinations(ARMS, 2))
SEED = 0x135296B
DRAWS = 9999
WIDTH = 128
HIGH = 1000
HEADER = ["型号", "同题组", "原厂输入 token × 次数", "SophNet 输入 token × 次数",
          "同题每端重复", "两端请求体相同"]
EXPECTED_HOLM = {"O4-O3": 0.0006, "O4-S4": 0.0365, "O4-S3": 0.0087,
                 "O3-S4": 0.0006, "O3-S3": 0.0012, "S4-S3": 0.016}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def expand(cell):
    values = []
    for part in cell.split(" / "):
        match = re.fullmatch(r"([1-9][0-9]{0,3}) × (10|[1-9])", part)
        require(match, "bad token count or frequency")
        value, count = map(int, match.groups())
        require(not values or value > values[-1], "unsorted or duplicate bucket")
        values.extend([value] * count)
    require(len(values) == 10, "expected ten observations per side")
    return values


def input_counts(rows):
    groups = {"M3": {}, "M4": {}}
    for model, group, original, platform, repeats, same in rows:
        require(model in ("MiniMax-M3", "MiniMax-M4") and repeats == "10" and same == "是",
                "bad input metadata")
        by_group = groups[model[-2:]]
        require(re.fullmatch(r"题组 [1-6]", group) and group not in by_group,
                "unexpected or duplicate input group")
        x, y = expand(original), expand(platform)
        # Marginal histograms determine differences only if at least one
        # endpoint is constant. Never infer an ordering of individual calls.
        require(x[0] == x[-1] or y[0] == y[-1], "pair differences unidentified")
        by_group[group] = x, y

    result = {}
    for model, group in groups.items():
        require(len(group) == 6, "missing input group")
        pairs = [pair for x, y in group.values() for pair in zip(x, y)]
        differences = [y - x for x, y in pairs]
        high = [y - x for x, y in pairs if y >= HIGH]
        low = [y - x for x, y in pairs if y < HIGH]
        result[model] = {
            "pairs": len(pairs), "equal": differences.count(0),
            "delta_min": min(differences), "delta_median": median(differences),
            "delta_max": max(differences), "delta_sum": sum(differences),
            "high_count": len(high), "low_count": len(low),
            "high_delta_range": [min(high), max(high)] if high else None,
            "high_delta_median": median(high) if high else None,
            "low_delta_range": [min(low), max(low)] if low else None,
        }

    m3, m4 = result["M3"], result["M4"]
    require(all(x[0] == x[-1] and y[0] < HIGH <= y[-1]
                for x, y in groups["M3"].values()), "M3 within-group check")
    x, y = groups["M3"]["题组 1"]
    m3["group_1"] = {"original": x[0], "platform_min": y[0], "platform_max": y[-1]}
    require((x[0], y[0], y[-1]) == (224, 224, 1329), "group 1 values")
    require((m3["pairs"], m3["high_count"], m3["high_delta_range"],
             m3["high_delta_median"], m3["delta_sum"]) ==
            (60, 42, [1089, 1105], 1091, 45856), "M3 input summary")
    require((m4["pairs"], m4["equal"], m4["delta_min"], m4["delta_max"],
             m4["delta_sum"]) == (60, 55, -13, 13, 13), "M4 input summary")
    return result


def validate_aggregate(data):
    require(set(data) == {"mode", "tasks", "blocks", "comparisons"} and
            data["mode"] == "live" and len(data["tasks"]) == 6, "aggregate shape")
    totals = {a: dict(observed=0, valid=0, passed=0) for a in ARMS}
    complete, seen = [], set()
    for task in data["tasks"]:
        name, arms = task["task"], task["arms"]
        require(name not in seen and set(arms) == set(ARMS), "incomplete or duplicate task")
        seen.add(name)
        for a, counts in arms.items():
            require(set(counts) == {"observed", "valid", "passed", "unique"} and
                    all(type(v) is int for v in counts.values()) and
                    0 <= counts["passed"] <= counts["valid"] <= counts["observed"] == 10 and
                    0 <= counts["unique"] <= counts["valid"], "invalid task counts")
            for key in totals[a]:
                totals[a][key] += counts[key]
        if all(v["valid"] == 10 for v in arms.values()):
            complete.append(name)
    require(len(complete) == 5 and [b["task"] for b in data["blocks"]] == complete,
            "complete task list")
    for block in data["blocks"]:
        groups, matrix = block["groups"], block["equal_positions"]
        require(len(groups) == 40 and all(groups.count(k) == 10 for k in ARMS),
                "group sizes")
        require(len(matrix) == 40 and all(len(row) == 40 for row in matrix),
                "matrix shape")
        for i, row in enumerate(matrix):
            require(row[i] == WIDTH and all(type(x) is int and 0 <= x <= WIDTH
                    and x == matrix[j][i] for j, x in enumerate(row)), "invalid matrix")
    strict = {field: sum(v[field] for v in totals.values()) for field in totals[ARMS[0]]}
    require(strict == {"observed": 240, "valid": 237, "passed": 237}, "strict totals")
    return dict(strict, arms=totals)


def estimate(block, left, right, splits):
    labels = block["groups"]
    keys = [i for i, k in enumerate(labels) if k in (left, right)]
    matrix = block["equal_positions"]
    observed = tuple(i for i, x in enumerate(keys) if labels[x] == left)
    g = [[matrix[a][b] if a != b else 0 for b in keys] for a in keys]
    degree = list(map(sum, g))
    total = sum(degree) // 2

    def statistic(side):
        # T sums all unordered pairs. C sums pairs crossing the partition.
        # MMD² = 2(T-C)/90 - 2C/100 = (10T-19C)/450.
        within = sum(g[i][j] for i, j in combinations(side, 2))
        cross = sum(degree[i] for i in side) - 2 * within
        return 10 * total - 19 * cross

    return statistic(observed), map(statistic, splits)


def compare(blocks):
    rng = random.Random(SEED)
    dist = {k: [0] * DRAWS for k in PAIRS}
    observed = {k: 0 for k in PAIRS}
    for block in blocks:
        # Complementary splits yield the same statistic, so fix one index.
        splits = [(0, *rng.sample(range(1, 20), 9)) for _ in range(DRAWS)]
        for k in PAIRS:
            value, draws = estimate(block, *k, splits)
            observed[k] += value
            for i, x in enumerate(draws):
                dist[k][i] += x
    out = {}
    for k in PAIRS:
        hits = sum(x >= observed[k] for x in dist[k])
        out["-".join(k)] = {"mmd2": observed[k] / (450 * len(blocks)),
                           "p_raw": (hits + 1) / (DRAWS + 1)}
    previous = 0
    for i, row in enumerate(sorted(out.values(), key=lambda r: r["p_raw"])):
        previous = min(1, max(previous, row["p_raw"] * (len(out) - i)))
        row["p_holm"] = previous
    return out


def recompute():
    with (BASE / "input-counts.csv").open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        require(next(reader, None) == HEADER, "input columns")
        counts = input_counts(reader)
    data = json.loads((BASE / "aggregate.json").read_bytes())
    strict = validate_aggregate(data)
    comparisons = compare(data["blocks"])
    require(comparisons == data["comparisons"], "recomputed MMD or p-value mismatch")
    for row in comparisons.values():
        row["p_holm"] = round(row["p_holm"], 4)
    require({k: v["p_holm"] for k, v in comparisons.items()} == EXPECTED_HOLM,
            "expected Holm p-values")
    return {"input_counts": counts, "strict": strict,
            "complete_tasks": len(data["blocks"]), "comparisons": comparisons}


if __name__ == "__main__":
    print(json.dumps(recompute(), indent=2, allow_nan=False))
