"""Exclusive continuation for the complement of the large S rows of the pinned P1 schedule."""
from control import *
from hashlib import sha256


def manifest(folder, filename='SHA256SUMS'):
    subprocess.run(['sha256sum','--quiet','--strict','-c',filename],cwd=folder,check=True)


def slot(p):
    return p['model'],p['id']


def partition(rows, first):
    check(len(rows)==len(set(map(slot,rows)))==132 and len(first)==59,'scope count')
    admissible=[r for r in rows if r['status']=='PENDING_RUNTIME_ADMISSION']
    check(len(admissible)==123 and all(r in admissible for r in first)
          and len(set(map(slot,first)))==59,'previous plan mismatch')
    rest=[r for r in admissible if r not in first]
    check(len(rest)==64 and all(r['model']=='cd210' or r['track'] in ('T5','T6') for r in rest),
          'not a disjoint continuation')
    sequence=[]
    for track in ('T1','T3','T4','T2','T5','T6'):
        for key in dict.fromkeys(r['id'] for r in rest if r['track']==track):
            for p in rest:
                if p['id']==key:
                    if p['repeat_of']:
                        check((p['model'],p['repeat_of']) in set(map(slot,sequence)), 'independent order')
                    sequence.append(p)
    check(len(sequence)==64 and set(map(slot,sequence+first))==set(map(slot,admissible)), 'coverage')
    return sequence


def proof(row,rows):
    kind='split' if row['model']=='cd210' else 'combined'
    key=row['repeat_of'] or row['id']
    gate=read(ROOT/'more-gates'/f'{key}.json')
    folder=ROOT/'aux-proof'/kind/key
    if not folder.exists():
        original=next(r for r in rows if slot(r)==(row['model'],key))
        launch(original,'probe',ROOT/'extra',gate)
    manifest(folder)
    receipt=verify_receipt(folder,'probe',read(folder/'admission.json')['nonce'])
    check(receipt['id']==key and receipt['geometry']==gate['geometry'] and
          receipt['driver']==gate['driver'] and read(folder/'gate.json')==gate and
          len(receipt['history'])==(5 if kind=='split' else 1),'unverified prelude')
    if kind=='combined':
        check(receipt['first']==gate['first'],'combined reference mismatch')
    if row['track']=='T5' and row['scenario']=='in_ramp':
        check(receipt['terminal_gate_m']>0 and receipt['adjacent'], 'shared boundary')
    return dict(gate, history=receipt['history'], first=receipt['first'],
                probe_sha256=sha(folder/'SHA256SUMS'), original_single_frame=gate['first'])


def done(folder,row):
    manifest(folder)
    result=verify_receipt(folder,'model',read(folder/'admission.json')['nonce'])
    split=row['model']=='cd210'
    n=result['steps']
    calls=n*(2 if split else 1)
    check(1<=n<=1200 and result['outcome'] in ('FULL_DEPARTURE','ROUTE_END','TIME_LIMIT',
          'LEAD_GAP_NONPOSITIVE','OUTER_EDGE_INTRUSION','BEFORE_MERGE_INTRUSION')
          and result['official_model_process_bounds']==[1,1] and result['official_inference_bounds']==[calls,calls]
          and result['ort']=='1.20.1' and result['providers']==['CPUExecutionProvider']
          and result['history']==read(folder/'gate.json')['history'] and read(folder/'plan-row.json')==row
          and slot(row)==slot(result),'model count or history')
    if split:
        check(result['camera_gate_passed'] and result['completed_graphs']==calls
              and result['model_sha256']==sha256(json.dumps(result['pins'],sort_keys=True).encode()).hexdigest()
              and result['model_commit']=='5b6436a90cf6902b8aaa71c2b6f3d7164d8ae391','split contract')
    else:
        check(result['model_sha256']==WEIGHTS[row['model']][1], 'combined contract')
    seen=0
    with gzip.open(folder/'steps.jsonl.gz','rt') as stream:
        for seen,line in enumerate(stream,1):
            d=json.loads(line)
            f=d['frame']
            check(f['step']==seen==d['telemetry']['step']==d['bridge']['step']==d['input']['step']
                  and abs(f['time_s']-.05*seen)<1e-9 and f['new_img_sha256']==d['input']['actual_tensor_sha256']
                  and d['telemetry']['b6_status']=='DECODED_PINNED_LAYOUT'
                  and d['telemetry']['model_curvature_1pm']==-d['bridge']['applied_world_action']['curvature_1pm']
                  and d['telemetry']['model_accel_mps2']==d['bridge']['applied_world_action']['acceleration_mps2'],
                  'step binding')
    check(seen==n, 'trajectory cut')
    return result


def ready():
    first=read(ROOT/'logs/s-queue.json')
    verified=[json.loads(s) for s in (ROOT/'logs/s-verified.jsonl').read_text().splitlines()]
    check(list(map(slot,verified))==list(map(slot,first)), 'first batch incomplete')
    for v in verified:
        d=ROOT/'runs'/v['model']/v['id']
        check(v['manifest']==sha(d/'SHA256SUMS'), 'prior manifest changed')
        manifest(d)


def run():
    first=read(ROOT/'logs/s-queue.json')
    check(sha(ROOT/'extra/plan.json')==PLAN_SHA,'plan')
    rows=read(ROOT/'extra/plan.json')['planned']
    rest=partition(rows,first)
    boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    record(ROOT/'logs/aux-owner.json',dict(pid=os.getpid(),boot=boot,queued=time.time()))
    record(ROOT/'logs/aux-queue.json',rest)
    check(read(ROOT/'logs/s-owner.json')['boot']==boot, 'prior boot')
    while not (ROOT/'logs/s.exit').exists():
        os.kill(int((ROOT/'logs/s.pid').read_text()),0)
        time.sleep(30)
    check((ROOT/'logs/s.exit').read_text().strip()=='0','first queue failed or interrupted')
    with (BASE/'sdk3-benchmark.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        ready()
        check(verify_inputs()==rows,'plan drift')
        for row in rest:
            manifest(ROOT,'aux-inputs.SHA256SUMS')
            verify_inputs()
            out=ROOT/'runs'/row['model']/row['id']
            check(not out.exists(),'previous attempt')
            if row['repeat_of']:
                original=next(r for r in rest if slot(r)==(row['model'],row['repeat_of']))
                done(out.parent/row['repeat_of'],original)
            gate=proof(row,rows)
            launch(row,'model',ROOT/'extra',gate)
            result=done(out,row)
            with (ROOT/'logs/aux-verified.jsonl').open('a') as s:
                print(json.dumps(dict(model=row['model'],id=row['id'],steps=result['steps'],
                       outcome=result['outcome'],manifest=sha(out/'SHA256SUMS'))),file=s,flush=True)
                os.fsync(s.fileno())


if __name__=='__main__':
    run()
