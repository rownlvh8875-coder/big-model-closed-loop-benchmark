"""One offline post-run publication to the existing P1 branch. Does not start SDK3."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from watch import git, BRANCH
from extract import extract
from queue_s import completed, manifest, record, sha
from verify import ANALYSIS, HERE, REPO, RUNS, combine, comparison, inspect_checkpoint, need, read


def seal(target):
    files = sorted(p for p in target.rglob('*') if p.is_file() and p != target/'SHA256SUMS')
    with (target/'SHA256SUMS').open('w') as handle:
        for p in files:
            print(sha(p), p.relative_to(target), sep='  ', file=handle)
    manifest(target)


def collect(batch, target):
    exit_code = int((batch/'logs/manager.exit').read_text())
    attempts = []
    for key, item in inspect_checkpoint().items():
        slot = item['slot']
        row = item['row']
        proof = batch/'logs'/f'{slot}.json'
        claim = batch/'claims'/f'{slot}.json'
        source = batch/'runs'/row['model']/key
        entry = dict(slot=slot, id=key, automatic_retry=False)
        if proof.is_file():
            need(read(claim)['row'] == row, 'claim')
            original = completed(source)
            entry_proof = read(proof)
            need(entry_proof['manifest'] == sha(source/'SHA256SUMS')
                 and entry_proof['id'] == key and entry_proof['steps'] == original['steps']
                 and entry_proof['outcome'] == original['outcome'], 'receipt')
            run = extract(source, row, target)
            entry.update(status='VERIFIED', processes=1, calls=run['calls'], outcome=run['outcome'],
                         manifest=run['manifest_sha256'])
        elif claim.is_file():
            life = read(source/'lifecycle.json') if (source/'lifecycle.json').exists() else {}
            state = read(source/'container-state.json') if (source/'container-state.json').exists() else {}
            entry.update(status='HELD', last_model_bounds=life.get('official_model_process_bounds'),
                         last_call_bounds=life.get('official_inference_bounds'), max_processes=1,
                         max_calls=row['max_steps'], container_exit=state.get('ExitCode'))
        else:
            need(not source.exists(), 'unclaimed output')
            entry.update(status='NOT_CLAIMED', processes=0, calls=0)
        attempts.append(entry)
    count = sum(r['status'] == 'VERIFIED' for r in attempts)
    need(exit_code != 0 or (count == 3 and (batch/'logs/finished.json').is_file()), 'incomplete success')
    record(target/'attempts.json', dict(manager_exit=exit_code, attempts=attempts))
    return count


def main():
    from summary import write
    root = Path(os.environ['P1_ROOT'])
    prior = Path(os.environ['N'])
    relative = str(HERE.relative_to(REPO))
    need(relative == 'docs/evidence/sdk3-v3-p1-approved-retest-20261222'
         and BRANCH == 'evidence/sdk3-v3-p0-20261210' and git('branch','--show-current') == BRANCH
         and not git('status','--porcelain'), 'branch or tree changed')
    need((prior/'logs/publication.exit').read_text().strip() == '0', 'primary publication missing')
    base = git('rev-parse','HEAD')
    ref = 'refs/heads/'+BRANCH
    need(git('ls-remote','origin',ref).split()[0] == base, 'review head changed')
    for folder in (HERE, RUNS, ANALYSIS):
        manifest(folder)
    manifest(root, 'inputs.SHA256SUMS')
    manifest(prior, 'publication-inputs.SHA256SUMS')
    target = root/'staging/verified'
    target.mkdir()
    n = collect(root, target)
    status = combine(target)
    need(n == len(status['verified_slots']), 'unexpected results')
    record(target/'progress.json', status)
    (target/'base-commit.txt').write_text(base+'\n')
    if status['three_model_comparison'] == 'ELIGIBLE':
        need((prior/'logs/manager.exit').read_text().strip() == '0', 'unverified parent')
        record(target/'comparison.json', comparison(status))
        write(target, target)
        doc = (target/'README.md').read_text().replace('../sdk3-v3-p1-analysis-', '../../sdk3-v3-p1-analysis-')
        doc = doc.replace('../sdk3-v3-p1-runs-20261214/progress.json','progress.json')
    else:
        doc = '# v3.0 P1 합산 검증\n\n전체 주행과 독립 반복 일치 요건을 모두 충족할 때까지 세 모델 비교를 보류합니다.\n'
    doc += (f"\nMD-v3 재시험 {n}건을 포함해 {status['verified_model_processes']}건의 종료와 "
            f"{status['verified_graph_calls']:,}회 호출을 검증했습니다. "
            "최초 중단 기록과 실행 여부가 불확실한 기록은 이 합계에서 제외했습니다.\n\n"
            "[최초 기록과 승인 범위](../README.md) · [재시험 내역](attempts.json) · [합산 기록](progress.json)\n")
    (target/'README.md').write_text(doc)
    seal(target)
    shutil.copytree(target, HERE/'verified')
    seal(HERE)
    subprocess.run([sys.executable, '-B', str(HERE/'verify.py')], check=True)
    need(git('rev-parse','HEAD') == base and git('branch','--show-current') == BRANCH
         and not git('diff','--cached','--name-only'), 'repository changed')
    git('add','--',relative)
    git('diff','--cached','--check','--',relative)
    git('commit','--only','-m',f'Verify {n} approved P1 replacements and retain interruption history','--',relative)
    head = git('rev-parse','HEAD')
    need(git('rev-parse','HEAD^') == base, 'parent changed')
    git('push','origin',head+':'+ref)
    need(git('ls-remote','origin',ref).split()[0] == head, 'publication unconfirmed')
    print(head, flush=True)


if __name__ == '__main__':
    main()
