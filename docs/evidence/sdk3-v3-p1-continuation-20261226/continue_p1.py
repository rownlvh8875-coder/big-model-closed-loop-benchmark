"""One pass through 3 unclaimed replacements and 49 previously untouched P1 slots."""
import os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUDIT = HERE/'audit'
LOG = HERE/'logs'
F, Z, N = (Path(os.environ[k]) for k in ('F','Z','N'))
phase, mode = sys.argv[1:]
if phase not in ('replace','aux') or mode not in ('check','run'):
    raise ValueError('unknown phase')
if phase == 'replace':
    os.environ['P1_ROOT'] = str(Z)
    sys.path[:0] = [str(Z), str(Z/'tools')]
    import retest
    import queue_s as worker
else:
    os.environ['P1_ROOT'] = str(F)
    sys.path.insert(0,str(F/'extra'))
    import follow as worker
from control import (ROOT, BASE, read, record, check, sha, available, trial_memory,
                     verify_inputs, verify_receipt, launch, PLAN_SHA)


def key(row):
    return row['model'], row['id']


def original(row):
    return F/'runs'/row['model']/row['id']


def bind():
    worker.manifest(HERE,'inputs.SHA256SUMS')
    worker.manifest(AUDIT)
    worker.manifest(N/'audit')
    worker.manifest(F,'s-inputs.SHA256SUMS')
    worker.manifest(F,'aux-inputs.SHA256SUMS')
    obs = read(AUDIT/'observation.json')
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    check(boot == obs['boot'] != obs['old_boot'] == read(Z/'logs/queued.json')['boot']
          and obs['retake_claims'] == 0 and not obs['prior_acquired'], 'boot transition')
    if mode == 'run':
        check(os.getppid() == int((LOG/'manager.pid').read_text())
              and (LOG/'manager.boot-id').read_text().strip() == boot, 'no manager')
        for fd, path in ((9, BASE/'sdk3-benchmark.lock'),(8,Z/'queue.lock')):
            check(os.path.samefile(f'/proc/{os.getppid()}/fd/{fd}', path), 'missing owner')
    s,aux = [read(F/'logs'/f'{p}-queue.json') for p in ('s','aux')]
    check(s == read(N/'audit/prior-queue/s-queue.json') and
          aux == read(N/'audit/prior-queue/aux-queue.json'), 'queue drift')
    plan = verify_inputs()
    check(len(s)==59 and len(aux)==64 and len(set(map(key,s+aux)))==123
          and len(plan)==132 and all(r in plan and r['status']=='PENDING_RUNTIME_ADMISSION' for r in s+aux)
          and sha(F/'extra/plan.json') == sha(F/'tools/plan.json') == PLAN_SHA, 'scope')
    check(len(aux[15:])==49 and obs['absent']==[list(key(r)) for r in aux[15:]], 'wrong suffix')
    old = original(aux[14])
    life = read(old/'lifecycle.json')
    check(key(aux[14]) == ('cd210','t4-r100-v8') and read(AUDIT/'container-state.json')['ExitCode']==255
          and read(AUDIT/'container-identity.json')['container_id']==(old/'container-id.txt').read_text().strip()
          and life['steps']==269 and life['official_inference_bounds']==[538,538]
          and life.get('outcome') is None and not (old/'report.json').exists()
          and {p.name:sha(p) for p in old.iterdir()}=={p.name:sha(p) for p in (AUDIT/'original').iterdir()},
          'interrupted run changed')
    return s,aux,plan


def prepare():
    s,aux,plan=bind()
    check({(p.parent.name,p.name) for p in (F/'runs').glob('*/*')} == set(map(key,s+aux[:15])),
          'unexplained attempt')
    folders = [N/'audit'/name for name in ('prior-queue','prior-log','prior-log2')]
    files = [p/'s-verified.jsonl' for p in folders+[AUDIT/'previous-logs']]
    files.append(AUDIT/'previous-logs/aux-verified.jsonl')
    import json
    receipts=[json.loads(line) for path in files for line in path.read_bytes().splitlines()]
    first = [r for n,r in enumerate(s,1) if n not in (43,47,57)] + aux[:14]
    check(len(first)==len(receipts)==70, 'verified history')
    owners=set()
    total=0
    for row,entry in zip(first,receipts,strict=True):
        d=original(row)
        check(key(entry)==key(row) and read(d/'plan-row.json')==row and sha(d/'SHA256SUMS')==entry['manifest'], 'identity')
        worker.manifest(d)
        life=verify_receipt(d,'model',read(d/'admission.json')['nonce'])
        calls=entry['steps']*(2 if row['model']=='cd210' else 1)
        check(life['steps']==entry['steps'] and life['outcome']==entry['outcome']
              and life['official_inference_bounds']==[calls,calls] and life['official_model_process_bounds']==[1,1],
              'receipt mismatch')
        owners.add(life['process_uuid'])
        total+=calls
    check(len(owners)==70 and total==28853, 'history totals')
    if phase=='replace':
        check(not list((Z/'claims').iterdir()) and not (Z/'runs').exists()
              and not (Z/'logs/acquired.json').exists(), 'replacements already claimed')
        ready=retest.validate()
        check([n for n,_,_ in ready]==[43,47,57], 'replacement slots')
        return [(n,r,g) for n,r,g in ready]
    check(worker.partition(plan,s)==aux, 'alternate partition')
    if mode=='run':
        check((LOG/'replace.exit').read_text().strip()=='0', 'prior phase')
        for n in (43,47,57):
            row=s[n-1]
            d=Z/'runs'/row['model']/row['id']
            worker.manifest(d)
            check(read(LOG/f'{n}.json')['manifest']==sha(d/'SHA256SUMS') and
                  read(d/'plan-row.json')==row and read(Z/'claims'/f'{n}.json')['row']==row, 'replacement records')
    return [(n,r,None) for n,r in enumerate(aux[15:],76)]


def main():
    ready=prepare()
    print(phase,mode,len(ready),trial_memory(),flush=True)
    if mode=='check':
        return
    record(LOG/f'{phase}-owner.json', dict(pid=os.getpid(), started=time.time()))
    for n,row,gate in ready:
        _,_,plan=bind()
        check(available(), 'admission failed')
        out=ROOT/'runs'/row['model']/row['id']
        check(not out.exists() and row in plan, 'previous attempt')
        if phase=='replace':
            check((n,row,gate) in retest.validate(), 'replacement changed')
            inputs=Z/'tools'
        else:
            if row['repeat_of']:
                parent=dict(row,id=row['repeat_of'],repeat_of=None)
                check(parent in plan, 'repeat parent')
                worker.done(original(parent),parent)
            gate=worker.proof(row,plan)
            inputs=F/'extra'
        check(verify_inputs()==plan and not out.exists() and available(), 'changed admission')
        claims=Z/'claims' if phase=='replace' else HERE/'claims'
        record(claims/f'{n}.json', dict(row=row,time=time.time(),memory=trial_memory()))
        launch(row,'model',inputs,gate)
        result=worker.completed(out) if phase=='replace' else worker.done(out,row)
        check(read(out/'plan-row.json')==row and read(out/'gate.json')==gate, 'row changed')
        record(LOG/f'{n}.json',dict(slot=n,model=row['model'],id=row['id'],steps=result['steps'],
               outcome=result['outcome'],manifest=sha(out/'SHA256SUMS'),time=time.time()))


if __name__=='__main__':
    main()
