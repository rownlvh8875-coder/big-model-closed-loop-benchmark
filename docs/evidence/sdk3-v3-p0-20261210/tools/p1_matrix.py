"""Materialize the pinned 44-run P1 plan after new complete v2 scores exist."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import random

from scenarios import T4, T6, SEED

ROUTE_DIRECTIONS=('left_right','right_left')
COMMON=('cd210','1365126a')
SHARED_RENDERER_ERROR='ValueError: unexpected active bin configuration for the SDK3 candidate'


def matrix():
    t1=[dict(id=f't1-{mode}-{direction}',track='T1',group=mode,direction=direction,seed=SEED)
        for mode,direction in product(('fixed55','integrated55','integrated45'),ROUTE_DIRECTIONS)]
    offset=[dict(initial_offset_m=x,initial_heading_deg=0.) for x in (-.6,-.3,.3,.6)]
    heading=[dict(initial_offset_m=0.,initial_heading_deg=y) for y in (-2.,2.)]
    t2=[dict(id=f't2-{stage}-{j}',track='T2',pose=stage,perturbation=config,seed=SEED)
        for stage in ('upstream_straight_30m','first_curve_entry')
        for j,config in enumerate(offset+heading,1)]
    t3=[dict(id=f't3-{direction}-{delay}ms',track='T3',direction=direction,
             injected_delay_ms=delay,zero_delay_control=f't1-fixed55-{direction}',seed=SEED)
        for direction,delay in product(ROUTE_DIRECTIONS,(100,200))]
    t5=[dict(id=f't5-{scene}',track='T5',scenario=scene,seed=SEED)
        for scene in ('in_ramp','out_ramp')]
    rows=t1+t2+t3+list(T4)+t5+list(T6)
    if Counter(r['track'] for r in rows) != {'T1':6,'T2':12,'T3':4,'T4':8,'T5':2,'T6':8}:
        raise ValueError('v3 pinned matrix differs')
    return rows


def select(v2_results,new_ids):
    verified=[r for r in v2_results['common_ranking']
              if r['id'] in new_ids and r['verified_conditions']==19 and r['processes']==35]
    if not verified:
        raise ValueError('P1 needs a verified 19-condition score for a new model')
    return min(verified,key=lambda r:(-r['points'],r['id']))['id']


def p0_cases(t4, t6, isolated=None):
    """Use the independent receipts only for cases blocked by shared renderer state."""
    original = t4['cases']
    pending = {row['id']: row for row in original if row.get('error') == SHARED_RENDERER_ERROR}
    if not pending and isolated is None:
        return [*original, *t6['cases']]
    if isolated is None:
        raise ValueError('T4 cases affected by shared renderer state require independent results')
    if (isolated['prior_shared_worker_manifest_sha256'] != t4['source_manifest_sha256']
            or isolated['manager_exit'] != 0
            or isolated['model_processes'] != 0 or isolated['graph_calls'] != 0):
        raise ValueError('Independent T4 results must bind to the original model-free camera report')
    results = isolated['cases']
    if len(results) != len(pending) or {row['case'] for row in results} != set(pending):
        raise ValueError('Independent T4 results must cover exactly the affected cases')
    replacements = {}
    for result in results:
        case_id = result['case']
        if (result['status'] != 'VERIFIED'
                or result['launcher_exit'] != 0 or result['docker_exit'] != 0
                or result['owner_finalized_before_display_stop'] is not True
                or result['model_processes'] != 0 or result['graph_calls'] != 0):
            raise ValueError(f'Missing verified independent camera receipt for {case_id}')
        receipt = result['receipt']
        keys = ('id', 'track', 'radius_m', 'speed_mps')
        if (any(receipt[key] != pending[case_id][key] for key in keys)
                or type(receipt['passed']) is not bool or result['qualified'] is not receipt['passed']):
            raise ValueError(f'Independent T4 receipt differs from the registered case {case_id}')
        replacements[case_id] = receipt
    return [replacements.get(row['id'], row) for row in original] + t6['cases']


def build(v2_results, catalog, p0):
    ids={r['path'][:8] for r in catalog['candidates']}
    selected=select(v2_results,ids)
    reports={r['id']:r for r in p0}
    expected={r['id'] for r in (*T4,*T6)}
    if len(p0)!=len(expected) or set(reports)!=expected:
        raise ValueError('P1 requires adjudicated P0 T4/T6 camera receipts, including explicit failures')
    rows=matrix()
    planned=[]
    for model in (*COMMON,selected):
        tagged=[dict(row,model=model,max_steps=1200,repeat_of=None,
                     status=('P0_CAMERA_BLOCKED' if row['id'] in reports and not reports[row['id']]['passed']
                             else 'PENDING_RUNTIME_ADMISSION')) for row in rows]
        seed=int.from_bytes(sha256(f'sdk3-v3-p1-5177c568:{model}'.encode()).digest()[:8],'big')
        repeats=random.Random(seed).sample(rows,4)
        for repeated in repeats:
            first=next(row for row in tagged if row['id']==repeated['id'])
            tagged.append(dict(first,id=first['id']+'-repeat',repeat_of=first['id']))
        planned.extend(tagged)
    if len(planned)!=132:
        raise ValueError('P1 process budget exceeded')
    return dict(schema='sdk3-v3-p1-plan',selected_new_model=selected,
                model_run_limit=132, planned=planned, unverified_runtime_only=True)

if __name__=='__main__':
    p=ArgumentParser()
    p.add_argument('v2',type=Path)
    p.add_argument('catalog',type=Path)
    p.add_argument('p0',type=Path,nargs=2)
    p.add_argument('out',type=Path)
    p.add_argument('--t4-isolated',type=Path,help='Verified independent T4 camera results')
    a=p.parse_args()
    load=lambda q:json.loads(q.read_bytes())
    t4,t6=map(load,a.p0)
    rows=p0_cases(t4,t6,load(a.t4_isolated) if a.t4_isolated else None)
    result=build(load(a.v2),load(a.catalog),rows)
    with a.out.open('x') as f:
        json.dump(result,f,indent=2)
        f.write('\n')
