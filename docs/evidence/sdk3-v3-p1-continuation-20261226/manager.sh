#!/bin/bash
set -euC
umask 077
cd "$(dirname "$0")"
exec 9>>"$P1_RECOVERY/sdk3-benchmark.lock"
flock -n 9
exec 8>>"$Z/queue.lock"
flock -n 8
echo "$$" >logs/manager.pid
cat /proc/sys/kernel/random/boot_id >logs/manager.boot-id
trap 'echo "$?" >logs/manager.exit' EXIT
for phase in replace aux; do
    sha256sum --strict --quiet -c inputs.SHA256SUMS
    date -u --iso-8601=seconds >"logs/$phase.started"
    rc=0
    "$PY" -B -u continue_p1.py "$phase" run >"logs/$phase.stdout.log" 2>"logs/$phase.stderr.log" || rc=$?
    echo "$rc" >"logs/$phase.exit"
    if [ "$rc" != 0 ]; then exit "$rc"; fi
done
