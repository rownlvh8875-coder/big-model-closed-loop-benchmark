#!/bin/bash
set -uC
umask 077
cd "$P1_ROOT"
echo "$$" > logs/s.pid
cat /proc/sys/kernel/random/boot_id > logs/s.boot-id
trap 'echo "$?" > logs/s.exit' EXIT
"$PY" -B -u tools/queue_s.py >logs/s.stdout.log 2>logs/s.stderr.log
