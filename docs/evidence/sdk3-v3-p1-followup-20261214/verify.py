"""Validate the frozen partition and provenance without simulator access."""
from collections import Counter
from pathlib import Path
from hashlib import sha256
import json

base=Path(__file__).resolve().parent


def read(p):
    return json.loads(p.read_bytes())


def check(t):
    if not t:
        raise ValueError('P1 evidence inconsistent')


def verify():
    for line in (base/'SHA256SUMS').read_text().splitlines():
        expected,name=line.split('  ',1)
        check(sha256((base/name).read_bytes()).hexdigest()==expected)
    plan=base/'extra/plan.json'
    check(sha256(plan.read_bytes()).hexdigest()=='8baf110f7ae1b45e6861022b4c8edd5acd7ccac9210650946d4aba33734e2c94')
    all_rows=read(plan)['planned']
    s=read(base/'logs/s-queue.json')
    aux=read(base/'logs/aux-queue.json')
    rows=s+aux
    check([len(s),len(aux),len(rows),len(all_rows)]==[59,64,123,132])
    check(len({(p['model'],p['id']) for p in rows})==123)
    for p in all_rows:
        check((p in rows)==(p['status']=='PENDING_RUNTIME_ADMISSION'))
    for i,p in enumerate(rows):
        check(p['max_steps']==1200 and p['seed']==20261109)
        key=p['repeat_of'] or p['id']
        if p['repeat_of']:
            check(dict(p,id=key,repeat_of=None) in rows[:i])
        gate=read(base/'more-gates'/(key+'.json'))
        check(gate['geometry'] and 'llvmpipe' in gate['driver']['renderer'])
        check((gate['first'] is None)==(p['track']=='T2'))
    for model in ('1365126a','c5a2b4de','cd210'):
        group=[p for p in rows if p['model']==model]
        check(len(group)==41 and sum(p['repeat_of'] is not None for p in group)==4)
        check(Counter(p['track'] for p in group if not p['repeat_of'])==
              dict(T1=6,T2=12,T3=4,T4=5,T5=2,T6=8))
    print('Verified 123 distinct eligible P1 slots, 9 held slots and 12 scheduled repeats.')


if __name__=='__main__':
    verify()
