from pathlib import Path
import argparse
import json
from zipfile import ZipInfo,ZipFile,ZIP_DEFLATED
import messages as collect
from decision import decision


def score(mode):
    rows=sum((collect.check(Path(mode)/(k+'.jsonl'),k) for k in ('O','S')),[])
    summary=decision(rows)
    summary['mode']=mode
    return summary


def pack(mode):
    if score(mode)!=json.loads((Path(mode)/'results.json').read_bytes()):
        raise ValueError('different results')
    entries=['messages/CHECKSUMS']+[line.split('  ',1)[1] for line in Path('CHECKSUMS').read_text().splitlines()]
    entries+=['messages/'+mode+'/'+n for n in ('O.jsonl','S.jsonl','results.json')]
    with ZipFile('messages-'+mode+'.zip','w') as z:
        for e in entries:
            if e.startswith('messages/'):
                name=e;file=Path(e[len('messages/'):])
            elif e.startswith(('../blind/','../confirm/')):
                name=e[3:];file=Path(e)
            else:
                name='messages/'+e;file=Path(e)
            z.writestr(ZipInfo(name),file.read_bytes(),compress_type=ZIP_DEFLATED)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('mode',choices=['offline','live'])
    ap.add_argument('--pack',action='store_true')
    args=ap.parse_args()
    if args.pack:pack(args.mode)
    else:print(json.dumps(score(args.mode),sort_keys=True,indent=2,allow_nan=False))
