#!/usr/bin/env python3
"""Independent Python 3.11+ audit. Usage: verify_blind.py UNPACKED offline|live.

Reads data only. Never imports or executes any code from the sampled package.
A match proves internal consistency, not the origin of the samples or service.
"""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from math import sqrt
from pathlib import Path
from random import Random
import sys

PLAN = "1ea760a121ec7d1eb0078b60ec944ef601bca3ac08ff4761a7fba6873af618c4"
BANK = "1b0017b11f4a60d73f65d2d7b6610fa64728c2bad9a8bb0a7774106903f8702a"
ARMS = ("O3", "O4", "S3", "S4")
COLUMNS = set("item arm rep state features http prompt_tokens completion_tokens".split())
STATES = set("ok unscored length transport invalid mismatch http".split())


class AuditFailure(Exception):
    """Only constant, non-sensitive messages may be printed."""


def require(condition, reason):
    if not condition:
        raise AuditFailure(reason)


def read(path, maximum=1 << 20):
    require(not path.is_symlink() and path.is_file() and
            0 < path.stat().st_size <= maximum, "file missing or invalid")
    return path.read_bytes()


def unique(pairs):
    seen = dict(pairs)
    require(len(seen) == len(pairs), "duplicate JSON key")
    return seen


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def check_plan(root):
    plan = read(root / "PLAN")
    require(sha256(plan).hexdigest() == PLAN, "plan mismatch")
    for line in plan.decode("ascii").splitlines():
        digest, name = line.split("  ")
        require(sha256(read(root / name)).hexdigest() == digest, "manifest mismatch")
    data = read(root / "items.json")
    require(sha256(data).hexdigest() == BANK, "bank mismatch")
    bank = json.loads(data, object_pairs_hook=unique)
    ids = [f"{kind}{i:02d}" for kind, n in (("I", 24), ("B", 12)) for i in range(1, n+1)]
    require(ids == [q["id"] for q in bank] and len({q["key"] for q in bank}) == 36,
            "item set mismatch")
    return ids


def schedule(items, phase):
    fitting = phase == "fit"
    side = "O" if fitting else phase
    rng = Random(151 if fitting else 312)
    for r in range(1, 6 if fitting else 13):
        group = sorted(items)
        rng.shuffle(group)
        for index, q in enumerate(group):
            arm = 4 - ((index + r) & 1)
            yield q, side + str(arm), r
            yield q, side + str(7 - arm), r


def observations(folder, phase, items):
    lines = read(folder / (phase + ".jsonl")).splitlines(keepends=True)
    order = list(schedule(items, phase))
    require(len(lines) == len(order), "wrong record count")
    values = {}
    for expected, buf in zip(order, lines, strict=True):
        row = json.loads(buf, object_pairs_hook=unique)
        require(set(row) == COLUMNS and canonical(row) + b"\n" == buf, "record schema")
        require(type(row["rep"]) is int and (row["item"], row["arm"], row["rep"]) == expected
                and expected not in values, "record order or duplicate")
        state = row["state"]
        require(state in STATES, "unknown state")
        for col, upper in (("http", 599), ("prompt_tokens", 4096), ("completion_tokens", 2048)):
            x = row[col]
            require(x is None or (type(x) is int and 0 <= x <= upper), "invalid integer field")
        if state in {"ok", "length", "unscored"}:
            require(row["http"] == 200 and row["prompt_tokens"] is not None
                    and row["completion_tokens"] is not None, "missing usage")
        vec = row["features"]
        if state == "ok":
            size, bound = (10, 1) if expected[0][0] == "B" else (256, 512)
            require(type(vec) is list and len(vec) == size
                    and all(type(k) is int and k >= 0 for k in vec)
                    and 1 <= sum(vec) <= bound, "invalid observation")
            # Sparse dot products skip all empty coordinates.
            values[expected] = {i: k for i, k in enumerate(vec) if k}
        else:
            require(vec is None, "unexpected observation")
            values[expected] = None
    return values


def cosine(x, y):
    dot = sum(value * y.get(i, 0) for i, value in x.items())
    if not dot:
        return 0
    squared = sum(k**2 for k in x.values()) * sum(k**2 for k in y.values())
    return Fraction.from_float(dot / sqrt(squared))


