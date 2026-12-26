#!/bin/bash
set -euC
umask 077
cd "$(dirname "$0")"
echo "$$" > logs/publication.pid
trap 'echo "$?" >logs/publication.exit' EXIT
sha256sum --quiet --strict -c publication-inputs.SHA256SUMS
nice -n 15 "$PY" -B -u stream.py
