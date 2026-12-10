"""Run the approved pilot once on the frozen SDK3 host, retaining each attempt."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import file_digest
from pathlib import Path
import fcntl
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / 'logs'
BASE = ROOT.parent
SOURCE = BASE / 'source-491a00d'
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
    name=f'sdk3-post-intrusion-{output.stat().st_ino}'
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
    command += mount(SOURCE, '/work/repo') + mount(output, '/out', False)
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


def prove_geometry(plan, case, gate):
    output = ROOT/'probes'/f"geometry-{case['seed']}"
    output.mkdir()
    try:
        rc = docker_process(output, plan, ['/pilot-code/preflight_geometry.py',str(case['seed'])],
                            [(ROOT/'code','/pilot-code')],maximum_s=285)
        check(rc == 0, 'native ramp adjacent-lane probe failed')
        receipt = read(output/'geometry.json')
        state = read(output/'container-state.json')
        owner = read(output/'native-child.json')
        check(receipt['provider_closed'] and receipt['onnx_calls']==receipt['model_processes']==0
              and not receipt['onnxruntime_imported'] and receipt['geometry']==gate['geometry']
              and receipt['driver']==gate['driver'] and receipt['sdk_sha256']==plan['sdk_sha256']
              and not state['OOMKilled'] and state['ExitCode']==owner['returncode']==0,
              'ramp shared boundary/geometry failed same-context checks')
        return sha(output/'geometry.json')
    finally:
        seal(output)


def record_attempt(plan, case, model, index, qualified, geometry_sha):
    output=ROOT/'cases'/case['key']/model/f'run-{index}'
    output.mkdir(parents=True)
    row = dict(case=case['key'], model=model, repeat=index, status='PREFLIGHT_BLOCKED')
    try:
        for path in (BASE/'runtime/frozen-image.tar', BASE/'received/panda-sdk-image-20261115-03.zip'):
            if path.is_file():
                cache_advice(path)
        check(not cmd(*DOCKER,'ps','-q','--filter','name=sdk3-'), 'previous SDK3 container still present')
        mounts=[(ROOT/'code','/pilot-code'),
                (ROOT/'code/overlay/full_s_validation.py','/work/repo/bigbench/full_s_validation.py'),
                (ROOT/'code/overlay/sdk3_native_ramp.py','/work/repo/bigbench/sdk3_native_ramp.py'),
                (BASE/'runtime/model-deps','/model-deps')]
        if model == 'cd210':
            preserved=ROOT/'cd210-gates'/case['key']/'camera-admission.json'
            check(sha(preserved)==case['cd210_qualified_camera_sha256'], 'CD210 history manifest identity changed')
            mounts += [(ROOT/'code/cd210','/restore-check'),(preserved,'/camera-gate/camera-admission.json'),
                       (BASE/'cd210','/cd210')]
            args=['/restore-check/campaign_worker.py','model',case['key']]
        else:
            weight=ROOT/'weights'/f'{model}.onnx'
            spec=plan['models'][model]
            check(weight.stat().st_size==spec['nbytes'] and sha(weight)==spec['sha256'], 'official weight identity changed')
            cache_advice(weight)
            mounts += [(weight,'/model.onnx'),(qualified,'/pilot-camera.json')]
            script='sdk3_native_ramp.py' if case['group']=='in_ramp' else 'sdk3_sidewalk_full_s.py'
            args=[f'/work/repo/scripts/{script}','model','--out','/out','--seed',str(case['seed']),
                  '--scenario',case['scenario'],'--model-id',model]
        memory=trial_memory()
        record(output/'host-resource.json',memory)
        check(memory['host_available_bytes']>=12*GIB and memory['effective_available_bytes']>=8*GIB
              and memory['free_disk_bytes']>=8*GIB,'host RAM, effective RAM or disk below frozen threshold')
        record(output/'admission.json',dict(qualified_camera_sha256=sha(qualified), geometry_sha256=geometry_sha,
                                            approved_plan_sha256=sha(ROOT/'trial-plan.json')))
        row['status']='EXECUTION_UNCONFIRMED'
        rc=docker_process(output,plan,args,mounts,maximum_s=9050)
        row['exit']=rc
        run=output/'run.json'
        if run.is_file():
            data=read(run)
            row.update(feedback_rows=len(data['frames']), rule_status=data.get('merge_pilot',{}).get('exploratory_status'))
        if (output/'report.json').is_file():
            receipt=read(output/'report.json')
            row['model_process_bounds']=receipt.get('model_process_bounds',receipt.get('official_model_process_bounds'))
            if model=='cd210':
                evidence=receipt.get('graph_calls',{})
                known=sum(c['completed'] for c in evidence.values())
                row['graph_call_bounds']=[known,sum(c['started'] for c in evidence.values())]
            else:
                row['graph_call_bounds']=receipt.get('official_inference_bounds')
        row['status']='RAW_RESULT' if rc==0 and run.is_file() and 'merge_pilot' in data else 'EXECUTION_ERROR'
    except (RuntimeError, OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        row['error']=f'{type(error).__name__}: {error}'
    finally:
        record(output/'attempt.json',row)
        seal(output)
    return row


def main():
    subprocess.run(['sha256sum','--quiet','-c','pilot-inputs.SHA256SUMS'], cwd=ROOT, check=True)
    check(not any((ROOT/'cases').iterdir()),'campaign already has attempt directories')
    check(cmd('git','-C',str(SOURCE),'status','--porcelain')=='','frozen source has pending changes')
    plan=read(ROOT/'trial-plan.json')
    check(cmd('git','-C',str(SOURCE),'rev-parse','HEAD')==plan['baseline_native_source'],'frozen source differs')
    check(cmd(*DOCKER,'image','inspect',plan['image_id'],'--format','{{.Id}}')==plan['image_id'],'frozen image differs')
    check(sha(BASE/'runtime/libpandagl.so')==plan['sdk_sha256'],'frozen SDK differs')
    for spec in plan['cd210_pins']:
        path=BASE/spec['file']
        check(path.stat().st_size==spec['size'] and sha(path)==spec['sha256'],'CD210 weight identity changed')
        cache_advice(path)
    with (BASE/'sdk3-benchmark.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        check(not cmd(*DOCKER,'ps','-q','--filter','name=sdk3-'),'active SDK3 work')
        subprocess.run([str(ROOT/'.offline-python/bin/python'),'-B',str(ROOT/'verify_probe_pairs.py')],
                       cwd=ROOT,env=dict(os.environ,PYTHONPATH=str(SOURCE)),check=True)
        results=[]
        for case in plan['cases']:
            qualified=ROOT/'qualified-cameras'/f"{case['key']}.json"
            geometry_sha=None
            if not qualified.is_file():
                row=dict(case=case['key'],status='CAMERA_GATE_FAILED',
                         error=read(ROOT/'qualified-cameras/failures.json')[case['key']])
                results.append(row)
                print(json.dumps(row),flush=True)
                continue
            if case['group']=='in_ramp':
                try:
                    geometry_sha=prove_geometry(plan,case,read(qualified))
                except (OSError,ValueError,KeyError,subprocess.SubprocessError) as err:
                    row=dict(case=case['key'],status='NATIVE_GEOMETRY_GATE_FAILED',error=str(err))
                    results.append(row)
                    print(json.dumps(row),flush=True)
                    continue
            for model in plan['run_order']:
                for repeat in range(2):
                    row=record_attempt(plan,case,model,repeat,qualified,geometry_sha)
                    results.append(row)
                    print(json.dumps(row),flush=True)
        record(ROOT/'campaign-results.json',dict(protocol=plan['protocol'], attempts=results,
                                               statuses=Counter(r['status'] for r in results)))
        return 0

if __name__=='__main__':
    code=1
    try:
        (LOGS/'campaign-manager.pid').write_text(str(os.getpid())+'\n')
        (LOGS/'campaign-manager.boot-id').write_text(Path('/proc/sys/kernel/random/boot_id').read_text())
        (LOGS/'campaign-manager.started').write_text(datetime.now(timezone.utc).isoformat()+'\n')
        code=main()
    finally:
        (LOGS/'campaign-manager.exit').write_text(f'{code}\n')
    sys.exit(code)
