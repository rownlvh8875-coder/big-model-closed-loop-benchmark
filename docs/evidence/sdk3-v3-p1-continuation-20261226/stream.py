"""Publish P1 continuations from sealed records only. Never runs the simulator."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
LOG = HERE / 'logs'
BASE = Path(os.environ['F'])
RETEST = Path(os.environ['Z'])
sys.path.insert(0, str(HERE/'reporting'))
from watch import BRANCH, REPO, PUBLIC, PATH, git, now, replay, extract, digest, read, need
sys.path.insert(0, str(REPO/os.environ['U']))
from verify import combine

EXTRA = REPO/os.environ['U']
COMBINED = EXTRA/'verified'
CHECKPOINT = REPO/os.environ['J']/'checkpoint.json'
TARGETS = [PATH,os.environ['U']]
ORDER = [43,47,57]+list(range(75,124))


def state():
    if (LOG/'manager.exit').exists():
        if (LOG/'manager.exit').read_text().strip() != '0':
            return 'HELD'
        need(all((LOG/f'{phase}.exit').read_text().strip() == '0' for phase in ('replace','aux')), 'exit')
        return 'QUEUE_FINISHED_CD210_SLOT_74_HELD'
    if (LOG/'manager.boot-id').read_text().strip() != Path('/proc/sys/kernel/random/boot_id').read_text().strip():
        return 'BOOT_CHANGED'
    try:
        os.kill(int((LOG/'manager.pid').read_text()),0)
    except ProcessLookupError:
        return 'MANAGER_EXIT_UNKNOWN'
    return 'ACTIVE_WITH_CD210_SLOT_74_HELD'


def verified():
    rows=[]
    for n in ORDER:
        p=LOG/f'{n}.json'
        if not p.is_file():
            break
        try:
            r=read(p)
        except json.JSONDecodeError:
            break
        need(r['slot']==n,'order')
        rows.append(r)
    return rows


def save(path, value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False,ensure_ascii=False)+'\n')


def seal(path):
    files=sorted(p for p in path.rglob('*') if p.is_file() and p!=path/'SHA256SUMS')
    (path/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.relative_to(path)}\n' for p in files))
    subprocess.run(['sha256sum','--quiet','--strict','-c','SHA256SUMS'],cwd=path,check=True)


def publish(rows, stage):
    need(git('branch','--show-current')==BRANCH and not git('status','--porcelain'), 'repository changed')
    base=git('rev-parse','HEAD')
    ref='refs/heads/'+BRANCH
    need(git('ls-remote','origin',ref).split()[0]==base,'remote changed')
    for folder in (PUBLIC,EXTRA,CHECKPOINT.parent):
        subprocess.run(['sha256sum','--quiet','--strict','-c','SHA256SUMS'],cwd=folder,check=True)
    q=read(BASE/'logs/s-queue.json')+read(BASE/'logs/aux-queue.json')
    need(len(q)==123 and len(rows)<=52,'scope')
    COMBINED.mkdir(exist_ok=True)
    for result in rows:
        n=result['slot']
        r=q[n-1]
        is_retest=n in (43,47,57)
        target=COMBINED if is_retest else PUBLIC
        source=(RETEST if is_retest else BASE)/'runs'/r['model']/r['id']
        need(digest(source/'SHA256SUMS')==result['manifest'] and
             all(r[k]==result[k] for k in ('model','id')), 'receipt changed')
        if not (target/r['model']/(r['id']+'.json.xz')).exists():
            run=extract(source,r,target)
            need(run['steps']==result['steps'] and run['outcome']==result['outcome'],'outcome')
    table=replay(REPO,PUBLIC)
    check=read(CHECKPOINT)
    primary=sum(t['completed'] for t in table.values())
    need(primary==70+max(0,len(rows)-3),'primary count')
    summary=dict(as_of_utc=now(),stage=stage,verified_model_processes=primary,planned=132,
        preflight_blocked=9,verified_graph_calls=sum(t['calls'] for t in table.values()),
        results=table,incomplete=check['prior_attempts']+[check['interrupted']],
        combined_results='../'+EXTRA.name+'/verified/progress.json',three_model_comparison='WITHHELD')
    save(PUBLIC/'progress.json',summary)
    status=combine(COMBINED)
    need(status['verified_model_processes']==70+len(rows) and
         status['verified_slots']==ORDER[:min(len(rows),3)] and
         status['three_model_comparison']=='WITHHELD','combined state')
    if stage=='QUEUE_FINISHED_CD210_SLOT_74_HELD':
        need(len(rows)==52,'missing exit')
    save(COMBINED/'progress.json',status)
    detail=dict(as_of_utc=now(),stage=stage,verified_since_checkpoint=rows,
                remaining=ORDER[len(rows):],interrupted=check['interrupted'],automatic_retry=False)
    if stage in ('HELD','BOOT_CHANGED','MANAGER_EXIT_UNKNOWN') and detail['remaining']:
        n=detail['remaining'][0]
        row=q[n-1]
        path=(RETEST if n<60 else BASE)/'runs'/row['model']/row['id']
        life=read(path/'lifecycle.json') if (path/'lifecycle.json').is_file() else {}
        detail['first_unverified']=dict(slot=n,output_present=path.exists(),steps=life.get('steps'),
            last_bounds=life.get('official_inference_bounds'),observed_status=life.get('status'),
            model_bounds=life.get('official_model_process_bounds'),max_calls=row['max_steps']*(2 if row['model']=='cd210' else 1))
    save(COMBINED/'continuation.json',detail)
    seal(PUBLIC)
    seal(EXTRA)
    need(git('rev-parse','HEAD')==base and git('branch','--show-current')==BRANCH,'branch moved')
    git('add','--',*TARGETS)
    git('diff','--cached','--check','--',*TARGETS)
    git('commit','--only','-m',f'Verify {70+len(rows)} P1 slots with separate original and replacement records','--',*TARGETS)
    head=git('rev-parse','HEAD')
    need(git('rev-parse','HEAD^')==base,'parent')
    git('push','origin',head+':'+ref)
    need(git('ls-remote','origin',ref).split()[0]==head,'unconfirmed')
    print(now(),stage,70+len(rows),head,flush=True)


if __name__=='__main__':
    with (LOG/'publication.owner').open('x') as f:
        print(os.getpid(), now(),file=f)
    previous=0
    while True:
        stage=state()
        rows=verified()
        final=stage!='ACTIVE_WITH_CD210_SLOT_74_HELD'
        if len(rows)>previous or final:
            publish(rows,stage)
            previous=len(rows)
        if final:
            break
        time.sleep(75)
