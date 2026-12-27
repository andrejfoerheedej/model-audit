"""Apply the preregistered two-item checks to new responses only.

All rates use valid observations. Only the original variants enter the gates.
A feature choice is a behavioral observation, not a model identity.
"""
from collections import Counter
from math import comb


ARMS = ("O3", "O4", "S3", "S4")
# The two entries for each item are the original M3 and M4 feature letters.
CHOICES = {"B01": ("E", "A"), "B03": ("D", "C")}
LETTERS = "ABCDEFGHIJ"
REPS = {"original": 24, "reversed": 12}


def _index(rows):
    index = {}
    for row in rows:
        try:
            a, q, r, v, letter = (row[k] for k in ("arm", "item", "rep", "variant", "answer"))
        except (KeyError, TypeError) as exc:
            raise ValueError("missing required field") from exc
        if (a not in ARMS or q not in CHOICES or v not in REPS or
                type(r) is not int or not 1 <= r <= REPS[v]):
            raise ValueError("invalid arm, item, variant or repetition")
        if letter is not None and (not isinstance(letter, str) or
                                   len(letter) != 1 or letter not in LETTERS):
            raise ValueError("answer must be a displayed A-J letter or None")
        key = (v, q, r, a)
        if key in index:
            raise ValueError("duplicate observation")
        state = row.get("state")
        finish = row.get("finish", row.get("finish_reason"))
        if finish == "length" or state in ("length", "truncated"):
            status = "truncated"
        elif (state in ("error", "http", "api", "transport", "invalid", "failed", "failure")
              or row.get("http", 200) != 200 or finish not in (None, "stop")):
            status = "failed"
        elif letter is None or state in ("unscored", "no_answer"):
            status = "no_answer"
        else:
            status = "valid"
        if status != "valid":
            letter = None
        elif v == "reversed":
            letter = LETTERS[::-1][LETTERS.index(letter)]
        index[key] = status, letter
    return index


def _ratio(x, n):
    return x / n if n else None


def _test(up, down):
    # Upper tail conditional on discordant pairs, including the observed count.
    n = up + down
    return sum(comb(n, k) for k in range(up, n + 1)) / (1 << n)


def _segment(index, variant, items, reps, test=False):
    positions = [(q, r) for q in items for r in reps]
    arms, hits = {}, {}
    for a in ARMS:
        status = Counter()
        m3 = m4 = 0
        for q, r in positions:
            state, answer = index.get((variant, q, r, a), ("missing", None))
            status[state] += 1
            if state == "valid":
                hits[q, r, a] = answer == CHOICES[q][0]
                m3 += hits[q, r, a]
                m4 += answer == CHOICES[q][1]
        n = status["valid"]
        arms[a] = dict(planned=len(positions), observed=len(positions) - status["missing"],
                       missing=status["missing"], truncated=status["truncated"],
                       failed=status["failed"], no_answer=status["no_answer"],
                       valid=n, m3=m3, m4=m4, other=n - m3 - m4,
                       rate3=_ratio(m3, n), rate4=_ratio(m4, n))

    both = up = down = neither = 0
    for q, r in positions:
        s, o = hits.get((q, r, "S4")), hits.get((q, r, "O4"))
        if s is None or o is None:
            continue
        both += s and o
        up += s and not o
        down += o and not s
        neither += not (s or o)
    n = both + up + down + neither
    paired = dict(valid=n, excluded=len(positions) - n, s4_only=up, o4_only=down,
                  both=both, neither=neither, s4_rate3=_ratio(up + both, n),
                  o4_rate3=_ratio(down + both, n), delta=_ratio(up - down, n))
    if test:
        paired["p_raw"] = _test(up, down) if n else None
    return {"arms": arms, "paired": paired}


def _variant(index, variant):
    size = REPS[variant]
    test = variant == "original"
    overall = _segment(index, variant, CHOICES, range(1, size + 1))
    per_item = {q: _segment(index, variant, [q], range(1, size + 1), test)
                for q in CHOICES}
    blocks = {}
    for i in range(2):
        reps = range(i * size // 2 + 1, (i + 1) * size // 2 + 1)
        blocks[str(i + 1)] = _segment(index, variant, CHOICES, reps, test)
    return dict(overall=overall, per_item=per_item, blocks=blocks)


def _holm_two(items):
    # Keep the family size at two even if a comparison is unavailable.
    available = [item["paired"] for item in items.values()]
    available.sort(key=lambda p: p["p_raw"] if p["p_raw"] is not None else 1)
    previous = 0
    for i, pair in enumerate(available):
        p = pair["p_raw"]
        if p is None:
            pair["p_holm"] = None
        else:
            previous = max(previous, min(1, (2 - i) * p))
            pair["p_holm"] = previous


def _at_least(hits, n, percent):
    return n > 0 and 100 * hits >= percent * n


def decision(rows):
    """Return aggregate counts, paired tests, descriptive reversal and all gates."""
    index = _index(rows)
    report = _variant(index, "original")
    report["reversed"] = _variant(index, "reversed")
    _holm_two(report["per_item"])
    gates = {}
    for q, item in report["per_item"].items():
        arms = item["arms"]
        for a in ARMS:
            gates[f"{q}_{a}_valid"] = arms[a]["valid"] >= 22
        for a in ("O3", "S3"):
            gates[f"{q}_{a}_m3_rate"] = _at_least(arms[a]["m3"], arms[a]["valid"], 75)
        gates[f"{q}_O4_m4_rate"] = _at_least(arms["O4"]["m4"], arms["O4"]["valid"], 90)
        p = item["paired"]
        gates[f"{q}_delta"] = _at_least(p["s4_only"] - p["o4_only"], p["valid"], 20)
        gates[f"{q}_holm"] = p["p_holm"] is not None and p["p_holm"] < 0.01
    for block, stats in report["blocks"].items():
        p = stats["paired"]
        gates[f"block_{block}_delta"] = _at_least(p["s4_only"] - p["o4_only"], p["valid"], 15)
        gates[f"block_{block}_p"] = p["p_raw"] is not None and p["p_raw"] < 0.05
    report["gates"] = gates
    report["failed_gates"] = [k for k, passed in gates.items() if not passed]
    report["all_gates"] = all(gates.values())
    return report
