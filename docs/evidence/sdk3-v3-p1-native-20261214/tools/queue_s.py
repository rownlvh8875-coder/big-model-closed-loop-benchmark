"""Single-owner P1 S-curve queue. Existing attempt directories are never launched again."""
from control import *
from hashlib import sha256
from datetime import datetime, timezone


def manifest(folder, filename='SHA256SUMS'):
    subprocess.run(['sha256sum','--quiet','--strict','-c',filename],cwd=folder,check=True)


def gate_for(row):
    key = row['repeat_of'] or row['id']
    gate = read(ROOT/'gates'/f'{key}.json')
    proof = ROOT/'proofs'/key
    if row['track']=='T2' and not proof.exists():
        original = next(r for r in read(ROOT/'tools/plan.json')['planned']
                        if r['id']==key and r['model']==row['model'])
        launch(original,'probe',ROOT/'tools',gate)
    if proof.exists():
        manifest(proof)
        life=verify_receipt(proof,'probe',read(proof/'admission.json')['nonce'])
        check(life['id']==key and life['geometry']==gate['geometry']
              and life['driver']==gate['driver'] and read(proof/'gate.json')==gate, 'probe not bound')
        check(gate['first'] in (None,life['first']), 'first frame drift')
        gate['first']=life['first']
        gate['probe_sha256']=sha(proof/'SHA256SUMS')
    check(gate['first'] is not None,'no fresh camera proof')
    return gate


def completed(out):
    manifest(out)
    admission=read(out/'admission.json')
    result=verify_receipt(out,'model',admission['nonce'])
    row=read(out/'plan-row.json')
    n=result['steps']
    check(1<=n<=1200 and result['outcome'] in ('FULL_DEPARTURE','ROUTE_END','TIME_LIMIT')
          and result['official_model_process_bounds']==[1,1] and result['official_inference_bounds']==[n,n]
          and result['ort']=='1.20.1' and result['providers']==['CPUExecutionProvider']
          and result['model_sha256']==WEIGHTS[row['model']][1]
          and result['first']==read(out/'gate.json')['first']
          and result['id']==row['id'] and result['model']==row['model'], 'model receipt')
    seen = 0
    with (out/'steps.jsonl').open() as stream:
        for seen,line in enumerate(stream,1):
            data=json.loads(line)
            f=data['frame']
            check(f['step']==seen==data['telemetry']['step']==data['bridge']['step']
                  and abs(f['time_s']-.05*seen)<1e-9 and f['new_img_sha256']==data['input']['actual_tensor_sha256']
                  and f['parent_model_action']==data['bridge']['parent_model_action']
                  and f['undelayed_world_action']==data['bridge']['applied_world_action']
                  and data['telemetry']['b6_status']=='DECODED_PINNED_LAYOUT','step binding')
    check(seen==n, 'unexpected trajectory length')
    return result


def run():
    rows=verify_inputs()
    with (ROOT/'logs/s-owner.json').open('x') as stream:
        json.dump(dict(pid=os.getpid(),started=datetime.now(timezone.utc).isoformat(),
                       boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()),stream)
    # Alternate checkpoints, and schedule repeats only after their originals.
    queue = []
    for group in ('T1','T3','T4','T2'):
        keys = dict.fromkeys(r['id'] for r in rows if r['model'] in WEIGHTS and r['track']==group)
        queue.extend(p for key in keys for m in WEIGHTS for p in rows if p['model']==m and p['id']==key
                     and p['status']=='PENDING_RUNTIME_ADMISSION')
    expected = {(r['model'],r['id']) for r in rows if r['model'] in WEIGHTS and r['track'] in ('T1','T2','T3','T4')
                and r['status']=='PENDING_RUNTIME_ADMISSION'}
    check(len(queue)==len(expected)==59 and {(r['model'],r['id']) for r in queue}==expected, 'sealed large S queue')
    record(ROOT/'logs/s-queue.json',queue)
    for row in queue:
        manifest(ROOT,'s-inputs.SHA256SUMS')
        verify_inputs()
        path=ROOT/'runs'/row['model']/row['id']
        check(not path.exists(), 'prior attempt or uncertain ownership')
        if row['repeat_of']:
            completed(path.parent/row['repeat_of'])
        gate=gate_for(row)
        launch(row,'model',ROOT/'tools',gate)
        result=completed(path)
        with (ROOT/'logs/s-verified.jsonl').open('a') as stream:
            print(json.dumps(dict(model=row['model'], id=row['id'], steps=result['steps'],
                                 outcome=result['outcome'], manifest=sha(path/'SHA256SUMS'))),file=stream,flush=True)
            os.fsync(stream.fileno())


if __name__=='__main__':
    with (BASE/'sdk3-benchmark.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run()
