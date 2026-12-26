"""Validate the public P1 launch snapshot offline. No SDK, models or credentials."""
from hashlib import sha256
from pathlib import Path
import json
import math

here = Path(__file__).resolve().parent
root = here.parents[2]


def load(p):
    return json.loads(p.read_bytes())


def require(test, label):
    if not test:
        raise ValueError(label)


def verify():
    for line in (here/'SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ', 1)
        require(sha256((here/name).read_bytes()).hexdigest() == digest, name)
    ref = here.parent/'sdk3-v3-p1-plan-20261213'/'plan.json'
    summary = load(here/'checkpoint.json')
    require(sha256(ref.read_bytes()).hexdigest() == summary['plan_sha256'], 'plan')
    plans = load(ref)['planned']
    target = [p for p in plans if p['status']=='PENDING_RUNTIME_ADMISSION']
    queue = load(here/'inputs/s-queue.json')
    expected = [p for p in target if p['model']!='cd210' and p['track'] in ('T1','T2','T3','T4')]
    require(len(plans)==132 and len(target)==123 and len(queue)==len(expected)==59, 'counts')
    require(all(p in queue for p in expected) and len({(p['model'], p['id']) for p in queue})==59,
            'coverage')
    for i,p in enumerate(queue):
        if p['repeat_of']:
            require(any(q['id']==p['repeat_of'] and q['model']==p['model'] for q in queue[:i]), 'order')
    first = load(here/'inputs/camera.json')['first']
    require(first==summary['camera_probe']['first']==summary['model']['first'], 'first capture')
    rows = [json.loads(line) for line in (here/'first-steps.jsonl').read_text().splitlines()]
    require(len(rows)==summary['model']['confirmed_steps']>0 and summary['finished_slots']==0, 'partial')
    for i,row in enumerate(rows,1):
        f,b,bridge,x = (row[k] for k in ('frame','telemetry','bridge','input'))
        require(i==f['step']==b['step']==bridge['step']==x['step'] and
                math.isclose(f['time_s'],.05*i,rel_tol=0.,abs_tol=1e-9),'sequence')
        require(b['b6_status']=='DECODED_PINNED_LAYOUT' and f['new_img_sha256']==x['actual_tensor_sha256']
                and f['parent_model_action']==bridge['parent_model_action']
                and f['undelayed_world_action']==bridge['applied_world_action']==f['applied_world_action']
                and b['model_curvature_1pm']==-f['applied_world_action']['curvature_1pm']
                and b['model_accel_mps2']==f['applied_world_action']['acceleration_mps2'], 'telemetry')
        require(all(f['source_'+role+'_rgb_sha256']==x['source_sha256'][role]
                    and f[role+'_frame_sha256']==x['canvas_sha256'][j]
                    for j,role in enumerate(('road','wide'))),'camera hashes')
        if i==1:
            require(all(x[k]==v for k,v in first.items()),'first feed')
    print(f'P1 admission verified. {len(rows)} initial MD-v3 steps, no terminal verdict.')


if __name__=='__main__':
    verify()
