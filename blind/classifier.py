"""Fixed two-class cosine classifier. Pure standard library, no I/O."""
from fractions import Fraction
from itertools import combinations, product
from math import comb, sqrt


ARMS = ("O3", "O4", "S3", "S4")
TRAIN = 5
KEEP = 8
BLOCKS = {"1": range(1, 7), "2": range(7, 13)}


def _vector(row):
    v = row["features"]
    if v is None:
        return None
    if (not isinstance(v, (list, tuple)) or not 1 <= len(v) <= 256 or
            any(type(x) is not int or x < 0 for x in v)):
        raise ValueError("expected 1..256 nonnegative integer counts")
    squared = sum(x * x for x in v)
    return (tuple(v), squared) if squared else None


def _index(rows, training):
    index = {}
    sizes = {}
    for row in rows:
        arm = row["arm"]
        if arm not in ARMS:
            raise ValueError("unknown arm")
        if training and arm not in ("O3", "O4"):
            continue
        q, rep = row["item"], row["rep"]
        if not isinstance(q, str) or not q or type(rep) is not int or not 1 <= rep <= (TRAIN if training else 12):
            raise ValueError("invalid item or repetition")
        key = (q, arm, rep)
        if key in index:
            raise ValueError("duplicate item, arm and repetition")
        v = _vector(row)
        if v and sizes.setdefault(q, len(v[0])) != len(v[0]):
            raise ValueError("inconsistent feature dimensions for one item")
        index[key] = v
    return index


def _training(rows):
    index = _index(rows, training=True)
    models = {}
    for q in sorted({k[0] for k in index}):
        groups = tuple(tuple(index.get((q, a, r)) for r in range(1, TRAIN + 1))
                       for a in ("O3", "O4"))
        if all(all(group) for group in groups):
            models[q] = groups
    return models


def _cos(x, y):
    if len(x[0]) != len(y[0]):
        raise ValueError("validation dimension differs from calibration")
    dot = sum(i * j for i, j in zip(x[0], y[0]))
    # Sum the calculated cosines exactly, avoiding order-dependent rounding
    # and spurious ties broken by unequal leave-one-out denominators.
    return Fraction(dot / sqrt(x[1] * y[1]))


def _vote(groups, v):
    if v is None:
        return 0
    a, b = (sum(_cos(v, x) for x in group) / len(group) for group in groups)
    return 3 if a > b else 4 if b > a else 0


def _rank(groups):
    correct_twice = 0
    for i, group in enumerate(groups):
        for j, v in enumerate(group):
            # Remove this observation only. Equal feature vectors remain.
            rest = list(groups)
            rest[i] = group[:j] + group[j + 1:]
            vote = _vote(rest, v)
            correct_twice += 1 if not vote else 2 * (vote == 3 + i)
    # Each class contributes five observations so the pooled mean is balanced.
    accuracy = Fraction(correct_twice, 4 * TRAIN)
    within = sum(_cos(x, y) for group in groups for x, y in combinations(group, 2))
    cross = sum(_cos(x, y) for x, y in product(*groups))
    mmd2 = 2 * within / (TRAIN * (TRAIN - 1)) - 2 * cross / (TRAIN * TRAIN)
    return accuracy, mmd2


def _select(models):
    if len(models) < KEEP:
        raise ValueError("fewer than eight complete calibration items")
    ranking = []
    for q, groups in models.items():
        accuracy, mmd2 = _rank(groups)
        ranking.append((-accuracy, -mmd2, q))
    return [q for _, _, q in sorted(ranking)[:KEEP]]


def select(rows):
    """Pick eight items using only complete O3/O4 calibration observations."""
    return _select(_training(rows))


def classify(calibration, row):
    """Return 3 or 4, or 0 for a tie or an unusable observation."""
    q = row["item"]
    model = _training(r for r in calibration if r["item"] == q).get(q)
    if model is None:
        raise ValueError("incomplete calibration for requested item")
    return _vote(model, _vector(row))


def _tail(positive, negative):
    n = positive + negative
    return sum(comb(n, i) for i in range(positive, n + 1)) / (1 << n)


def _rate(count, n):
    return count / n if n else None


def _segment(votes, items, reps):
    arms = {}
    for a in ARMS:
        keys = [(q, a, r) for q in items for r in reps]
        values = [votes[k] for k in keys if k in votes]
        valid = len(values) - values.count(None)
        n3, n4 = values.count(3), values.count(4)
        arms[a] = dict(expected=len(keys), observed=len(values), valid=valid,
                       invalid=len(values) - valid, missing=len(keys) - len(values),
                       vote3=n3, vote4=n4, tie=values.count(0),
                       rate3=_rate(n3, valid), rate4=_rate(n4, valid))

    # Paired binary endpoint: a 3 vote vs any other valid vote (including ties).
    paired = positive = negative = both3 = 0
    up = down = equal = 0
    for q in items:
        diffs = []
        for r in reps:
            s = votes.get((q, "S4", r))
            o = votes.get((q, "O4", r))
            if s is None or o is None:
                continue
            diffs.append((s == 3) - (o == 3))
            both3 += s == o == 3
        if not diffs:
            continue
        paired += len(diffs)
        positive += diffs.count(1)
        negative += diffs.count(-1)
        delta = sum(diffs)
        up += delta > 0
        down += delta < 0
        equal += delta == 0

    mcnemar = dict(paired=paired, excluded=len(items) * len(reps) - paired,
                   s4_only3=positive, o4_only3=negative, both3=both3,
                   neither3=paired - both3 - positive - negative,
                   paired_delta=_rate(positive - negative, paired),
                   p_one_sided=_tail(positive, negative) if paired else None)
    sign = dict(increase=up, decrease=down, unchanged=equal,
                missing=len(items) - up - down - equal,
                p_one_sided=_tail(up, down) if paired else None)
    o4 = arms["O4"]
    return dict(arms=arms, sensitivity_O3=arms["O3"]["rate3"],
                specificity_O4=o4["rate4"],
                non3_rate_O4=_rate(o4["valid"] - o4["vote3"], o4["valid"]),
                positive_control_S3=arms["S3"]["rate3"], mcnemar=mcnemar, sign=sign)


def summary(calibration, validation):
    """Score held-out observations without using them to choose or fit items."""
    models = _training(calibration)
    selected = _select(models)
    votes = {}
    for key, v in _index(validation, training=False).items():
        q, _, _ = key
        if q not in selected:
            raise ValueError("validation item outside the selected eight")
        votes[key] = _vote(models[q], v) if v is not None else None

    def blocks(items):
        return {name: _segment(votes, items, reps) for name, reps in BLOCKS.items()}

    return dict(selected=selected, overall=_segment(votes, selected, range(1, 13)),
                blocks=blocks(selected),
                per_item={q: _segment(votes, [q], range(1, 13)) for q in selected},
                per_item_blocks={q: blocks([q]) for q in selected})
