"""Exploratory P1 closeout, callable only on the three reviewed measurement sets."""
from itertools import combinations
from random import Random
from statistics import fmean, pvariance
from pathlib import Path
import json
import math
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
EVIDENCE = ROOT/'docs/evidence'
sys.path[:0] = [str(ROOT), str(EVIDENCE/'sdk3-v3-p1-followup-20261214/reporting')]
from bigbench.sdk3_v3_score import load_rubric, section_scores
from review import REF, need, replay

DRAWS = 2000
SEED = 20261109
MODELS = tuple(REF)


def overlap(a,b):
    if a is None or b is None:
        return None
    return max(a[0],b[0]) <= min(a[1],b[1])


def interval(values):
    return dict(valid_draws=len(values),ci95=list(map(float,np.percentile(values,[2.5,97.5])))
                if len(values)==DRAWS else None)


def resample(rows,rubric):
    t2=sorted((r for r in rows if r['track']=='T2'),key=lambda r:r['id'])
    others=[r for r in rows if r['track']!='T2']
    need(len(t2)==len({r['id'] for r in t2})==12,'12 T2 records required')
    rng=Random(SEED)
    totals,stability=[],[]
    for _ in range(DRAWS):
        draw=rng.choices(t2,k=12)
        scores=section_scores(rubric,others+draw)
        section=next(s for s in scores['sections'] if s['section']=='recovery_stability')
        if section['points'] is not None:
            stability.append(section['points'])
        if scores['total'] is not None:
            totals.append(scores['total'])
    return dict(recovery=interval(stability),total=interval(totals))


def metric(row,key):
    v=row.get(key)
    if v is None or isinstance(v,str):
        return None
    if key in ('P3','R3'):
        return abs(v)
    if key=='P5':
        return abs(v-1.)
    return float(v)


def dispersion(index,key):
    common=sorted(set.intersection(*(set(x) for x in index.values())))
    vectors=[[metric(index[m][i],key) for m in index] for i in common]
    values=[v for v in vectors if None not in v]
    if len(values)<2:
        return dict(common=len(values),ratio=None,reason='insufficient shared numeric observations')
    cols=list(zip(*values))
    within=fmean(pvariance(c) for c in cols)
    between=pvariance([fmean(c) for c in cols])
    ratio=between/within if within else None
    return dict(common=len(values),within=within,between=between,ratio=ratio,
                review_weight=ratio<1 if ratio is not None else None)


def paired(index):
    names=list(index)
    wins=np.zeros((len(names),len(names)))
    records=[]
    for a,b in combinations(range(len(names)),2):
        m,n=names[a],names[b]
        for k in ('P1','S1','R1'):
            x=y=ties=0
            for key in sorted(index[m].keys() & index[n].keys()):
                u,v=metric(index[m][key],k),metric(index[n][key],k)
                if u is None or v is None:
                    continue
                x+=int(u<v)
                y+=int(v<u)
                ties+=int(u==v)
            wins[a,b]+=x+.5*ties
            wins[b,a]+=y+.5*ties
            records.append(dict(pair=[m,n],metric=k,wins=[x,y],ties=ties))
    # Finite Bradley-Terry estimates require a strongly connected directed win graph.
    reach=wins>0.
    for k in range(len(names)):
        reach |= reach[:,k,None] & reach[None,k,:]
    if not reach.all():
        return dict(pairs=records,strength=None,reason='disconnected or separated win graph')
    power=np.ones(len(names))/len(names)
    for _ in range(10000):
        update=wins.sum(axis=1)/((wins+wins.T)/(power[:,None]+power[None,:])).sum(axis=1)
        update/=update.sum()
        if max(abs(update-power))<1.e-12:
            return dict(pairs=records,strength=dict(zip(names,map(float,update))))
        power=update
    return dict(pairs=records,strength=None,reason='no convergence')


def tau_b(left,right):
    if None in left or None in right:
        return None
    pairs=list(combinations(range(len(left)),2))
    def signs(v):
        return [(v[i]>v[j])-(v[i]<v[j]) for i,j in pairs]
    a,b=signs(left),signs(right)
    den=math.sqrt(sum(v*v for v in a)*sum(v*v for v in b))
    return sum(x*y for x,y in zip(a,b))/den if den else None


def sensitivity(index,rubric):
    baseline=[section_scores(rubric,list(v.values()))['total'] for v in index.values()]
    tests={}
    for case in sorted(set.intersection(*(set(x) for x in index.values()))):
        without=[]
        for rows in index.values():
            kept=[]
            for key,row in rows.items():
                if key==case:
                    continue
                # A delay sweep uses the fixed T1 control and both injected T3 points.
                q=dict(row)
                for direction in ('left_right','right_left'):
                    if key==f't3-{direction}-200ms' and case in (
                            f't1-fixed55-{direction}', f't3-{direction}-100ms'):
                        q.pop('R5',None)
                        q.pop('R4',None)
                kept.append(q)
            without.append(section_scores(rubric,kept)['total'])
        tests[case]=tau_b(baseline,without)
    good=[v for v in tests.values() if v is not None]
    return dict(tau_b=tests,minimum=min(good) if good else None,valid=len(good))


def analyze(table,rubric):
    need(set(table)==set(MODELS),'three model inputs required')
    index={}
    cards={}
    for m in MODELS:
        item=table[m]
        v=item.get('v3',{})
        need(item['completed']==41 and item['camera_blocked']==3 and item['v2']==REF[m]
             and len(item['repeat_checks'])==4 and all(c['status']=='MATCH' for c in item['repeat_checks'])
             and v.get('status') in ('HELD_MISSING_METRIC','PARTIAL','READY'),'not eligible for comparison')
        rows=v['conditions']
        index[m]={r['id']:r for r in rows}
        need(len(rows)==len(index[m])==37,'37 primary measurements')
        need(section_scores(rubric,rows)['total']==v['total'],'score not reproducible')
        cards[m]=dict(v2=REF[m],status=v['status'],v3_total=v['total'],sections=v['sections'],
                      causes=v['causes'],bootstrap=resample(rows,rubric))
    need(len(set.intersection(*(set(x) for x in index.values())))==37,'condition mismatch')
    keys=[m['id'].split('_')[0] for s in rubric['sections'] for m in s['metrics']]
    return dict(scope='exploratory v3 P1',models=cards,draws=DRAWS,seed=SEED,
                total_interval_overlap=[dict(pair=[m,n],same_grade=overlap(cards[m]['bootstrap']['total']['ci95'],
                     cards[n]['bootstrap']['total']['ci95'])) for m,n in combinations(MODELS,2)],
                discrimination={k:dispersion(index,k) for k in keys},bradley_terry=paired(index),
                leave_one_out=sensitivity(index,rubric))


if __name__=='__main__':
    folder=EVIDENCE/'sdk3-v3-p1-runs-20261214'
    table=replay(ROOT,folder)
    report=json.loads((folder/'progress.json').read_bytes())
    need(report['stage']=='FINISHED' and report['verified_model_processes']==123 and report['results']==table,
         'final, verified P1 results required')
    rubric=load_rubric(EVIDENCE/'sdk3-evaluation-roadmap-20261210/rubric-v3-draft.json')
    print(json.dumps(analyze(table,rubric),ensure_ascii=False,indent=2,allow_nan=False))
