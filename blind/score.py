"""Recompute the fixed held-out decision and descriptive statistics."""
from pathlib import Path
import argparse
import json
from measure import validate
from classifier import summary


def gates(result):
    o=result['overall']
    parts=list(result['blocks'].values())
    return {
        'coverage':all(r['valid']>=90 for r in o['arms'].values()) and o['mcnemar']['paired']>=90,
        'reference':(o['sensitivity_O3'] or 0)>=.8 and (o['specificity_O4'] or 0)>=.9,
        'control':(o['positive_control_S3'] or 0)>=.8,
        'effect':(o['mcnemar']['paired_delta'] or 0)>=.2,
        'pooled':o['mcnemar']['p_one_sided'] is not None and o['mcnemar']['p_one_sided']<.01,
        'questions':o['sign']['p_one_sided'] is not None and o['sign']['p_one_sided']<.05,
        'replication':all((b['mcnemar']['paired_delta'] or 0)>=.1 and b['mcnemar']['p_one_sided']<.05 for b in parts)
    }


def score(folder):
    fit=validate(folder/'fit.jsonl','O')
    rows=validate(folder/'O.jsonl','O',fit)+validate(folder/'S.jsonl','S',fit)
    r=summary(fit,rows)
    r['gates']=gates(r)
    r['all_gates']=all(r['gates'].values())
    r['mode']=folder.name
    return r


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['offline','live'])
    a=p.parse_args()
    r=score(Path(a.mode))
    print(json.dumps(r,sort_keys=True,indent=2,allow_nan=False))
