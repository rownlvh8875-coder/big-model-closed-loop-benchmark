"""Run the approved P1 pilot once on the frozen SDK3 host, retaining each attempt."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import file_digest
from pathlib import Path
import fcntl
import json
import os
import subprocess
import sys

ROOT = Path(os.environ['P1_ROOT'])
LOGS = ROOT / 'logs'
BASE = Path(os.environ['P1_RECOVERY'])
SOURCE = Path(os.environ['P1_SOURCE']).resolve()
DOCKER = ('docker', '--host=unix:///var/run/docker.sock')
GIB = 1024 ** 3


def read(path):
    return json.loads(path.read_bytes())


def record(path, value):
    with path.open('x') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write('\n')


def sha(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def check(value, message):
    if not value:
        raise ValueError(message)


def cmd(*args):
    return subprocess.check_output(args, text=True).strip()


def seal(output):
    with (output / 'SHA256SUMS').open('x') as manifest:
        for path in sorted(output.rglob('*')):
            if path.is_file() and path != output / 'SHA256SUMS':
                manifest.write(f'{sha(path)}  {path.relative_to(output)}\n')


def mount(source, destination, readonly=True):
    return ['--mount', f'type=bind,src={source},dst={destination}'+(',readonly' if readonly else '')]


def trial_memory():
    values = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
    total = int(values['MemAvailable'].split()[0])*1024
    group = Path('/sys/fs/cgroup')
    limit = (group / 'memory.max').read_text().strip()
    usage = int((group / 'memory.current').read_text())
    free = os.statvfs(ROOT)
    return dict(host_available_bytes=total, effective_available_bytes=min(total, int(limit)-usage) if limit != 'max' else total,
                free_disk_bytes=free.f_bavail * free.f_frsize)


def cache_advice(path):
    with path.open('rb') as stream:
        os.posix_fadvise(stream.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def docker_process(output, plan, args, mounts, *, maximum_s):
    cidfile=output/'container-id.txt'
    name=f'sdk3-v3-p1-{output.stat().st_ino}'
    affinity = sorted(os.sched_getaffinity(0))[:4]
    check(len(affinity)==4, 'need same registered four CPU affinity')
    env = dict(HOME='/tmp', XDG_CACHE_HOME='/tmp/cache', DISPLAY=':99', LIBGL_ALWAYS_SOFTWARE='1',
               GALLIUM_DRIVER='llvmpipe', LP_NUM_THREADS='2', MESA_SHADER_CACHE_DISABLE='true',
               PYOPENGL_PLATFORM='glx', OMP_NUM_THREADS='2', OPENBLAS_NUM_THREADS='1',
               MALLOC_ARENA_MAX='2', MALLOC_TRIM_THRESHOLD_='131072',
               SDK3_CANDIDATE_SHA=plan['baseline_native_source'])
    command = ['timeout','--kill-after=15s',str(maximum_s),*DOCKER,'run',
               '--read-only','--network','none','--user',f'{os.getuid()}:{os.getgid()}',
               '--cap-drop','ALL','--security-opt','no-new-privileges','--ipc','private',
               '--tmpfs','/tmp:rw,nosuid,nodev,size=512m','--cidfile',str(cidfile),'--name',name,
               '--entrypoint','/usr/bin/taskset']
    for key,value in env.items():
        command.extend(['--env', f'{key}={value}'])
    command += mount(SOURCE, '/workspace-repo') + mount(output, '/out', False)
    command += mount(BASE/'runtime/libpandagl.so', '/opt/venv/lib/python3.11/site-packages/panda3d/libpandagl.so')
    for origin,destination in mounts:
        command += mount(origin, destination)
    command += [plan['image_id'],'--cpu-list',','.join(map(str,affinity)),
                '/opt/venv/bin/python','-I','-S','-B',*args]
    record(output/'command.json',command)
    with (output/'stdout.log').open('xb') as stdout, (output/'stderr.log').open('xb') as stderr:
        rc=subprocess.run(command,stdout=stdout,stderr=stderr).returncode
    (output/'launcher.exit').write_text(f'{rc}\n')
    if cidfile.is_file():
        cid=cidfile.read_text().strip()
        check(cmd(*DOCKER, 'inspect','--format','{{.Name}} {{.Image}}',cid)==f'/{name} {plan["image_id"]}',
              'container ownership or frozen image changed')
        if cmd(*DOCKER,'inspect','--format','{{.State.Running}}',cid)=='true':
            (output/'stop.log').write_text(cmd(*DOCKER,'stop','--time','5',cid)+'\n')
        (output/'container-state.json').write_text(cmd(*DOCKER,'inspect','--format','{{json .State}}',cid)+'\n')
        (output/'remove.log').write_text(cmd(*DOCKER,'rm',cid)+'\n')
    return rc
