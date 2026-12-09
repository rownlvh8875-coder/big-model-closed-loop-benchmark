#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")" && pwd)
repo=$(git -C "$root" rev-parse --show-toplevel)
output=$(realpath -- "${1:?Provide a new output directory}")
baseline=5821708355f4abfd97004f0c08231ad36c366c52
python_bin=${PYTHON:-python3}
[[ -d "$output" && -z $(find "$output" -mindepth 1 -maxdepth 1 -print -quit) ]]
git -C "$repo" cat-file -e "$baseline^{commit}"
(cd "$root" && sha256sum --quiet -c SHA256SUMS)
work=$(mktemp -d "$output/.inputs.XXXXXX")
mkdir "$work/source"
git -C "$repo" archive "$baseline" bigbench \
    docs/evidence/sdk3-model-comparison-20261125/comparison.json \
    docs/evidence/sdk3-research-closeout-20261208/{cd210-run-index,condition-evidence,evaluations}.json \
    | tar -x -C "$work/source"

"$python_bin" -B "$root/tools/unpack_inputs.py" "$root/simulator-inputs.zip" "$work"
mkdir -p "$work/baseline/verification/recomputed"
ln -s "$work/source" "$work/baseline/published"
cp -- "$root/results/fixed55-trajectory-metrics.csv" "$work/baseline/verification/recomputed/"

PYTHONPATH="$work/source" "$python_bin" -B "$root/tools/audit_metrics.py" \
    "$work/source" "$work/baseline/trajectories" "$output" --run-json-only
PYTHONPATH="$work/source" "$python_bin" -B "$root/tools/direction_metrics.py" "$work/baseline" "$output"
"$python_bin" -B "$root/tools/ramp_photometry.py" "$work/ramp-previous" "$work/ramp-extension" "$output"

for path in "$root/results/"*; do
    cmp "$path" "$output/${path##*/}"
done
printf '%s\n' 'Verified all 10 result files.'
