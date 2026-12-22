#!/bin/bash
set -euC
umask 077
cd "$P1_ROOT"
echo "$$" > logs/finalize.pid
trap 'echo "$?" >logs/finalize.exit' EXIT
while ! test -s logs/manager.exit; do
    kill -0 "$(cat logs/manager.pid)"
    sleep 60
done
while ! test -s "$N/logs/publication.exit"; do
    kill -0 "$(cat "$N/logs/publication.pid")"
    sleep 60
done
sha256sum --quiet --strict -c finalize-inputs.SHA256SUMS
nice -n 15 "$PY" -B -u "$PUB/publish.py"