def calibration_score(pool):
    # Each half contains five observations. Store the two class totals for each
    # row of the off-diagonal Gram matrix, updating both endpoints of an edge.
    affinity = [[0, 0] for _ in pool]
    for i, x in enumerate(pool):
        for j in range(i):
            w = cosine(x, pool[j])
            affinity[i][j // 5] += w
            affinity[j][i // 5] += w
    credit = 0
    separation = 0
    for i, (left, right) in enumerate(affinity):
        same, other = (left, right) if i < 5 else (right, left)
        # LOO compares same/4 vs other/5. Their signed difference, summed
        # over all observations, is five times the unbiased kernel MMD².
        contrast = 5 * same - 4 * other
        credit += (contrast >= 0) + (contrast > 0)
        separation += contrast
    return Fraction(credit, 20), separation / 100


def select(fit, ids):
    pools = {}
    ordered = []
    for q in ids:
        pool = [fit[q, a, r] for a in ARMS[:2] for r in range(1, 6)]
        if None in pool:
            continue
        accuracy, distance = calibration_score(pool)
        ordered.append((-accuracy, -distance, q))
        pools[q] = pool
    require(len(ordered) >= 8, "insufficient complete items")
    return {q: pools[q] for _, _, q in sorted(ordered)[:8]}


def vote(pool, vector):
    if vector is None:
        return None
    margin = sum(cosine(vector, left) - cosine(vector, right)
                 for left, right in zip(pool[:5], pool[5:], strict=True))
    return 0 if margin == 0 else 3 if margin > 0 else 4


def exact_tail(plus, minus):
    # Symmetry gives P(X >= plus) = P(X <= minus) at p = 1/2.
    n = plus + minus
    term = count = 1
    for k in range(1, minus + 1):
        term = term * (n + 1 - k) // k
        count += term
    return count / 2**n


def rate(n, total):
    return n / total if total else None


def segment(votes, questions, rounds):
    keys = list(product(questions, rounds))
    arms = {}
    for arm in ARMS:
        counts = Counter(votes[q, arm, r] for q, r in keys)
        n = len(keys) - counts[None]
        arms[arm] = dict(expected=len(keys), observed=len(keys), valid=n, invalid=counts[None],
                         missing=0, vote3=counts[3], vote4=counts[4], tie=counts[0],
                         rate3=rate(counts[3], n), rate4=rate(counts[4], n))

    binary = Counter()
    balance = Counter()
    for q, r in keys:
        a, b = votes[q, "S4", r], votes[q, "O4", r]
        if a is None or b is None:
            continue
        binary[a == 3, b == 3] += 1
        balance[q] += int(a == 3) - int(b == 3)
    n = binary.total()
    plus, minus = binary[True, False], binary[False, True]
    up = sum(x > 0 for x in balance.values())
    down = sum(x < 0 for x in balance.values())
    pairs = dict(paired=n, excluded=len(keys)-n, s4_only3=plus, o4_only3=minus,
                 both3=binary[True, True], neither3=binary[False, False],
                 paired_delta=rate(plus-minus, n),
                 p_one_sided=exact_tail(plus, minus) if n else None)
    sign = dict(increase=up, decrease=down, unchanged=len(balance)-up-down,
                missing=len(questions)-len(balance), p_one_sided=exact_tail(up, down) if n else None)
    ref = arms["O4"]
    return dict(arms=arms, mcnemar=pairs, sign=sign, sensitivity_O3=arms["O3"]["rate3"],
                positive_control_S3=arms["S3"]["rate3"], specificity_O4=ref["rate4"],
                non3_rate_O4=rate(ref["vote4"] + ref["tie"], ref["valid"]))


def decide(overall, blocks):
    arms, mc = overall["arms"], overall["mcnemar"]

    def hits(arm, col, percent):
        row = arms[arm]
        return row["valid"] > 0 and 100 * row[col] >= percent * row["valid"]

    def delta(table, threshold):
        return table["paired"] > 0 and 100 * (table["s4_only3"] - table["o4_only3"]) >= threshold * table["paired"]

    def significant(table, level):
        p = table["p_one_sided"]
        return p is not None and p < level

    replicated = [delta(b["mcnemar"], 10) and significant(b["mcnemar"], 0.05)
                  for b in blocks.values()]
    return dict(coverage=min(mc["paired"], *(a["valid"] for a in arms.values())) >= 90,
                reference=hits("O3", "vote3", 80) and hits("O4", "vote4", 90),
                control=hits("S3", "vote3", 80), effect=delta(mc, 20),
                pooled=significant(mc, 0.01), questions=significant(overall["sign"], 0.05),
                replication=all(replicated))


def verify(root, mode):
    ids = check_plan(root)
    folder = root / mode
    require(not folder.is_symlink(), "invalid mode directory")
    fit = observations(folder, "fit", ids)
    selected = select(fit, ids)
    votes = {}
    for source in ("O", "S"):
        validation = observations(folder, source, selected)
        for key, vec in validation.items():
            votes[key] = vote(selected[key[0]], vec)
    require(len(votes) == 384, "validation count")
    result = dict(selected=list(selected), mode=mode, per_item={}, per_item_blocks={})
    for group in [list(selected)] + [[q] for q in selected]:
        whole = segment(votes, group, range(1, 13))
        parts = {str(i + 1): segment(votes, group, range(1 + 6*i, 7 + 6*i)) for i in range(2)}
        if len(group) == 1:
            result["per_item"][group[0]] = whole
            result["per_item_blocks"][group[0]] = parts
        else:
            result.update(overall=whole, blocks=parts)
    result["gates"] = decide(result["overall"], result["blocks"])
    result["all_gates"] = all(result["gates"].values())
    report = json.loads(read(folder / "results.json"), object_pairs_hook=unique)
    require(canonical(result) == canonical(report), "report mismatch")
    return dict(verified=True, mode=mode, items=len(ids), calibration=len(fit),
                selected_count=len(selected), validation=len(votes), segments=27,
                gates=result["gates"], all_gates=result["all_gates"])


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("directory", type=Path)
    args.add_argument("mode", choices=("offline", "live"))
    opts = args.parse_args()
    try:
        result = verify(opts.directory, opts.mode)
    except AuditFailure as e:
        print("FAIL:", e, file=sys.stderr)
        return 1
    except Exception:
        print("FAIL: unreadable or malformed input", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
