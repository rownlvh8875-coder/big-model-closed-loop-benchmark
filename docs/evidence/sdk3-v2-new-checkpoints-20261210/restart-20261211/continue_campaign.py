"""Continue the approved SDK3 schedule only for conditions with zero prior model launches."""
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys

import campaign as trial

V=trial.V
R=trial.R
SCOPE=json.loads((V/'continuation-scope.json').read_bytes())
LOGS=trial.LOGS


def key(case):
    return case['group'],case['seed'],case['scenario']


def folder(case):
    group,seed,scene=key(case)
    return V/'cases'/case['model']/group/f'{seed}-{scene}'


def clean_own_file_cache():
    sources=[*(R/'weights').glob('*.onnx'),trial.BASE/'received'/'panda-sdk-image-20261115-03.zip',
             trial.BASE/'runtime'/'frozen-image.tar']
    for p in sources:
        if p.is_file():
            with p.open('rb') as handle:
                os.posix_fadvise(handle.fileno(),0,0,os.POSIX_FADV_DONTNEED)


def main():
    subprocess.run(['sha256sum','--quiet','-c','continuation-inputs.SHA256SUMS'],cwd=V,check=True)
    if (V/'stage-ledger.jsonl').exists() or any(folder(case).exists() for case in SCOPE['queued']):
        raise RuntimeError('Official continuation already used; inspect original results')
    if any(folder(case).exists() for case in SCOPE['interrupted']):
        raise RuntimeError('Interrupted condition must remain unscored')
    for row in SCOPE['completed']:
        existing=folder(row)
        if not existing.is_symlink() or trial.file_sha(existing/'SHA256SUMS')!=row['source_manifest_sha256']:
            raise ValueError('Completed original case or evidence manifest changed')
        subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=existing,check=True)
    if (subprocess.check_output(['git','-C',str(trial.SOURCE),'rev-parse','HEAD'],text=True).strip()
          != trial.PLAN['registered_src']
            or subprocess.check_output(['git','-C',str(trial.SOURCE),'status','--porcelain'],text=True).strip()):
        raise ValueError('Original registered runtime checkout identity is required')
    for model in trial.PLAN['models']:
        spec=json.loads((trial.SOURCE/'model_specs'/f'{model}.json').read_bytes())
        weight=R/'weights'/f'{model}.onnx'
        if weight.stat().st_size!=spec['nbytes'] or trial.file_sha(weight)!=spec['sha256']:
            raise ValueError(f'Official weight changed: {model}')
    with (trial.BASE/'sdk3-benchmark.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if subprocess.check_output([*trial.DOCKER,'ps','-q','--filter','name=sdk3-'],text=True).strip():
            raise RuntimeError('A running SDK3 worker already owns the slot')
        clean_own_file_cache()
        proof={}
        ramps_admitted=False
        for original in SCOPE['queued']:
            case={k:original[k] for k in ('group','seed','scenario','repeats')}
            model=original['model']
            if case['group']=='ramps':
                if not ramps_admitted:
                    for ramp in trial.PLAN['cases']:
                        if ramp['group']=='ramps':
                            evidence=trial.probe(ramp)
                            trial.note(dict(stage='CAMERA',**ramp,ready_for_offline_gate=evidence is not None))
                    gate=V/'probes'/'ramps'/'camera-gate.json'
                    rc=trial.cli('scripts.verify_sdk3_ramps',['probe',gate.parent,'--out',gate],'ramp-admission')
                    valid=rc==0 and gate.is_file() and json.loads(gate.read_bytes())['all_cases_admitted']
                    proof.update({key(r):gate if valid else None for r in trial.PLAN['cases'] if r['group']=='ramps'})
                    ramps_admitted=True
            elif key(case) not in proof:
                evidence=trial.probe(case)
                proof[key(case)]=evidence
                trial.note(dict(stage='CAMERA',**case,ready_for_offline_gate=evidence is not None))
            clean_own_file_cache()
            trial.note(dict(stage='MODEL_CASE_PENDING',model=model,**case,launch_reason=original['launch_reason']))
            outcome=trial.run(case,proof[key(case)],model)
            trial.note(dict(stage='MODEL_CASE_DONE',**outcome))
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
