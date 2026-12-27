#!/usr/bin/env python3
"""Audit two-item confirmation records without importing or executing package code.

Run as python3 -B evidence/verify_confirm.py UNPACKED offline|live.
Reads the fixed manifest and response records. For Messages use --messages. The result concerns consistency, not provenance.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from random import Random
import sys

MANIFEST = "26e0b224cd829c77c753ec8268923682f6af5a6ff83607995347eb7393c01ecd"
# Zero-based indices in the original, semantic option order.
CHOICE = {"B01": (4, 0), "B03": (3, 2)}
ARMS = ("O3", "O4", "S3", "S4")
SIZE = {"original": 24, "reversed": 12}
FIELDS = set("rep arm item variant state answer http prompt_tokens completion_tokens".split())


class Failure(Exception):
    pass


def check(condition, reason):
    if not condition:
        raise Failure(reason)


def read(path):
    check(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size < 1 << 20,
          "invalid file")
    return path.read_bytes()


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "duplicate key")
    return result


def raw(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def schedule(provider):
    rng = Random(83561)
    for part in range(2):
        batch = []
        for variant, total in SIZE.items():
            start = part * (total // 2) + 1
            batch.extend(product(CHOICE, (variant,), range(start, start + total // 2)))
        rng.shuffle(batch)
        for i, (item, variant, rep) in enumerate(batch):
            for suffix in ("43", "34")[i % 2]:
                yield variant, item, rep, provider + suffix


def decode(row):
    for field, maximum in (("http", 599), ("prompt_tokens", 4096), ("completion_tokens", 2048)):
        x = row[field]
        check(x is None or (type(x) is int and 0 <= x <= maximum), "invalid metadata")
    state, letter = row["state"], row["answer"]
    if 'echo' in row:
        check(row['echo'] in (None,'MiniMax-M4','MiniMax-M3','minimax-m3','minimax-m4','other'), 'echo category')
        if state == 'mismatch':
            check(letter is None and row['http']==200 and row['echo'].lower()!='minimax-m'+row['arm'][-1], 'mismatch')
            return 'no_answer'
        if state in ('ok','length','unscored'):
            check(row['echo'] and row['echo'].lower()=='minimax-m'+row['arm'][-1], 'unexpected model')
    if state == "ok":
        check(row["http"] == 200 and row["prompt_tokens"] is not None
              and row["completion_tokens"] is not None and isinstance(letter, str)
              and len(letter) == 1 and "A" <= letter <= "J", "invalid answer")
        index = ord(letter) - ord("A")
        if row["variant"] == "reversed":
            index = 9 - index
        first, second = CHOICE[row["item"]]
        return "m3" if index == first else "m4" if index == second else "other"
    check(letter is None and state in {"http", "transport", "invalid", "length", "unscored"},
          "invalid status")
    if state == "length":
        return "truncated"
    if state == "unscored" and row["http"] == 200:
        return "no_answer"
    return "failed"


def votes(folder):
    out = {}
    for p in "OS":
        lines = read(folder / (p + ".jsonl")).splitlines(keepends=True)
        check(len(lines) == 144, "record count")
        for line, expected in zip(lines, schedule(p), strict=True):
            row = json.loads(line, object_pairs_hook=unique)
            check(set(row) == FIELDS and raw(row) + b"\n" == line, "record schema")
            key = row["variant"], row["item"], row["rep"], row["arm"]
            check(type(row["rep"]) is int and key == expected and key not in out,
                  "invalid order or duplicate")
            out[key] = decode(row)
    check(len(out) == 288, "incomplete sample")
    return out


def tail(up, down):
    # Coefficients of (1+x)^n; symmetry gives P(X >= up) = P(X <= down).
    terms = [1]
    for _ in range(up + down):
        terms = [a + b for a, b in zip([0] + terms, terms + [0])]
    return sum(terms[:down + 1]) / sum(terms)


def divide(number, total):
    return number / total if total else None


def summary(data, variant, items, rounds, test):
    cells = list(product((variant,), items, rounds))
    n = len(cells)
    arms = {}
    valid = ("m3", "m4", "other")
    for arm in ARMS:
        count = Counter(data[cell + (arm,)] for cell in cells)
        size = sum(count[k] for k in valid)
        arms[arm] = dict(planned=n, observed=n, valid=size, missing=0,
                         **{k: count[k] for k in (*valid, "truncated", "failed", "no_answer")},
                         rate3=divide(count["m3"], size), rate4=divide(count["m4"], size))
    pairs = Counter()
    for cell in cells:
        left = data[cell + ("S4",)]
        right = data[cell + ("O4",)]
        if left in valid and right in valid:
            pairs[left == "m3", right == "m3"] += 1
    total = pairs.total()
    plus, minus, both = pairs[True, False], pairs[False, True], pairs[True, True]
    stats = dict(valid=total, excluded=n-total, s4_only=plus, o4_only=minus, both=both,
                 neither=pairs[False, False], s4_rate3=divide(plus+both, total),
                 o4_rate3=divide(minus+both, total), delta=divide(plus-minus, total))
    if test:
        stats["p_raw"] = tail(plus, minus) if total else None
    return dict(arms=arms, paired=stats)


def panels(data, variant):
    n = SIZE[variant]
    reps = range(1, n+1)
    test = variant == "original"
    by_item = {q: summary(data, variant, [q], reps, test) for q in CHOICE}
    chunks = {"1": reps[:n//2], "2": reps[n//2:]}
    blocks = {b: summary(data, variant, CHOICE, r, test) for b, r in chunks.items()}
    if test:
        # With two hypotheses the adjusted p is max(p, 2*smallest), capped at 1.
        # A missing test keeps its family slot and receives no adjusted value.
        pairs = [s["paired"] for s in by_item.values()]
        floor = 2 * min((p["p_raw"] for p in pairs if p["p_raw"] is not None), default=1)
        for pair in pairs:
            p = pair["p_raw"]
            pair["p_holm"] = None if p is None else min(1, max(floor, p))
    return dict(overall=summary(data, variant, CHOICE, reps, False),
                per_item=by_item, blocks=blocks)


def passes(value, threshold):
    return value is not None and value >= threshold


def below(value, threshold):
    return value is not None and value < threshold


def compute(data, mode):
    result = panels(data, "original")
    result["reversed"] = panels(data, "reversed")
    tests = {}
    for item, detail in result["per_item"].items():
        for name, count in detail["arms"].items():
            tests[f"{item}_{name}_valid"] = count["valid"] >= 22
        for arm, metric, cutoff in (("O3", 3, .75), ("S3", 3, .75), ("O4", 4, .90)):
            tests[f"{item}_{arm}_m{metric}_rate"] = passes(detail["arms"][arm][f"rate{metric}"], cutoff)
        pair = detail["paired"]
        tests[item + "_delta"] = passes(pair["delta"], .2)
        tests[item + "_holm"] = below(pair["p_holm"], .01)
    for label, detail in result["blocks"].items():
        pair = detail["paired"]
        tests[f"block_{label}_delta"] = passes(pair["delta"], .15)
        tests[f"block_{label}_p"] = below(pair["p_raw"], .05)
    failures = [k for k, outcome in tests.items() if not outcome]
    result.update(mode=mode, gates=tests, all_gates=not failures, failed_gates=failures)
    return result


def verify(unpacked, mode):
    root = unpacked / ("messages" if "echo" in FIELDS else "confirm")
    folder = root / mode
    check(not root.is_symlink() and not folder.is_symlink(), "invalid directory")
    checksums = read(root / "CHECKSUMS")
    check(sha256(checksums).hexdigest() == MANIFEST, "manifest mismatch")
    for line in checksums.decode("ascii").splitlines():
        expected, name = line.split("  ")
        if "/" not in name:
            check(sha256(read(root / name)).hexdigest() == expected, "plan file mismatch")
    data = votes(folder)
    actual = compute(data, mode)
    recorded = json.loads(read(folder / "results.json"), object_pairs_hook=unique)
    check(raw(actual) == raw(recorded), "report mismatch")
    check(len(actual["gates"]) == 22, "wrong gate count")
    return dict(verified=True, mode=mode, records=len(data),
                original=sum(key[0] == "original" for key in data),
                reversed=sum(key[0] == "reversed" for key in data),
                checks=len(actual["gates"]), failed=len(actual["failed_gates"]),
                all_gates=actual["all_gates"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("mode", choices=["offline", "live"])
    parser.add_argument("--messages", action="store_true")
    options = parser.parse_args()
    if options.messages:
        MANIFEST = "1dbaa33eb3ee331a3e4238f2946a538d046743849d758045edb57f906abb4aca"
        FIELDS.add("echo")
    try:
        print(json.dumps(verify(options.directory, options.mode), sort_keys=True))
    except Failure as exc:
        sys.exit("FAIL: " + str(exc))
    except Exception:
        sys.exit("FAIL: malformed or unavailable input")
