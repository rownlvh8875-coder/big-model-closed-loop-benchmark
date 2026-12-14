#!/bin/bash
set -euC
umask 077
cd "$(dirname "$0")"
exec 9>>"$P1_RECOVERY/sdk3-benchmark.lock"
flock -n 9
echo "$$" >logs/manager.pid
cat /proc/sys/kernel/random/boot_id >logs/manager.boot-id
trap 'echo "$?" >logs/manager.exit' EXIT
export SDK3_HELD_LOCK=owner
for group in s aux; do
  sha256sum --quiet --strict -c continuation-inputs.SHA256SUMS
  date -u --iso-8601=seconds >"logs/$group.started"
  rc=0
  "$PY" -B -u resume.py "$group" run >"logs/$group.stdout.log" 2>"logs/$group.stderr.log" || rc=$?
  echo "$rc" >"logs/$group.exit"
  if [ "$rc" != 0 ]; then exit "$rc"; fi
done
