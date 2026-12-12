"""Run each eligible new model once per published SDK3 condition/repetition."""
from datetime import datetime, timezone
import fcntl
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
import sys

V=Path(__file__).resolve().parents[1]
R=V.parent
SOURCE=V/'runtime-source'
BASE=Path('/workspace/sdk3-resume-recovery-20261203.aCVTLm')
SDK=BASE/'runtime/libpandagl.so'
DEPS=BASE/'runtime/model-deps'
PYTHON=sys.executable
DOCKER=('docker','--host=unix:///var/run/docker.sock')
PY=dict(os.environ,PYTHONPATH=str(SOURCE))
PLAN=json.loads((V/'campaign-plan.json').read_text())
LOGS=V/'logs'

def write(p,o):
    with p.open('x') as f:
        json.dump(o,f,indent=2)
        f.write('\n')

def file_sha(p):
    with p.open('rb') as f:
        return file_digest(f,'sha256').hexdigest()

def seal(out):
    with (out/'SHA256SUMS').open('x') as f:
        for p in sorted(out.rglob('*')):
            if p.is_file() and p.name!='SHA256SUMS':
                f.write(f'{file_sha(p)}  {p.relative_to(out)}\n')

def cli(module,args,log):
    with (LOGS/f'{log}.stdout.log').open('xb') as out,(LOGS/f'{log}.stderr.log').open('xb') as err:
        return subprocess.run([PYTHON,'-B','-m',module,*map(str,args)],stdout=out,stderr=err,cwd=SOURCE,env=PY).returncode

def probe(case):
    g,seed,scene=(case[k] for k in ('group','seed','scenario'))
    track='lateral' if g=='fixed55' else 'integrated' if g.startswith('integrated') else g
    if g in ('fixed55','integrated55'):
        dirs=[Path(PLAN['prior_fixed_probe_root'])/f'{scene}-{seed}-{i}' for i in range(2)]
        for folder in dirs:
            subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=folder,check=True)
        return dirs
    if track=='ramps':
        dirs=[V/'probes'/'ramps'/f'{seed}-{scene}'/f'run-{i}' for i in range(2)]
        module,prefix='scripts.run_sdk3_ramp_case',[]
    else:
        dirs=[V/'probes'/g/f'{seed}-{scene}'/f'run-{i}' for i in range(2)]
        module,prefix='scripts.run_sdk3_benchmark_case',[track]
    good=True
    for i,folder in enumerate(dirs):
        rc=cli(module,[*prefix,'probe','--out',folder,'--sdk',SDK,'--seed',seed,'--scenario',scene],
               f'probe-{g}-{seed}-{scene}-{i}')
        if folder.is_dir():
            seal(folder)
        good &= rc==0
    return dirs if good else None

def clean_weight_cache():
    for m in PLAN['models']:
        with (R/'weights'/f'{m}.onnx').open('rb') as stream:
            os.posix_fadvise(stream.fileno(),0,0,os.POSIX_FADV_DONTNEED)

def run(case,proof,model):
    g,seed,scene=(case[k] for k in ('group','seed','scenario'))
    track='lateral' if g=='fixed55' else 'integrated' if g.startswith('integrated') else g
    weight=R/'weights'/f'{model}.onnx'
    folder=V/'cases'/model/g/f'{seed}-{scene}'
    if proof is None:
        return dict(model=model,**case,status='CAMERA_ADMISSION_FAILED',attempts=[])
    clean_weight_cache()
    common=['--sdk',SDK,'--deps',DEPS,'--model-file',weight,'--model-id',model,'--seed',seed,'--scenario',scene]
    if g=='ramps':
        gate=proof
        codes=[cli('scripts.run_sdk3_ramp_case',['model','--out',folder/f'run-{i}',*common,'--gate',gate],
                   f'model-{model}-{g}-{seed}-{scene}-{i}') for i in range(2)]
    else:
        codes=[cli('scripts.run_sdk3_benchmark_case',[track,'model','--out',folder,*common,
                    '--probe',proof[0],'--probe',proof[1]],f'model-{model}-{g}-{seed}-{scene}')]
    if folder.is_dir():
        seal(folder)
    return dict(model=model,**case,status='RAW_RECORDED' if not any(codes) else 'EXECUTION_OR_ADMISSION_FAILED',
                paths=str(folder.relative_to(V)),attempts=codes)

def note(event):
    with (V/'stage-ledger.jsonl').open('a') as f:
        f.write(json.dumps(event,allow_nan=False)+'\n')
        f.flush()
        os.fsync(f.fileno())
    print(json.dumps(event),flush=True)

def main():
    if any((V/'cases').iterdir()) or (V/'stage-ledger.jsonl').exists():
        raise RuntimeError('Refuse duplicate official campaign')
    for m in PLAN['models']:
        spec=json.loads((SOURCE/'model_specs'/f'{m}.json').read_bytes())
        p=R/'weights'/f'{m}.onnx'
        if p.stat().st_size!=spec['nbytes'] or file_sha(p)!=spec['sha256']:
            raise ValueError('Candidate official source bytes changed')
    with (BASE/'sdk3-benchmark.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        active=subprocess.check_output([*DOCKER,'ps','-q','--filter','name=sdk3-'],text=True)
        if active.strip():
            raise RuntimeError('Another SDK3 job owns the model slot')
        for group in ('fixed55','integrated55','integrated45','ramps','longitudinal'):
            subset=[c for c in PLAN['cases'] if c['group']==group]
            verified={}
            for case in subset:
                result=probe(case)
                verified[case['seed'],case['scenario']]=result
                note(dict(stage='CAMERA',**case,ready_for_offline_gate=result is not None))
            if group=='ramps':
                gate=V/'probes'/'ramps'/'camera-gate.json'
                rc=cli('scripts.verify_sdk3_ramps',['probe',gate.parent,'--out',gate],'ramp-admission')
                value=json.loads(gate.read_text()) if gate.is_file() else {}
                verified=dict.fromkeys(verified,gate if rc==0 and value.get('all_cases_admitted') else None)
            for model in PLAN['models']:
                for case in subset:
                    key=case['seed'],case['scenario']
                    note(dict(stage='MODEL_CASE_PENDING',model=model,**case))
                    outcome=run(case,verified[key],model)
                    note(dict(stage='MODEL_CASE_DONE',**outcome))
    return 0

if __name__=='__main__':
    rc=1
    try:
        (LOGS/'owner.pid').write_text(str(os.getpid())+'\n')
        (LOGS/'owner.boot-id').write_bytes(Path('/proc/sys/kernel/random/boot_id').read_bytes())
        (LOGS/'owner.started').write_text(datetime.now(timezone.utc).isoformat()+'\n')
        rc=main()
    finally:
        (LOGS/'owner.exit').write_text(f'{rc}\n')
    sys.exit(rc)
