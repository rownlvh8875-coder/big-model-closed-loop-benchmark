"""Validate the checkpoint and queue split with the Python standard library only."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import lzma
import re

here = Path(__file__).resolve().parent
evidence = here.parent
followup = evidence / 'sdk3-v3-p1-followup-20261214'
runs = evidence / 'sdk3-v3-p1-runs-20261214'


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


def verify():
    data = read(here / 'recovery.json')
    check = read(here / 'frame-checks.json')
    first = read(followup / 'logs/s-queue.json')
    aux = read(followup / 'logs/aux-queue.json')
    plan = followup / 'extra/plan.json'
    require(digest(plan) == data['plan_sha256'], 'plan digest')
    rows = read(plan)['planned']
    q = first + aux
    require([len(rows), len(first), len(aux)] == [132, 59, 64], 'counts')
    require(len({(r['model'],r['id']) for r in q}) == len(q) == 123, 'eligibility')
    require(all((r in q) == (r['status']=='PENDING_RUNTIME_ADMISSION') for r in rows), 'partition')
    held = data['interrupted']
    nxt = data['continuation']
    require((held['slot'], held['model'], held['id']) == (43, q[42]['model'], q[42]['id']), 'held slot')
    require(held['container_exit']==255 and held['score'] is None and held['driver_result'] is None
            and not held['automatic_retry'] and not held['terminal_report'], 'terminal state')
    require(nxt['first_case']==q[43] and q[43]['model']!=q[42]['model'] and q[43]['id']==q[42]['id'], 'next model')
    require(data['remaining_order']==[dict(slot=i,model=r['model'],id=r['id'])
                                     for i,r in enumerate(q[43:],44)], 'unused order')
    require(nxt['remaining_s']==len(first[43:]) and nxt['remaining_aux']==len(aux), 'suffix sizes')
    require(digest(followup/'reporting/review.py')==nxt['review_sha256'], 'reviewer')
    require(digest(evidence/'sdk3-v3-p1-publication-fix-20261214/extract.py')==
            nxt['active_publication_extractor_sha256'], 'extractor')
    owners=set()
    calls=Counter()
    ends={m:Counter() for m in data['verified_by_model']}
    for case in q[:42]:
        m = case['model']
        with lzma.open(runs/m/(case['id']+'.json.xz'),'rt') as f:
            run=json.load(f)
        require(run['status']=='VERIFIED' and run['model']==m and run['id']==case['id'], 'identity')
        require(run['process_uuid'] not in owners and run['process_exit']==run['container_exit']==0, 'lifecycle')
        owners.add(run['process_uuid'])
        require(run['calls']==run['steps']==len(run['frames'])==len(run['telemetry']), 'counts')
        calls[m]+=run['calls']
        ends[m][run['outcome']]+=1
    require(len(owners)==data['verified_runs']==42 and sum(calls.values())==data['verified_calls']==13468, 'total')
    for model,item in data['verified_by_model'].items():
        require(item==dict(verified=sum(ends[model].values()),calls=calls[model],outcomes=ends[model]), 'model counts')
    require(held['last_bounds']==[23,23] and len(check['held'])==held['recorded_steps']==23, 'interrupted calls')
    require(len(check['next_first_five'])==nxt['sampled_calls']==5,'new sample')
    for series in check.values():
        for i,f in enumerate(series,1):
            require(f['step']==i and abs(f['time_s']-.05*i)<1e-9, 'sequence')
            require(f['input_sha256']==f['actual_input_sha256'] and f['road_sha256']!=f['wide_sha256'], 'camera')
            require(all(re.fullmatch('[0-9a-f]{64}',v) for k,v in f.items() if k.endswith('sha256')), 'digest format')
    for k in ['input_sha256','road_sha256','wide_sha256']:
        require(check['held'][0][k]==check['next_first_five'][0][k], 'first input')
    print('Verified 42 completed runs / 13468 calls, 1 held / 23 recorded steps, 80 remaining at handoff / 5 sampled steps.')


if __name__=='__main__':
    verify()
