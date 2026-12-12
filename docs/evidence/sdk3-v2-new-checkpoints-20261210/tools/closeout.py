"""Verify raw registered runs, score only complete v2 candidates and line them up with the published 11."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from bigbench.benchmark_results import lateral_pair, verify_longitudinal
from frozen_v2 import lateral_score, longitudinal_score

V=Path(__file__).resolve().parents[1]
R=V.parent

def read(p):
    return json.loads(p.read_bytes())

def write(p,d):
    with p.open('x') as f:
        json.dump(d,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write('\n')

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def require(x,note):
    if not x:
        raise ValueError(note)

def verify(folder):
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=folder,check=True)

def score_case(model, case, rubric):
    track,seed,scene=(case[k] for k in ('group','seed','scenario'))
    grouped=V/'cases'/model/track
    parent=grouped/f'{seed}-{scene}'
    verify(parent)
    if track=='ramps':
        gate_path=V/'probes'/'ramps'/'camera-gate.json'
        gate=read(gate_path)
        context,=[c for c in gate['cases'] if (c['seed'],c['scenario'])==(seed,scene)]
        require(context['admitted'],'missing qualifying ramp pair')
        proof=model_pair_for(model,parent,context,gate_path)
        runs=[read(parent/f'run-{i}'/'run.json') for i in range(2)]
        metrics=lateral_score(runs,proof,rubric)
        grade=scene
    elif track=='longitudinal':
        limit={'lead_brake':240,'stop_go':240,'cut_in':200}[scene]
        proof,_=verify_longitudinal(parent,model,seed,scene,limit)
        runs=[read(parent/'run.json')]
        metrics=longitudinal_score(runs[0],proof,scene,rubric)
        grade=scene
    else:
        proof,_=lateral_pair(grouped,model,seed,scene,integrated=track.startswith('integrated'))
        require(proof['status']=='VERIFIED',f'{track} {seed} {scene}: paired evidence invalid')
        runs=[read(parent/f'run-{i}'/'run.json') for i in range(2)]
        metrics=lateral_score(runs,proof,rubric)
        grade=track
    counts=[r['actual_inference_bounds'] for r in runs]
    require(all(low==high for low,high in counts),'Uncertain inference count')
    weights={x[0]:(x[2],x[3]) for x in rubric['groups']}
    weight,n=weights[grade]
    return dict(model=model,**case,status='VERIFIED',grade=grade,points=metrics['score']*weight/(100*n),
                graph_calls=sum(low for low,_ in counts),processes=len(runs),**metrics)

def model_pair_for(model,parent,context,gate):
    from scripts.verify_sdk3_ramps import verify_model
    from bigbench.full_s_validation import STRICT
    seed,scene=context['seed'],context['scenario']
    a,b=(verify_model(parent/f'run-{i}',model,context,digest(gate)) for i in range(2))
    rows=[a[0],b[0]]
    require(all(rows[0][k]!=rows[1][k] for k in ('container_id','nonce','process_uuid')),
            'two independent registered ramp processes required')
    fa,fb=(a[1]['frames'],b[1]['frames'])
    strict=(len(fa)==len(fb) and rows[0]['outcome']==rows[1]['outcome']
            and all(all(x[k]==y[k] for k in STRICT) for x,y in zip(fa,fb)))
    return dict(runs=rows,traversal_passed=all(row['traversal_passed'] for row in rows),strict_repeat_passed=strict)

def main():
    plan=read(V/'campaign-plan.json')
    out=V/'closeout'
    out.mkdir()
    rubric_file=R/'repo/docs/evidence/sdk3-evaluation-v2-20261201/rubric.json'
    require(digest(rubric_file)=='fc3be6f45eb752b4c3594bf90e6741128b3051754d2e895f371007bf61330b85','v2 rubric changed')
    rubric=read(rubric_file)
    baseline_file=R/'repo/docs/evidence/sdk3-research-closeout-20261208/evaluations.json'
    baseline=read(baseline_file)['common_ranking']
    require(len(baseline)==11,'11 originally published large models required')
    sources=read(R/'census/inventory.json')
    rows=[]
    admitted=[]
    for model in plan['models']:
        review=[]
        for case in plan['cases']:
            try:
                row=score_case(model,case,rubric)
            except (OSError,ValueError,TypeError,KeyError,IndexError,AssertionError,subprocess.CalledProcessError) as err:
                row=dict(model=model,**case,status='UNVERIFIED',error=f'{type(err).__name__}: {err}')
            review.append(row)
        rows.extend(review)
        if len(review)==19 and all(r['status']=='VERIFIED' for r in review):
            totals=defaultdict(float)
            for row in review:
                group='ramps' if row['group']=='ramps' else 'longitudinal' if row['group']=='longitudinal' else 's_curve'
                totals[group]+=row['points']
            pin,=[row for row in sources['candidates'] if row['path'][:8]==model]
            candidate=dict(id=model,name=model,points=sum(totals.values()),sections=totals,
                           passed=sum(r['passed'] for r in review),strict_repeat_passed=sum(r['repeated'] is True for r in review),
                           conditions_available=True,verified_conditions=19,processes=sum(r['processes'] for r in review),
                           graph_calls=sum(r['graph_calls'] for r in review),checkpoint_sha256=pin['sha256'])
            require(candidate['processes']==35 and candidate['graph_calls']<=19880,'authorised v2 model budget')
            admitted.append(candidate)
    order=sorted(baseline+admitted,key=lambda item:-item['points'])
    ranking=[dict(row,rank=i) for i,row in enumerate(order,1)]
    write(out/'v2-results.json',dict(rubric_sha256=digest(rubric_file),baseline_rankings_sha256=digest(baseline_file),
                                   candidate_count=len(plan['models']),verified_candidates=len(admitted),
                                   common_ranking=ranking,cases=rows))
    with (out/'v2-ranking.csv').open('x',encoding='utf-8-sig',newline='') as f:
        fields=('rank','id','name','points','verified_conditions','passed','strict_repeat_passed','processes','graph_calls')
        cw=csv.DictWriter(f,fields,extrasaction='ignore')
        cw.writeheader()
        cw.writerows(ranking)
    write(out/'p1-admission.json',dict(candidate_ready=len(admitted)>0,
         highest_fully_verified_new_model=max(admitted,key=lambda row:row['points'])['id'] if admitted else None,
         model_processes=0,graph_calls=0))

if __name__=='__main__':
    main()
