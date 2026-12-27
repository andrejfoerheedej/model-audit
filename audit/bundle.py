"""Build a byte-for-byte reproducible aggregate-only archive without host metadata."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo
from hashlib import sha256

names = ['METHOD.md','recompute.py','test_recompute.py','bundle.py',
         'input-counts.csv','aggregate.json','results.json']
with ZipFile('aggregate-review.zip','w') as z:
    for name in names:
        z.writestr(ZipInfo(name),Path(name).read_bytes())
print(sha256(Path('aggregate-review.zip').read_bytes()).hexdigest(), 'aggregate-review.zip')
