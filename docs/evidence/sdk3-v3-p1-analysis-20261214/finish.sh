#!/bin/bash
# One-time offline closeout for the sealed P1 queue. No inference or camera execution.
set -euC
umask 077
cd "$P1_ROOT"
echo "$$" > logs/analysis.pid
trap 'echo "$?" > logs/analysis.exit' EXIT
while ! test -s logs/publication.exit; do
    kill -0 "$(cat logs/publication.pid)"
    sleep 120
done
test "$(cat logs/publication.exit)" = 0
test "$(cat logs/s.exit)" = 0
test "$(cat logs/aux.exit)" = 0
cd "$P1_REPO"
base=docs/evidence/sdk3-v3-p1-analysis-20261214
src=docs/evidence/sdk3-v3-p1-runs-20261214
target=docs/evidence/sdk3-v3-p1-comparison-20261214
branch=evidence/sdk3-v3-p0-20261210
test "$(git branch --show-current)" = "$branch"
test -z "$(git status --porcelain)"
test "$(git rev-parse HEAD)" = "$(git ls-remote origin "refs/heads/$branch" | cut -f1)"
(cd "$base" && sha256sum --strict --quiet -c SHA256SUMS)
(cd "$src" && sha256sum --strict --quiet -c SHA256SUMS)
test ! -e "$target"
"$PY" -B "$base/compare.py" > "$P1_ROOT/logs/analysis.json"
mkdir "$target"
cp "$P1_ROOT/logs/analysis.json" "$target/comparison.json"
git rev-parse HEAD > "$target/evidence-commit.txt"
"$PY" -B "$base/summary.py" "$target" "$src"
(cd "$target" && sha256sum README.md comparison.json evidence-commit.txt >SHA256SUMS && sha256sum --strict --quiet -c SHA256SUMS)
test -z "$(git diff --cached --name-only)"
git add -- "$target"
git diff --cached --check -- "$target"
git commit --only -m 'Compare verified P1 measurements under frozen v3 draft' -- "$target"
git push origin "HEAD:refs/heads/$branch" >/dev/null 2>&1
test "$(git rev-parse HEAD)" = "$(git ls-remote origin "refs/heads/$branch" | cut -f1)"
git rev-parse HEAD
