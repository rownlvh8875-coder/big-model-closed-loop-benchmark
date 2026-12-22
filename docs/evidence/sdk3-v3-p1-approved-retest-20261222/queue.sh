#!/bin/bash
set -euC
umask 077
cd "$P1_ROOT"
echo "$$" >logs/manager.pid
trap 'echo "$?" >logs/manager.exit' EXIT
sha256sum --strict --quiet -c inputs.SHA256SUMS
exec 8<queue.sh
"$PY" -B -u retest.py queue
