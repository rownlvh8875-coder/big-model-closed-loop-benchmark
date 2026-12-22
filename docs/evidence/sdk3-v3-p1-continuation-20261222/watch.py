"""Publish sealed P1 results on the existing review branch without touching the default branch."""
from datetime import datetime, timezone
import os
from pathlib import Path
import json
import subprocess
import sys
import time
from extract import extract, read, digest
from review import need, replay

BASE=Path(os.environ['P1_ROOT'])
REPO=Path(os.environ['P1_REPO'])
LOGS=BASE/'logs'
BRANCH='evidence/sdk3-v3-p0-20261210'
PATH='docs/evidence/sdk3-v3-p1-runs-20261214'
PUBLIC=REPO/PATH
sys.path.insert(0,str(REPO))


def git(*args):
    # Only remote reads can be repeated. No repeated commits, pushes or inference.
    delays=(0,15,60) if args[0]=='ls-remote' else (0,)
    for attempt,delay in enumerate(delays):
        if delay:
            time.sleep(delay)
        try:
            return subprocess.check_output(['git','-C',str(REPO),*args],stderr=subprocess.DEVNULL,
                                           timeout=120,text=True).strip()
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            if attempt==len(delays)-1:
                raise


def now():
    return datetime.now(timezone.utc).isoformat()


PRIOR=BASE/'audit/prior-queue'


def ledger():
    results=[]
    for p in (PRIOR/'s-verified.jsonl',BASE/'audit/prior-log/s-verified.jsonl',BASE/'audit/prior-log2/s-verified.jsonl',LOGS/'s-verified.jsonl',LOGS/'aux-verified.jsonl'):
        if p.exists():
            results.extend(json.loads(b) for b in p.read_bytes().splitlines(keepends=True) if b.endswith(b'\n'))
    return results


def state():
    path=LOGS/'manager.exit'
    if path.is_file():
        if path.read_text().strip()!='0':
            return 'CONTINUATION_HELD'
        need(all((LOGS/(q+'.exit')).read_text().strip()=='0' for q in ('s','aux')), 'continuation exit')
        return 'SUFFIX_COMPLETE_THREE_HELD'
    if (LOGS/'manager.boot-id').read_text()!=Path('/proc/sys/kernel/random/boot_id').read_text():
        return 'BOOT_CHANGED'
    try:
        os.kill(int((LOGS/'manager.pid').read_text()),0)
    except ProcessLookupError:
        return 'MANAGER_EXIT_UNCERTAIN'
    return 'RUNNING_THREE_HELD'


def held_issues(rows,stage):
    issues=[]
    held=set()
    for name,state,n in [('first-held','first-state.json',23),('original','container-state.json',0)]:
        life=read(BASE/'audit'/name/'lifecycle.json')
        exit_state=read(BASE/'audit'/state)
        need(exit_state['ExitCode']==255 and life['official_inference_bounds']==[n,n]
             and life.get('outcome') is None and life['steps']==n,'unexpected interruption')
        held.add((life['model'],life['id']))
        issues.append(dict(model=life['model'],id=life['id'],container_exit=255,
                 lifecycle_status='INTERRUPTED_WITHOUT_TERMINAL_REPORT',recorded_steps=n,
                 last_bounds=life['official_inference_bounds'],model_bounds=life['official_model_process_bounds'],
                 score=None,automatic_retry=False))
    third=BASE/'audit/third-held'
    r=read(third/'plan-row.json')
    need((r['model'],r['id'])==('1365126a','t2-upstream_straight_30m-2-repeat')
         and (third/'container-id.txt').stat().st_size==0 and not (third/'lifecycle.json').exists(), 'uncertain start')
    held.add((r['model'],r['id']))
    issues.append(dict(model=r['model'],id=r['id'],container_exit=None,
                       lifecycle_status='ADMISSION_ONLY_EXECUTION_UNKNOWN',recorded_steps=None,
                       last_bounds=None,model_bounds=[0,1],budget_call_bounds=[0,r['max_steps']],
                       score=None,automatic_retry=False))
    need(len(held)==3 and all((r['model'],r['id']) not in held for r in rows),'held slot included')
    if stage not in ('RUNNING_THREE_HELD','SUFFIX_COMPLETE_THREE_HELD'):
        issues.extend(i for i in public_failure(rows) if (i['model'],i['id']) not in held)
    return issues


