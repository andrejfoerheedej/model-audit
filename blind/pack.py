"""Package only validated anonymous features, test sources and report."""
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from sys import argv
import json
from score import score

mode=argv[1]
if mode not in ('offline','live') or score(Path(mode))!=json.loads((Path(mode)/'results.json').read_bytes()):
    raise ValueError('mode or score mismatch')
names=['classifier.py','measure.py','score.py','pack.py','test_classifier.py','test_measure.py',
       'SOURCE.md','LICENSE-IFEval','LICENSE-MMLU','items.json','METHOD.md','PLAN']
with ZipFile('comparison-'+mode+'.zip','w') as z:
    for n in names+[mode+'/'+f for f in ('fit.jsonl','O.jsonl','S.jsonl','results.json')]:
        z.writestr(ZipInfo(n),Path(n).read_bytes(),compress_type=ZIP_DEFLATED)
