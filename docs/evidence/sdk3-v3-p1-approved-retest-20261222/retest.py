"""One approved replacement each for three interrupted P1 slots. No retry loop."""
from pathlib import Path
import fcntl
import os
import sys
from datetime import datetime, timezone
from queue_s import (BASE, ROOT, PLAN_SHA, WEIGHTS, check, completed, gate_for, launch,
                     manifest, read, record, sha, trial_memory, available, verify_inputs)

PARENT = Path(os.environ['F'])
PRIOR = Path(os.environ['N'])
REPO = Path(os.environ['P1_REPO'])
AUDIT = PRIOR / 'audit'
ORDERS = ((43, 'first-held', 't2-upstream_straight_30m-6', 23),
          (47, 'original', 't2-first_curve_entry-2', 0),
          (57, 'third-held', 't2-upstream_straight_30m-2-repeat', None))
MODEL = '1365126a'
LOG = ROOT / 'logs'


def now():
    return datetime.now(timezone.utc).isoformat()


def contents(path):
    return {p.name: sha(p) for p in path.iterdir()}


def validate():
    check(ROOT != PARENT and ROOT == Path(__file__).resolve().parent, 'isolated output required')
    check(Path((PARENT / 'mdv3-approved-retest-20261222.txt').read_text().strip()) == ROOT, 'wrong batch')
    manifest(ROOT, 'inputs.SHA256SUMS')
    manifest(ROOT, 's-inputs.SHA256SUMS')
    manifest(PRIOR, 'publication-inputs.SHA256SUMS')
    manifest(AUDIT)
    check(sha(AUDIT / 'SHA256SUMS') == read(ROOT / 'scope.json')['audit_sha256'], 'audit drift')
    check(sha(ROOT / 'tools/plan.json') == PLAN_SHA, 'different plan')
    plan = read(ROOT / 'tools/plan.json')['planned']
    q = []
    for phase in ('s', 'aux'):
        path = phase + '-queue.json'
        original = read(AUDIT / 'prior-queue' / path)
        check(original == read(PARENT / 'logs' / path), 'original queue changed')
        q.extend(original)
    ids = {(p['model'], p['id']) for p in q}
    check(len(plan) == 132 and len(q) == len(ids) == 123 and
          all(p in plan and p['status'] == 'PENDING_RUNTIME_ADMISSION' for p in q), 'queue')
    check(sum(p['model'] == MODEL for p in q) + len(ORDERS) <= 44 and
          len(q) + len(ORDERS) <= 132, 'attempt budget')
    check({(p.parent.name, p.name) for p in (PARENT / 'runs').glob('*/*')} <= ids, 'unknown run')
    ready = []
    for number, folder, key, steps in ORDERS:
        old = AUDIT / folder
        source = PARENT / 'runs' / MODEL / key
        row = q[number - 1]
        check((row['id'], row['model'], row['track'], row['max_steps']) == (key, MODEL, 'T2', 1200)
              and row == read(old / 'plan-row.json') and contents(old) == contents(source)
              and not (source / 'report.json').exists(), 'original changed')
        check(not (REPO / os.environ['L'] / MODEL / (key + '.json.xz')).exists(), 'already published')
        if steps is None:
            check(not (old / 'lifecycle.json').exists() and (old / 'container-id.txt').stat().st_size == 0
                  and read(old / 'admission.json')['mode'] == 'model', 'unknown launch changed')
        else:
            state = 'first-state.json' if number == 43 else 'container-state.json'
            life = read(old / 'lifecycle.json')
            check(read(AUDIT / state)['ExitCode'] == 255 and life['steps'] == steps
                  and life.get('outcome') is None and life['official_model_process_bounds'] == [1, 1]
                  and life['official_inference_bounds'] == [steps, steps], 'interruption changed')
        ref = row['repeat_of'] or key
        if row['repeat_of']:
            parent = source.parent / ref
            check(read(parent / 'plan-row.json') == dict(row, id=ref, repeat_of=None)
                  and completed(parent)['steps'] == 448, 'independent reference')
        proof = ROOT / 'proofs' / ref / 'SHA256SUMS'
        check(proof.is_file() and sha(proof) == sha(PARENT / 'proofs' / ref / 'SHA256SUMS'), 'camera proof')
        gate = gate_for(row)
        check(gate == read(old / 'gate.json'), 'gate changed')
        ready.append((number, row, gate))
    return ready


def run():
    with (ROOT / 'queue.lock').open('a') as owner, (BASE / 'sdk3-benchmark.lock').open('r+') as sdk:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        ready = validate()
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        check((PRIOR / 'logs/manager.boot-id').read_text().strip() == boot, 'prior boot changed')
        check(not list((ROOT / 'claims').iterdir()) and not (ROOT / 'runs').exists(), 'prior reservation')
        record(LOG / 'queued.json', dict(time=now(), pid=os.getpid(), boot=boot,
               slots=[n for n, _, _ in ready], sdk_lock_inode=os.fstat(sdk.fileno()).st_ino))
        fcntl.flock(sdk, fcntl.LOCK_EX)
        record(LOG / 'acquired.json', dict(time=now()))
        check((PRIOR / 'logs/manager.exit').is_file() and
              (PRIOR / 'logs/manager.exit').read_text().strip().isdigit(), 'previous exit not recorded')
        for number, row, gate in ready:
            check(ready == validate() and row in verify_inputs(), 'changed admission')
            check(os.path.samestat(os.fstat(sdk.fileno()), (BASE / 'sdk3-benchmark.lock').stat()), 'lock drift')
            check(sha(Path(os.environ['P1_MDV3'])) == WEIGHTS[MODEL][1], 'weight changed')
            out = ROOT / 'runs' / MODEL / row['id']
            check(not out.exists() and available(), 'prior output or low resources')
            record(ROOT / 'claims' / f'{number}.json', dict(time=now(), row=row, memory=trial_memory()))
            launch(row, 'model', ROOT / 'tools', gate)
            result = completed(out)
            check(read(out / 'plan-row.json') == row and read(out / 'gate.json') == gate, 'wrong receipt')
            record(LOG / f'{number}.json', dict(id=row['id'], steps=result['steps'], outcome=result['outcome'],
                   manifest=sha(out / 'SHA256SUMS'), time=now()))
        record(LOG / 'finished.json', dict(time=now(), slots=[n for n, _, _ in ready]))


if __name__ == '__main__':
    if sys.argv[1:] == ['check']:
        print('Checked T2 camera and attempt records', [n for n, _, _ in validate()])
    elif sys.argv[1:] == ['queue']:
        run()
    else:
        raise SystemExit('specify check or queue')
