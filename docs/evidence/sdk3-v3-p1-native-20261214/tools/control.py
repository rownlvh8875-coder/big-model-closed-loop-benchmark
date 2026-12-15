"""Serial SDK3 admission, exclusive attempt ledger and evidence seal for P1."""
from container_host import (ROOT, BASE, SOURCE, DOCKER, GIB, cache_advice, cmd, read, record, sha, check,
                            seal, trial_memory, docker_process)
from pathlib import Path
import fcntl
import gzip
import json
import os
import subprocess
import sys
import time
import uuid

IMAGE = 'sha256:b9d673de93f1857e4dfa5ed6a48330d568ef96fce7f3cc975f0c688877e6e26e'
SDK = '27cd80fb1c06feaa7da8b5658cce918d1e3ab71c304a0c0ce42e30688ac008f3'
SOURCE_REV = 'eaf3f3ed19a4a99ed9fe654dc45eb877c7ef26b0'
PLAN_SHA = '8baf110f7ae1b45e6861022b4c8edd5acd7ccac9210650946d4aba33734e2c94'
WEIGHTS = {'1365126a':('P1_MDV3', '35976b11be3904eb78e32f7dc55a6abf8e9433ac5aa391a1998f1e9ce001b199'),
           'c5a2b4de':('P1_C5', '4372a461bf5f28e4b85d9e9c9606f7c4d20430e195e4bba87b3db7d76c1f776d')}


def verify_inputs():
    check(sha(ROOT/'tools/plan.json')==PLAN_SHA, 'plan changed')
    check(sha(BASE/'runtime/libpandagl.so')==SDK, 'sdk changed')
    check(cmd(*DOCKER,'image','inspect',IMAGE,'--format','{{.Id}}')==IMAGE, 'image missing')
    check(cmd('git','-C',SOURCE,'rev-parse','HEAD')==SOURCE_REV and
          not cmd('git','-C',SOURCE,'status','--porcelain'), 'source drift')
    check(not cmd(*DOCKER,'ps','-q','--filter','name=sdk3-'), 'another simulator already active')
    rows=read(ROOT/'tools/plan.json')['planned']
    check(len(rows)==len({(r['model'],r['id']) for r in rows})==132, 'budget')
    return rows


def verify_receipt(out, mode, nonce):
    state, owner, life, report = (read(out/name) for name in
                                 ('container-state.json','native-child.json','lifecycle.json','report.json'))
    check(int((out/'launcher.exit').read_text()) == state['ExitCode'] == owner['returncode'] == 0
          and state['Status']=='exited' and not state['OOMKilled'] and not state['Error']
          and owner['spawn_attempted'] and owner['pid']==life['pid'] and owner['server_returncode']==0
          and not owner.get('failure') and report['child_finalized_before_server_stop']
          and all(report[k]==v for k,v in life.items()) and life['provider_closed']
          and life['process_uuid']==nonce and life['status']=='RETURNED' and life['mode']==mode
          and life['sdk_sha256']==SDK, 'incomplete SDK3 lifecycle')
    if mode=='probe':
        check(life['official_inference_bounds']==life['official_model_process_bounds']==[0,0]
              and life['steps']==0 and life['first'], 'unexpected model activity')
    return life


def available():
    mem=trial_memory()
    return mem['host_available_bytes']>=12*GIB and mem['effective_available_bytes']>=8*GIB and mem['free_disk_bytes']>=8*GIB


def launch(row, mode, tools, gate):
    check(row['status']=='PENDING_RUNTIME_ADMISSION', 'not admitted')
    model=row['model']
    out = ROOT/'proofs'/row['id'] if mode=='probe' else ROOT/'runs'/model/row['id']
    mounts = [(tools,'/p1')]
    if mode=='model':
        key,digest=WEIGHTS[model]
        weight=Path(os.environ[key])
        check(sha(weight)==digest, 'weight changed')
        cache_advice(weight)
        mounts.extend([(weight,'/model.onnx'), (BASE/'runtime/model-deps','/model-deps')])
    check(available(), 'host admission failed')
    out.mkdir(parents=True, exist_ok=False)
    try:
        nonce=uuid.uuid4().hex
        record(out/'plan-row.json',row)
        record(out/'gate.json',gate)
        record(out/'admission.json',dict(nonce=nonce,mode=mode,source=SOURCE_REV,plan=PLAN_SHA,image=IMAGE,
                memory=trial_memory(),started=time.time(),boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                tool_digests={p.name:sha(p) for p in sorted(tools.glob('*.py'))}))
        print('starting',mode,model,row['id'],flush=True)
        rc=docker_process(out,dict(image_id=IMAGE,baseline_native_source=SOURCE_REV),
                        ['/p1/native.py',mode,nonce],mounts,maximum_s=600 if mode=='probe' else 9000)
        check(rc==0,'worker returned '+str(rc))
        result=verify_receipt(out,mode,nonce)
        print('returned',mode,model,row['id'],result['steps'],flush=True)
        return result
    except BaseException as exc:
        record(out/'error.json',dict(reason=f'{type(exc).__name__}: {exc}'))
        raise
    finally:
        seal(out)


if __name__=='__main__':
    with (BASE/'sdk3-benchmark.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        rows=verify_inputs()
        target=next(r for r in rows if r['model']=='1365126a' and r['id']=='t1-fixed55-left_right')
        launch(target,'probe',ROOT/'tools',read(ROOT/'gates'/f"{target['id']}.json"))
