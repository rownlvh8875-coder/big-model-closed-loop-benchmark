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
    return subprocess.check_output(['git','-C',str(REPO),*args],stderr=subprocess.DEVNULL,
                                   timeout=120,text=True).strip()


def now():
    return datetime.now(timezone.utc).isoformat()


def ledger():
    results=[]
    for name in ('s','aux'):
        p=LOGS/(name+'-verified.jsonl')
        if p.exists():
            results.extend(json.loads(b) for b in p.read_bytes().splitlines(keepends=True) if b.endswith(b'\n'))
    return results


def state():
    for q in ('s','aux'):
        p=LOGS/(q+'.exit')
        if p.exists():
            if p.read_text().strip()!='0':
                return q+'_HELD'
        else:
            pid=int((LOGS/(q+'.pid')).read_text())
            try:
                os.kill(pid,0)
            except ProcessLookupError:
                return q+'_EXIT_UNCERTAIN'
            return 'RUNNING'
    return 'FINISHED'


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
    for receipt,p in zip(rows,plan):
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
                incomplete=[] if stage in ('RUNNING','FINISHED') else public_failure(rows))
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
    plan=read(LOGS/'s-queue.json')+read(LOGS/'aux-queue.json')
    prior=0
    while True:
        stage=state()
        results=ledger()
        final=stage!='RUNNING'
        if len(results)>prior or final:
            need(len(results)<=len(plan) and (stage!='FINISHED' or len(results)==123),'budget discrepancy')
            publish(results,stage,plan)
            prior=len(results)
        if final:
            break
        time.sleep(90)


if __name__=='__main__':
    main()
