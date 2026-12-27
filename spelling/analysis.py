"""Paired spelling experiment. Output choices are behavioral observations."""
from collections import Counter
from math import comb


ARMS = ("O3", "O4", "S3", "S4")
SPELLINGS = ("canonical", "lower")
FEATURES = {"B01": ("E", "A"), "B03": ("D", "C")}
LETTERS = "ABCDEFGHIJ"
REPS = range(1, 25)
BLOCKS = {"1": range(1, 13), "2": range(13, 25)}
VARIANTS = {"original": range(1, 25, 2), "reversed": range(2, 25, 2)}
REJECTIONS = ("rejected", "reject", "refusal", "refused", "blocked", "denied")


def _observation(row, arm, variant):
    """Ignore every letter attached to an unsuccessful observation."""
    state = row.get("state")
    if state == "skipped":
        return "missing", None
    if state == "mismatch":
        return "echo_mismatch", None
    if state in REJECTIONS:
        return "rejected", None
    if state != "ok":
        # Do not expose arbitrary server messages in the public summary.
        known = ("echo", "echo_mismatch", "model_mismatch", "transport", "length",
                 "invalid", "http", "api", "truncated", "unscored", "failed")
        return (state if state in known else "invalid"), None
    if row.get("http", 200) != 200:
        return "http", None
    if row.get("finish", row.get("finish_reason", "stop")) != "stop":
        return "invalid", None
    if "echo" in row:
        echo = row["echo"]
        if not isinstance(echo, str) or echo.lower() != "minimax-m" + arm[-1]:
            return "echo_mismatch", None
    answer = row.get("answer")
    if not isinstance(answer, str) or len(answer) != 1 or answer not in LETTERS:
        return "no_answer", None
    if variant == "reversed":
        answer = LETTERS[::-1][LETTERS.index(answer)]
    return "ok", answer


def _index(rows):
    index = {s: {} for s in SPELLINGS}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("expected a row dictionary")
        q, a, s, r, v = (row.get(k) for k in ("item", "arm", "spelling", "rep", "variant"))
        if (not isinstance(q, str) or q not in FEATURES or a not in ARMS or
                s not in SPELLINGS or type(r) is not int or r not in REPS or
                v != ("original" if r % 2 else "reversed")):
            raise ValueError("invalid item, arm, spelling, repetition or variant")
        key = q, r, a
        if key in index[s]:
            raise ValueError("duplicate observation")
        index[s][key] = _observation(row, a, v)
    return index


def _rate(numerator, n):
    return numerator / n if n else None


def _upper(up, down):
    n = up + down
    return sum(comb(n, i) for i in range(up, n + 1)) / (1 << n)


def _segment(index, items, reps, test=False):
    positions = [(q, r) for q in items for r in reps]
    arms, hits = {}, {}
    for a in ARMS:
        states = Counter()
        m3 = m4 = 0
        for q, r in positions:
            state, letter = index.get((q, r, a), ("missing", None))
            states[state] += 1
            if state == "ok":
                hits[q, r, a] = letter == FEATURES[q][0]
                m3 += hits[q, r, a]
                m4 += letter == FEATURES[q][1]
        valid = states["ok"]
        observed = len(positions) - states["missing"]
        arms[a] = dict(planned=len(positions), observed=observed, missing=states["missing"],
                       valid=valid, rejected=states["rejected"],
                       invalid=observed - valid - states["rejected"], states=dict(states),
                       m3=m3, m4=m4, other=valid - m3 - m4,
                       rate3=_rate(m3, valid), rate4=_rate(m4, valid))

    up = down = both = neither = 0
    for q, r in positions:
        s, o = hits.get((q, r, "S4")), hits.get((q, r, "O4"))
        if s is None or o is None:
            continue
        up += s and not o
        down += o and not s
        both += s and o
        neither += not (s or o)
    n = up + down + both + neither
    paired = dict(valid=n, excluded=len(positions) - n, s4_only=up, o4_only=down,
                  both=both, neither=neither, s4_rate3=_rate(up + both, n),
                  o4_rate3=_rate(down + both, n), delta=_rate(up - down, n))
    if test:
        paired["p_raw"] = _upper(up, down) if n else None
    return {"arms": arms, "paired": paired}


def _report(index):
    def variants(items):
        return {v: _segment(index, items, reps) for v, reps in VARIANTS.items()}

    per_item = {}
    for q in FEATURES:
        per_item[q] = _segment(index, [q], REPS, test=True)
        per_item[q]["variants"] = variants([q])
    return dict(overall=_segment(index, FEATURES, REPS), per_item=per_item,
                blocks={b: _segment(index, FEATURES, reps, test=True)
                        for b, reps in BLOCKS.items()},
                variants=variants(FEATURES))


def _holm(reports):
    # One fixed family of four tests. A missing comparison retains its slot.
    pairs = [item["paired"] for report in reports.values()
             for item in report["per_item"].values()]
    pairs.sort(key=lambda p: p["p_raw"] if p["p_raw"] is not None else 1)
    previous = 0.0
    for i, p in enumerate(pairs):
        if p["p_raw"] is None:
            p["p_holm"] = None
        else:
            previous = min(1.0, max(previous, p["p_raw"] * (len(pairs) - i)))
            p["p_holm"] = previous


def _at_least(count, n, percent):
    return n > 0 and count * 100 >= n * percent


def _gates(report):
    gates = {}
    for q, item in report["per_item"].items():
        arms, pair = item["arms"], item["paired"]
        for a in ARMS:
            gates[f"{q}_{a}_valid"] = arms[a]["valid"] >= 22
        gates[f"{q}_paired_valid"] = pair["valid"] >= 22
        for a in ("O3", "S3"):
            gates[f"{q}_{a}_m3_rate"] = _at_least(arms[a]["m3"], arms[a]["valid"], 75)
        gates[f"{q}_O4_m4_rate"] = _at_least(arms["O4"]["m4"], arms["O4"]["valid"], 90)
        gates[f"{q}_delta"] = _at_least(pair["s4_only"] - pair["o4_only"], pair["valid"], 20)
        gates[f"{q}_holm"] = pair["p_holm"] is not None and pair["p_holm"] < 0.01
    for b, block in report["blocks"].items():
        pair = block["paired"]
        gates[f"block_{b}_delta"] = _at_least(pair["s4_only"] - pair["o4_only"], pair["valid"], 15)
        gates[f"block_{b}_p"] = pair["p_raw"] is not None and pair["p_raw"] < 0.05
    for variant, segment in report["variants"].items():
        pair = segment["paired"]
        gates[f"{variant}_positive"] = pair["s4_only"] > pair["o4_only"]
    return gates


def summarize(rows):
    """Return spelling-specific reports after adjusting all four primary tests."""
    reports = {s: _report(index) for s, index in _index(rows).items()}
    _holm(reports)
    for report in reports.values():
        gates = _gates(report)
        report["gates"] = gates
        report["failed_gates"] = [k for k, passed in gates.items() if not passed]
        report["all_gates"] = all(gates.values())
    return reports
