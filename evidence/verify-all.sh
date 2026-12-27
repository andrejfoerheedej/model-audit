#!/usr/bin/env bash
# Verify signatures first. Execute only reviewed repository code, never downloaded code.
set -euo pipefail
cd "$(dirname "$0")/.."
repo=andrejfoerheedej/model-audit
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
provided=${1:-}
verify_bundle() {
  local label=$1 base=$2 workflow=$3 commit=$4 run=$5
  local dest="$tmp/$label"
  mkdir "$dest"
  for f in "$base.zip" "$base.sigstore.json"; do
    if [[ -n "$provided" ]]; then
      cp -- "$provided/$f" "$dest/$f"
    else
      curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 80 \
          "https://github.com/$repo/releases/download/$label/$f" -o "$dest/$f"
    fi
  done
  gh attestation verify "$dest/$base.zip" --repo "$repo" --deny-self-hosted-runners \
    --source-digest "$commit" --source-ref refs/heads/main \
    --cert-identity "https://github.com/$repo/.github/workflows/$workflow.yml@refs/heads/main" \
    --bundle "$dest/$base.sigstore.json"
  python3 -B - "$dest" "$base" "$repo" "$run" <<'PY'
import sys, json, base64, hashlib, zipfile
from pathlib import Path
target,base,repo,run=sys.argv[1:]
root=Path(target)
f=root/(base+'.zip')
b=json.loads((root/(base+'.sigstore.json')).read_bytes())
s=json.loads(base64.b64decode(b['dsseEnvelope']['payload'],validate=True))
inv=s['predicate']['runDetails']['metadata']['invocationId']
if inv!='https://github.com/'+repo+'/actions/runs/'+run+'/attempts/1':raise ValueError('run')
sub,=s['subject']
if sub['digest']['sha256']!=hashlib.sha256(f.read_bytes()).hexdigest():raise ValueError('digest')
with zipfile.ZipFile(f) as z:
    if len(z.namelist())!=len(set(z.namelist())) or sum(x.file_size for x in z.infolist())>5000000:
        raise ValueError('unexpected archive size or duplicate files')
    for n in z.namelist():
        if n.startswith('/') or '..' in n or '\\' in n:raise ValueError('path')
    z.extractall(root)
print('Verified',base,'run',run)
PY
}
verify_bundle aggregate-v1 aggregate-review recompute af57cde11338b5b950fdeff119477b47af944135 52129525705
for f in aggregate.json input-counts.csv;do cmp "audit/$f" "$tmp/aggregate-v1/$f";done
python3 -B audit/recompute.py |cmp - "$tmp/aggregate-v1/results.json"
verify_bundle holdout-v1 comparison-live blind 607711bf84a2e6caa570fe99bea821835873e31e 52130419823
python3 -B evidence/verify_blind.py "$tmp/holdout-v1" live
python3 -B evidence/input_review.py "$tmp/holdout-v1" |cmp - evidence/inputs.md
verify_bundle confirm-v1 confirmation-live confirm 3ee4ae3e2a8c7494db5ad977dc3dea0c1a4c5f82 52133063384
python3 -B evidence/verify_confirm.py "$tmp/confirm-v1" live
python3 -B evidence/strata.py "$tmp/confirm-v1" |cmp - evidence/strata.md
verify_bundle messages-v1 messages-live messages 13cc57549873e25b70abe9e4fbddc9528aebb97e 52134674753
python3 -B evidence/verify_confirm.py "$tmp/messages-v1" live --messages
python3 -B evidence/messages_review.py "$tmp/messages-v1" |cmp - evidence/messages.md
verify_bundle spelling-v1 spelling-live spelling a4610763184fa8249c8c7deb75d16d58529e7426 52135896348
python3 -B evidence/verify_spelling.py "$tmp/spelling-v1" live
python3 -B evidence/spelling_review.py "$tmp/spelling-v1" |cmp - evidence/spelling.md
echo "All source, run, signature, and recomputation checks passed."
