#!/bin/bash
set -euC
umask 077
cd "$P1_ROOT"
echo "$$" > logs/aux.pid
trap 'echo "$?" > logs/aux.exit' EXIT
sha256sum --quiet --strict -c aux-inputs.SHA256SUMS
"$PY" -B -u extra/follow.py >logs/aux.stdout.log 2>logs/aux.stderr.log