def public_failure(log):
    issues=[]
    keys={(r['model'],r['id']) for r in log}
    for path in sorted((BASE/'runs').glob('*/*/plan-row.json')):
        r=read(path)
        if (r['model'],r['id']) in keys:
            continue
        d=path.parent
        life=read(d/'lifecycle.json') if (d/'lifecycle.json').is_file() else {}
        rc=(d/'launcher.exit').read_text().strip() if (d/'launcher.exit').exists() else None
        issues.append(dict(id=r['id'],model=r['model'],launcher_exit=int(rc) if rc else None,
                          lifecycle_status=life.get('status','UNKNOWN'),last_bounds=life.get('official_inference_bounds'),
                          model_bounds=life.get('official_model_process_bounds'),
                          recorded_steps=life.get('steps'),score=None,automatic_retry=False))
    return issues


def publish(rows,stage,plan):
    need(git('branch','--show-current')==BRANCH and not git('status','--porcelain','--',PATH),
         'unexpected branch or result edits')
    parent=git('rev-parse','HEAD')
    need(git('ls-remote','origin','refs/heads/'+BRANCH).split()[0]==parent,'review head changed')
    for receipt,p in zip(rows,plan[:len(rows)],strict=True):
        need(all(receipt[k]==p[k] for k in ('model','id')),'unexpected completion order')
        out=BASE/'runs'/p['model']/p['id']
        need(digest(out/'SHA256SUMS')==receipt['manifest'],'ledger seal')
        if not (PUBLIC/p['model']/(p['id']+'.json.xz')).exists():
            run=extract(out,p,PUBLIC)
            need(run['steps']==receipt['steps'] and run['outcome']==receipt['outcome'],'completion')
    table=replay(REPO,PUBLIC)
    need(sum(r['completed'] for r in table.values())==len(rows),'public count')
    report=dict(as_of_utc=now(),stage=stage,verified_model_processes=len(rows),planned=132,preflight_blocked=9,
                verified_graph_calls=sum(r['calls'] for r in table.values()),results=table,
                incomplete=held_issues(rows,stage),three_model_comparison='WITHHELD')
    (PUBLIC/'progress.json').write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    files=sorted(p for p in PUBLIC.rglob('*') if p.is_file() and p.name!='SHA256SUMS')
    manifest=PUBLIC/'SHA256SUMS'
    manifest.write_text(''.join(f'{digest(p)}  {p.relative_to(PUBLIC)}\n' for p in files))
    subprocess.run(['sha256sum','--quiet','--strict','-c','SHA256SUMS'],cwd=PUBLIC,check=True)
    git('add','--',PATH)
    git('diff','--cached','--check','--',PATH)
    git('commit','--only','-m',f'Publish P1 evidence for {len(rows)} verified simulator runs ({stage})','--',PATH)
    sha=git('rev-parse','HEAD')
    need(git('rev-parse','HEAD^')==parent,'unexpected parent')
    git('push','origin',sha+':refs/heads/'+BRANCH)
    need(git('ls-remote','origin','refs/heads/'+BRANCH).split()[0]==sha,'unconfirmed push')
    print(now(),len(rows),stage,sha,flush=True)


def main():
    with (LOGS/'publication.owner').open('x') as f:
        print(os.getpid(),now(),file=f)
    q=read(PRIOR/'s-queue.json')+read(PRIOR/'aux-queue.json')
    need(len(q)==123 and q[42]==read(BASE/'audit/first-held/plan-row.json') and q[46]==read(BASE/'audit/original/plan-row.json'),'held slot')
    need(q[56]==read(BASE/'audit/third-held/plan-row.json'),'uncertain slot')
    plan=q[:42]+q[43:46]+q[47:56]+q[57:]
    need(len(set((r['model'],r['id']) for r in plan))==120,'duplicate planned slot')
    prior=0
    while True:
        stage=state()
        results=ledger()
        final=stage!='RUNNING_THREE_HELD'
        if len(results)>prior or final:
            need(54<=len(results)<=len(plan) and (stage!='SUFFIX_COMPLETE_THREE_HELD' or len(results)==120),'budget discrepancy')
            publish(results,stage,plan)
            prior=len(results)
        if final:
            break
        time.sleep(90)


if __name__=='__main__':
    main()
