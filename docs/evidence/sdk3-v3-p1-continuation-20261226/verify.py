"""Offline audit of the 70-run checkpoint. No model launches or network access."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile
from hashlib import sha256

HERE=Path(__file__).resolve().parent
EVIDENCE=HERE.parent
ROOT=EVIDENCE.parents[1]
PREV=EVIDENCE/'sdk3-v3-p1-approved-retest-20261222'
PRIMARY=EVIDENCE/'sdk3-v3-p1-runs-20261214'
FOLLOW=EVIDENCE/'sdk3-v3-p1-followup-20261214'
sys.path[:0]=[str(ROOT),str(FOLLOW/'reporting')]
from review import replay,need


def read(path):
    return json.loads(path.read_bytes())


def verify():
    c=read(HERE/'checkpoint.json')
    prior=read(PREV/'checkpoint.json')
    plan=FOLLOW/'extra/plan.json'
    q=read(FOLLOW/'logs/s-queue.json')+read(FOLLOW/'logs/aux-queue.json')
    need(sha256(plan.read_bytes()).hexdigest()==c['plan_sha256']==prior['plan_sha256']
         and all(c[k]==prior[k] for k in ('source','image','sdk_sha256','mdv3_sha256')), 'pins')
    need(len(q)==len({(p['model'],p['id']) for p in q})==123 and len(read(plan)['planned'])==132
         and all(p in read(plan)['planned'] and p['status']=='PENDING_RUNTIME_ADMISSION' for p in q), 'scope')
    held=c['interrupted']
    need((held['slot'],held['model'],held['id'])==(74,q[73]['model'],q[73]['id'])==(74,'cd210','t4-r100-v8')
         and held['container_exit']==255 and held['last_bounds']==[538,538] and held['recorded_steps']*2==538
         and held['score'] is None and not held['automatic_retry'] and held['max_calls']==q[73]['max_steps']*2,'hold')
    need([dict(slot=s,**v) for s,v in zip([43,47,57],c['prior_attempts'],strict=True)]==prior['original_attempts'],
         'interruption history')
    need(c['unclaimed_replacements']==[43,47,57] and c['untouched']==list(range(75,124))
         and c['order']==[43,47,57]+list(range(75,124)), 'unexpected retry')
    first=c['checkpoint_43']
    need(first['gate_sha256']==prior['replacements'][0]['prior_gate_sha256']
         and first['match_first'] and first['calls']==first['steps']>0,'new observation')
    with TemporaryDirectory() as temp:
        folder=Path(temp)
        for i,p in enumerate(q,1):
            if i==74 or i in c['order']:
                continue
            target=folder/p['model']/(p['id']+'.json.xz')
            target.parent.mkdir(exist_ok=True)
            copyfile(PRIMARY/target.relative_to(folder),target)
        table=replay(ROOT,folder)
    count=sum(t['completed'] for t in table.values())
    need(table==c['results'] and count==c['verified_model_processes']==70
         and sum(t['calls'] for t in table.values())==c['verified_graph_calls']==28853, 'totals')
    need(count+len(c['order'])==c['maximum_verified']==122 and c['maximum_processes']==126
         and c['maximum_verified']+4==c['maximum_processes']<=132,'budget')
    print('70 verified runs, 28,853 calls. Three authorized replacements and 49 untouched slots. Slot 74 held.')


if __name__=='__main__':
    verify()
