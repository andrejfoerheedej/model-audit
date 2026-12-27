from pathlib import Path
import argparse
import json
from zipfile import ZipInfo,ZipFile,ZIP_DEFLATED
import sample as collect
from analysis import summarize


def score(mode):
    rows=sum((collect.validate(k,Path(mode)/(k+'.jsonl')) for k in ('O','S')),[])
    summary=summarize(rows)
    summary['mode']=mode
    return summary


def pack(mode):
    if score(mode)!=json.loads((Path(mode)/'results.json').read_bytes()):
        raise ValueError('different results')
    entries=['spelling/CHECKSUMS']+[line.split('  ',1)[1] for line in Path('CHECKSUMS').read_text().splitlines()]
    entries+=['spelling/'+mode+'/'+n for n in ('O.jsonl','S.jsonl','results.json')]
    with ZipFile('spelling-'+mode+'.zip','w') as z:
        for e in entries:
            if e.startswith('spelling/'):
                name=e;file=Path(e[len('spelling/'):])
            elif e.startswith(('../blind/','../confirm/')):
                name=e[3:];file=Path(e)
            else:
                name='spelling/'+e;file=Path(e)
            z.writestr(ZipInfo(name),file.read_bytes(),compress_type=ZIP_DEFLATED)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('mode',choices=['offline','live'])
    ap.add_argument('--pack',action='store_true')
    args=ap.parse_args()
    if args.pack:pack(args.mode)
    else:print(json.dumps(score(args.mode),sort_keys=True,indent=2,allow_nan=False))
