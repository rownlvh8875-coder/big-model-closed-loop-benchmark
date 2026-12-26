"""One pass over the unused suffix of the original P1 plan. Requires sealed local SDK3 inputs."""
import json, os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
phase, mode = sys.argv[1:]
if phase not in ('s','aux') or mode not in ('check','run'):
    raise ValueError('unknown mode')
root = Path(os.environ['P1_ROOT'])
tools = root / ('tools' if phase == 's' else 'extra')
sys.path.insert(0, str(tools))
if phase == 's':
    import queue_s as worker
else:
    import follow as worker
from control import read, record, sha, check, verify_inputs, launch, trial_memory, available, PLAN_SHA

logs = HERE/'logs'
audit = HERE/'audit'
def key(r):
    return r['model'],r['id']

def folder(r):
    return root/'runs'/r['model']/r['id']

def receipts(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]

def check_history(prior, prefix):
    check(list(map(key, prior)) == list(map(key, prefix)), 'prefix mismatch')
    for rec,row in zip(prior,prefix,strict=True):
        d=folder(row)
        check(read(d/'plan-row.json') == row and sha(d/'SHA256SUMS') == rec['manifest'], 'prior receipt')
        worker.manifest(d)
        life=worker.verify_receipt(d,'model',read(d/'admission.json')['nonce'])
        check(life['steps']==rec['steps'] and life['outcome']==rec['outcome']
              and life['official_model_process_bounds']==[1,1]
              and life['official_inference_bounds']==[rec['steps']]*2, 'prior run')
    return set(map(key,prior))

def inspect():
    worker.manifest(HERE,'continuation-inputs.SHA256SUMS')
    worker.manifest(audit)
    for group in ('s','aux'):
        worker.manifest(root,group+'-inputs.SHA256SUMS')
    rows=verify_inputs()
    check(sha(root/'extra/plan.json')==PLAN_SHA and read(root/'extra/plan.json')['planned']==rows, 'different plan')
    s,aux=(read(root/'logs'/f'{k}-queue.json') for k in ('s','aux'))
    q=s+aux
    check(len(s)==59 and len(aux)==64 and len(set(map(key,q)))==123
          and all(r in rows and r['status']=='PENDING_RUNTIME_ADMISSION' for r in q), 'scope')
    if phase=='aux':
        check(worker.partition(rows,s)==aux,'aux order')
    held=set()
    for index,name,state,n in [(42,'first-held','first-state.json',23),(46,'original','container-state.json',0)]:
        stopped=q[index]
        record_root=audit/name
        life=read(record_root/'lifecycle.json')
        check(read(record_root/'plan-row.json')==stopped and stopped['model']=='1365126a'
              and life['steps']==n and life['official_inference_bounds']==[n,n]
              and life['official_model_process_bounds']==[1,1] and life.get('outcome') is None,'held slot')
        check(read(audit/state)['ExitCode']==255 and not (folder(stopped)/'report.json').exists()
              and all(sha(p)==sha(folder(stopped)/p.name) for p in record_root.iterdir()), 'interruption changed')
        held.add(key(stopped))
    unconfirmed=audit/'third-held'
    slot=q[56]
    check(key(slot)==('1365126a','t2-upstream_straight_30m-2-repeat')
          and read(unconfirmed/'plan-row.json')==slot and read(unconfirmed/'admission.json')['mode']=='model'
          and (unconfirmed/'container-id.txt').stat().st_size==0,'unconfirmed admission')
    check(not (unconfirmed/'lifecycle.json').exists() and not (unconfirmed/'report.json').exists()
          and {p.name:sha(p) for p in unconfirmed.iterdir()}=={p.name:sha(p) for p in folder(slot).iterdir()},
          'unconfirmed evidence changed')
    held.add(key(slot))
    check(read(audit/'observation.json')['absent']==[list(key(r)) for r in q[57:]],'suffix changed')
    check(read(audit/'observation.json')['boot']==Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'reboot')
    prior=receipts(audit/'prior-queue/s-verified.jsonl')+receipts(audit/'prior-log/s-verified.jsonl')
    prior+=receipts(audit/'prior-log2/s-verified.jsonl')
    prefix=s[:42]+s[43:46]+s[47:56]
    check(len(held)==3 and len(prior)==54 and all(key(r) not in held for r in q[57:]),'held separation')
    if phase=='aux' and mode=='run':
        check((logs/'s.exit').read_text().strip()=='0','S continuation held')
        prior += receipts(logs/'s-verified.jsonl')
        prefix += s[57:]
    seen=check_history(prior,prefix)
    check({(p.parent.name,p.name) for p in (root/'runs').glob('*/*')} == seen|held,'unexpected attempt')
    check(not (root/'aux-proof').exists() and not (root/'logs/aux-verified.jsonl').exists(),'prior auxiliary execution')
    return rows, (s[57:] if phase=='s' else aux),seen

def main():
    rows,queue,seen=inspect()
    check(len(queue)==(2 if phase=='s' else 64),'wrong count')
    for r in queue:
        check(not folder(r).exists() and key(r) not in seen,'prior attempt')
    print(phase,mode,len(queue),trial_memory(),flush=True)
    if mode=='check':
        return
    check(os.environ.get('SDK3_HELD_LOCK')=='owner' and os.getppid()==int((logs/'manager.pid').read_text()), 'missing owner')
    record(logs/(phase+'-owner.json'),dict(pid=os.getpid(),boot=read(audit/'observation.json')['boot'],started=time.time()))
    with (logs/(phase+'-verified.jsonl')).open('x') as stream:
        for row in queue:
            worker.manifest(HERE,'continuation-inputs.SHA256SUMS')
            worker.manifest(root,phase+'-inputs.SHA256SUMS')
            check(verify_inputs()==rows and available(),'admission failed')
            out=folder(row)
            check(not out.exists() and key(row) not in seen,'attempt already recorded')
            if row['repeat_of']:
                original=dict(row,id=row['repeat_of'],repeat_of=None)
                check(original in rows and key(original) in seen,'unverified original')
                if phase=='s':
                    worker.completed(folder(original))
                else:
                    worker.done(folder(original),original)
            gate=worker.gate_for(row) if phase=='s' else worker.proof(row,rows)
            check(not out.exists() and verify_inputs()==rows,'ownership changed')
            launch(row,'model',tools,gate)
            result=worker.completed(out) if phase=='s' else worker.done(out,row)
            check(read(out/'plan-row.json')==row,'plan mismatch')
            print(json.dumps(dict(model=row['model'],id=row['id'],steps=result['steps'],
                     outcome=result['outcome'],manifest=sha(out/'SHA256SUMS'))),file=stream,flush=True)
            os.fsync(stream.fileno())
            seen.add(key(row))

if __name__=='__main__':
    main()
