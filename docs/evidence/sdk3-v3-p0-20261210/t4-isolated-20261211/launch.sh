#!/usr/bin/env bash
set -euo pipefail
set -C
umask 077
root=$(cd -- "$(dirname -- "$0")" && pwd)
cd "$root"
base=/workspace/sdk3-resume-recovery-20261203.aCVTLm
src="$base/source-491a00d"
sdk="$base/runtime/libpandagl.so"
image=sha256:b9d673de93f1857e4dfa5ed6a48330d568ef96fce7f3cc975f0c688877e6e26e
dkr(){ docker --host=unix:///var/run/docker.sock "$@"; }
[[ $(git -C "$src" rev-parse HEAD) == 491a00ddf66f28ebc01cbfc6f8a625bf51465f4a ]]
[[ -z $(git -C "$src" status --porcelain) ]]
[[ $(sha256sum "$sdk" | cut -d' ' -f1) == 27cd80fb1c06feaa7da8b5658cce918d1e3ab71c304a0c0ce42e30688ac008f3 ]]
[[ $(dkr image inspect "$image" --format '{{.Id}}') == "$image" ]]
exec 8>>"$base/sdk3-benchmark.lock"
flock 8
[[ -z $(dkr ps -q --filter name=sdk3-) ]]
cat /proc/sys/kernel/random/boot_id > logs/owner.boot-id
printf '%s\n' "$$" > logs/owner.pid
while IFS= read -r case_id; do
    out="$root/native/$case_id"
    mkdir "$out"
    name="sdk3-v3-p0-$case_id-$(stat -c %i "$out")"
    rc=0
    timeout --kill-after=15s 1745s docker --host=unix:///var/run/docker.sock run --read-only --network none \
        --user "$(id -u):$(id -g)" --cpus 4 --pids-limit 150 --cap-drop ALL \
        --security-opt no-new-privileges --ipc private --tmpfs /tmp:rw,nosuid,nodev,size=512m \
        --cidfile "$out/container-id.txt" --name "$name" \
        --mount "type=bind,src=$src,dst=/workspace-repo,readonly" \
        --mount "type=bind,src=$sdk,dst=/opt/venv/lib/python3.11/site-packages/panda3d/libpandagl.so,readonly" \
        --mount "type=bind,src=$root/tools,dst=/p0-tools,readonly" \
        --mount "type=bind,src=$out,dst=/out" \
        --env HOME=/tmp --env XDG_CACHE_HOME=/tmp/cache --env DISPLAY=:99 --env LIBGL_ALWAYS_SOFTWARE=1 \
        --env GALLIUM_DRIVER=llvmpipe --env LP_NUM_THREADS=2 --env MESA_SHADER_CACHE_DISABLE=true \
        --env PYOPENGL_PLATFORM=glx --env OMP_NUM_THREADS=2 --env OPENBLAS_NUM_THREADS=1 \
        --entrypoint /opt/venv/bin/python "$image" -I -S -B /p0-tools/native_preflight.py T4 --case "$case_id" \
        >"$out/stdout.log" 2>"$out/stderr.log" || rc=$?
    printf '%s\n' "$rc" > "$out/launcher.exit"
    if [[ -s "$out/container-id.txt" ]]; then
        cid=$(cat "$out/container-id.txt")
        [[ $(dkr inspect --format '{{.Name}} {{.Image}}' "$cid") == "/$name $image" ]]
        if [[ $(dkr inspect --format '{{.State.Running}}' "$cid") == true ]]; then
            dkr stop --time 5 "$cid" > "$out/stop.log" 2>&1
        fi
        dkr inspect --format '{{json .State}}' "$cid" > "$out/docker-state.json"
        dkr rm "$cid" > "$out/remove.log"
    fi
    (cd "$out" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
    printf '%s %s\n' "$case_id" "$rc"
done < cases.txt
