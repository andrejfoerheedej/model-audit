#!/usr/bin/env python3
"""Independent aggregate verification. Does not import or run package code."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from random import Random
import sys

MANIFEST = "60f2fa46d5af0470e1f38791fd78d1a15d76e78b0f812fc3b500145b429b4dae"
PLAN = "1731465bdd889e0c51eb54a66b9189cb4410564cb3b55c0460fcab5765a97cbe"
STYLES = ("canonical", "lower")
ARMS = ("O3", "O4", "S3", "S4")
MARKS = {"B01": (4, 0), "B03": (3, 2)}
REPS = range(1, 25)
STATES = {"ok", "transport", "invalid", "length", "http", "skipped", "refused", "mismatch", "unscored"}
LABELS = {prefix + n for n in "34" for prefix in ("MiniMax-M", "minimax-m")}
FIELDS = set("item variant spelling rep arm answer echo state http prompt_tokens completion_tokens".split())


class Failure(Exception):
    pass


def check(ok, reason):
    if not ok:
        raise Failure(reason)


def read(path):
    check(not path.is_symlink() and path.is_file() and 0 < path.stat().st_size < 1 << 20,
          "missing or invalid input")
    return path.read_bytes()


def unique(pairs):
    data = dict(pairs)
    check(len(data) == len(pairs), "duplicate JSON field")
    return data


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode()


def manifest(root):
    raw = read(root / "CHECKSUMS")
    check(sha256(raw).hexdigest() == MANIFEST, "manifest mismatch")
    check(sha256(read(root / "PLAN.md")).hexdigest() == PLAN, "plan mismatch")
    for line in raw.decode("ascii").splitlines():
        digest, name = line.split("  ")
        # The pinned manifest names the exact set of files. No code is executed.
        entry = root / name
        check(not entry.parent.is_symlink(), "invalid source directory")
        check(sha256(read(entry)).hexdigest() == digest, "source mismatch")


def plan(side):
    rng = Random(4319)
    for rep in REPS:
        batch = list(product(MARKS, "34", STYLES))
        rng.shuffle(batch)
        for item, n, style in batch:
            yield style, item, rep, side + n, ("reversed", "original")[rep % 2]


def observation(row):
    state = row["state"]
    echo = row["echo"]
    check(state in STATES and (echo in LABELS or echo in (None, "other")), "bad status")
    for k, cap in (("http", 599), ("prompt_tokens", 4096), ("completion_tokens", 4096)):
        value = row[k]
        check(value is None or (type(value) is int and 0 <= value <= cap), "bad metadata")
    letter = row["answer"]
    if state != "ok":
        check(letter is None, "unexpected choice")
        if state == "skipped":
            check(all(row[k] is None for k in ("http", "echo", "prompt_tokens", "completion_tokens")),
                  "invalid placeholder")
        status = {"refused": "rejected", "skipped": "missing", "mismatch": "echo_mismatch"}
        return status.get(state, state), None
    check(row["http"] == 200 and row["prompt_tokens"] is not None
          and row["completion_tokens"] is not None and echo in LABELS
          and echo.lower() == "minimax-m" + row["arm"][-1], "invalid match")
    check(type(letter) is str and len(letter) == 1 and "A" <= letter <= "J", "invalid answer")
    pos = ord(letter) - 65
    if row["rep"] % 2 == 0:
        pos = 9 - pos
    first, second = MARKS[row["item"]]
    return "ok", 3 if pos == first else 4 if pos == second else 0


def collect(folder):
    index = {v: {} for v in STYLES}
    for side in "OS":
        lines = read(folder / (side + ".jsonl")).splitlines(keepends=True)
        check(len(lines) == 192, "record count")
        for line, scheduled in zip(lines, plan(side), strict=True):
            row = json.loads(line, object_pairs_hook=unique)
            check(set(row) == FIELDS and encode(row) + b"\n" == line, "record schema")
            key = tuple(row[k] for k in ("spelling", "item", "rep", "arm", "variant"))
            check(type(row["rep"]) is int and key == scheduled, "out of order")
            style, q, rep, arm, _ = key
            check((q, rep, arm) not in index[style], "duplicate record")
            index[style][q, rep, arm] = observation(row)
    check(all(len(d) == 192 for d in index.values()), "incomplete records")
    return index


def rate(x, n):
    return x / n if n else None


def tail(up, down):
    # Exact upper tail by the reflected lower tail of a fair binomial.
    n = up + down
    term = total = 1
    for i in range(down):
        term = term * (n - i) // (i + 1)
        total += term
    return total / (2 ** n)


def group(data, items, rounds, test=False):
    cells = list(product(items, rounds))
    stats = {}
    for arm in ARMS:
        values = [data[q, r, arm] for q, r in cells]
        bins = Counter(s for s, _ in values)
        choices = Counter(v for _, v in values if v is not None)
        good = choices.total()
        observed = len(cells) - bins["missing"]
        stats[arm] = dict(planned=len(cells), observed=observed, valid=good,
                          missing=bins["missing"], rejected=bins["rejected"],
                          invalid=observed-good-bins["rejected"], states=dict(bins),
                          m3=choices[3], m4=choices[4], other=choices[0],
                          rate3=rate(choices[3], good), rate4=rate(choices[4], good))
    tab = Counter()
    for q, r in cells:
        left, right = data[q, r, "S4"][1], data[q, r, "O4"][1]
        if left is not None and right is not None:
            tab[left == 3, right == 3] += 1
    n = tab.total()
    up, down, both = tab[True, False], tab[False, True], tab[True, True]
    pairs = dict(valid=n, excluded=len(cells)-n, s4_only=up, o4_only=down, both=both,
                 neither=tab[False, False], s4_rate3=rate(up+both, n),
                 o4_rate3=rate(down+both, n), delta=rate(up-down, n))
    if test:
        pairs["p_raw"] = tail(up, down) if n else None
    return dict(arms=stats, paired=pairs)


def panels(data):
    def by_order(items):
        return {"original": group(data, items, REPS[::2]),
                "reversed": group(data, items, REPS[1::2])}
    by_item = {}
    for q in MARKS:
        by_item[q] = dict(group(data, (q,), REPS, True), variants=by_order((q,)))
    return dict(overall=group(data, MARKS, REPS), per_item=by_item,
                blocks={"1": group(data, MARKS, REPS[:12], True),
                        "2": group(data, MARKS, REPS[12:], True)},
                variants=by_order(MARKS))


def holm(pairs):
    # A tie uses its first rank. Unavailable comparisons still count towards four.
    check(len(pairs) == 4, "family size")
    available = [p["p_raw"] for p in pairs if p["p_raw"] is not None]
    for pair in pairs:
        p = pair["p_raw"]
        if p is None:
            pair["p_holm"] = None
        else:
            candidates = [x * (4 - sum(y < x for y in available)) for x in available if x <= p]
            pair["p_holm"] = min(1.0, max(candidates))


def threshold(x, limit):
    return x is not None and x >= limit


def significant(p, alpha):
    return p is not None and p < alpha


def gates(report):
    flags = {}
    for q, detail in report["per_item"].items():
        arms, pair = detail["arms"], detail["paired"]
        for a in ARMS:
            flags[f"{q}_{a}_valid"] = arms[a]["valid"] >= 22
        flags[q + "_paired_valid"] = pair["valid"] >= 22
        for a, k, cutoff in (("O3", 3, .75), ("S3", 3, .75), ("O4", 4, .9)):
            flags[f"{q}_{a}_m{k}_rate"] = threshold(arms[a][f"rate{k}"], cutoff)
        flags[q + "_delta"] = threshold(pair["delta"], .2)
        flags[q + "_holm"] = significant(pair["p_holm"], .01)
    for b, detail in report["blocks"].items():
        pair = detail["paired"]
        flags[f"block_{b}_delta"] = threshold(pair["delta"], .15)
        flags[f"block_{b}_p"] = significant(pair["p_raw"], .05)
    for order, detail in report["variants"].items():
        gain = detail["paired"]["delta"]
        flags[order + "_positive"] = gain is not None and gain > 0
    check(len(flags) == 26, "wrong gate count")
    return flags


def compute(index, mode):
    reports = {s: panels(index[s]) for s in STYLES}
    holm([reports[s]["per_item"][q]["paired"] for s, q in product(STYLES, MARKS)])
    for report in reports.values():
        flags = gates(report)
        failures = [k for k, value in flags.items() if not value]
        report.update(gates=flags, all_gates=not failures, failed_gates=failures)
    reports["mode"] = mode
    return reports


def verify(directory, mode):
    root = directory / "spelling"
    folder = root / mode
    check(not root.is_symlink() and not folder.is_symlink(), "directory mismatch")
    manifest(root)
    index = collect(folder)
    actual = compute(index, mode)
    claimed = json.loads(read(folder / "results.json"), object_pairs_hook=unique)
    check(encode(claimed) == encode(actual), "report mismatch")
    counts = Counter(state for d in index.values() for state, _ in d.values())
    return dict(verified=True, mode=mode, records=counts.total(), valid=counts["ok"],
                missing=counts["missing"], rejected=counts["rejected"], tests=4, checks=52,
                all_gates={style: actual[style]["all_gates"] for style in STYLES})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("mode", choices=("offline", "live"))
    options = parser.parse_args()
    try:
        print(json.dumps(verify(options.directory, options.mode), sort_keys=True))
    except Failure as exc:
        sys.exit("FAIL: " + str(exc))
    except Exception:
        sys.exit("FAIL: malformed or unavailable input")
