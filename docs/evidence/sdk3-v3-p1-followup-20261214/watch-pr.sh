#!/bin/bash
set -euC
umask 077
cd "$P1_ROOT"
echo "$$" > logs/publication.pid
trap 'echo "$?" > logs/publication.exit' EXIT
sha256sum --quiet --strict -c publication-inputs.SHA256SUMS
nice -n 15 "$PY" -B -u reporting/watch.py >logs/publication.stdout.log 2>logs/publication.stderr.log
