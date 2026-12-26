"""Offline review of P1 trajectory extracts. Does not initiate inference."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import lzma
import math
import sys

REF = {'1365126a':dict(name='MD-v3',points=50.412867945578604,rank=12),
       'c5a2b4de':dict(name='c5a2b4de',points=59.56458934294716,rank=5),
       'cd210':dict(name='CD210',points=68.54,rank=None,category='small_reference')}


def need(t,why):
    if not t:
        raise ValueError(why)


def verify_step(d,i):
    b,f,x,h=d['telemetry'],d['frame'],d['input'],d['bridge']
    need(f['step']==b['step']==x['step']==h['step']==i and abs(f['time_s']-.05*i)<1e-9,'time')
    need(b['b6_status']=='DECODED_PINNED_LAYOUT' and x['actual_tensor_sha256']==f['new_img_sha256']
         and h['parent_model_action']['curvature_1pm']==b['model_curvature_1pm']
         and h['applied_world_action']['curvature_1pm']==-b['model_curvature_1pm']
         and h['applied_world_action']['acceleration_mps2']==b['model_accel_mps2'],'feed or action drift')
    for j,role in enumerate(('road','wide')):
        need(f['source_'+role+'_rgb_sha256']==x['source_sha256'][role] and
             f[role+'_frame_sha256']==x['canvas_sha256'][j], 'camera binding')
    if 'route' in f:
        need(f['parent_model_action']==h['parent_model_action'] and
             f['undelayed_world_action']==h['applied_world_action'],'bridge drift')
    else:
        need(f['raw_model_accel_mps2']==b['model_accel_mps2'] and f['applied_curvature_1pm']==0.,
             'longitudinal control')


def validate(run,p):
    from bigbench.sdk3_v3_score import _camera_sequence
    need(run['status']=='VERIFIED' and p['status']=='PENDING_RUNTIME_ADMISSION'
         and all(run[k]==p[k] for k in ('id','track','model')),'scope')
    frames=run.get('frames',run.get('trace'))
    need(1<=run['steps']==len(frames)==len(run['telemetry'])<=1200 and
         run['calls']==run['steps']*(2 if p['model']=='cd210' else 1),'counts')
    _camera_sequence(run)
    for i,(f,t) in enumerate(zip(frames,run['telemetry'],strict=True),1):
        need(t['step']==i and t['b6_status']=='DECODED_PINNED_LAYOUT','B6')
        if p['track']=='T6':
            need(f['raw_model_accel_mps2']==t['model_accel_mps2'] and f['applied_curvature_1pm']==0.,
                 'T6 channel')
            need((f['gap_m'] is None)==(not f['lead_in_target_lane']),'T6 visibility')
        else:
            shift=p.get('injected_delay_ms',0)//50
            target=-run['telemetry'][i-1-shift]['model_curvature_1pm'] if i>shift else 0.
            need(t['model_curvature_1pm']==f['parent_model_action']['curvature_1pm']
                 and f['applied_world_action']['curvature_1pm']==target
                 and t['model_accel_mps2']==f['applied_world_action']['acceleration_mps2'],'delay')
            r=f['route']
            need(abs(r['intrusion_m']-max(0.,abs(r['lateral_right_m'])+.90-r['lane_width_m']/2))<1e-9,'truth')


def replay(root,output):
    from bigbench.sdk3_v3_score import check_repeats, evaluate
    evidence=root/'docs/evidence'
    plan=json.loads((evidence/'sdk3-v3-p1-plan-20261213/plan.json').read_bytes())['planned']
    rubric=evidence/'sdk3-evaluation-roadmap-20261210/rubric-v3-draft.json'
    table={}
    owners=set()
    for model in REF:
        rows=[p for p in plan if p['model']==model]
        runs={}
        for p in rows:
            path=output/model/(p['id']+'.json.xz')
            if not path.exists():
                continue
            with lzma.open(path,'rt') as f:
                run=json.load(f)
            validate(run,p)
            need(run['process_uuid'] not in owners,'process duplicated')
            owners.add(run['process_uuid'])
            runs[p['id']]=run
        checks=check_repeats(rows,runs)
        res=dict(v2=REF[model],completed=len(runs),eligible=41,camera_blocked=3,repeat_checks=checks,
                 steps=sum(r['steps'] for r in runs.values()),calls=sum(r['calls'] for r in runs.values()),
                 outcomes=dict(Counter(r['outcome'] for r in runs.values())))
        if len(runs)==41:
            res['v3']=evaluate(rows,runs,rubric)
        table[model]=res
    return table


if __name__=='__main__':
    root=Path.cwd()
    sys.path.insert(0,str(root))
    folder=root/'docs/evidence/sdk3-v3-p1-runs-20261214'
    print(json.dumps(replay(root,folder),ensure_ascii=False,indent=2,allow_nan=False))
