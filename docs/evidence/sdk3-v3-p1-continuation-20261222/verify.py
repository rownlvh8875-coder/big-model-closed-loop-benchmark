"""Offline verification of the 54 sealed P1 rows. No camera, inference or Git operations."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import lzma

HERE = Path(__file__).resolve().parent
FOLLOW = HERE.parent / 'sdk3-v3-p1-followup-20261214'
RUNS = HERE.parent / 'sdk3-v3-p1-runs-20261214'


def read(path):
    return json.loads(path.read_bytes())


def need(condition, message):
    if not condition:
        raise ValueError(message)


def verify():
    data = read(HERE / 'checkpoint.json')
    first, rest = (read(FOLLOW / 'logs' / f'{name}-queue.json') for name in ('s', 'aux'))
    plan = FOLLOW / 'extra/plan.json'
    need(sha256(plan.read_bytes()).hexdigest() == data['plan_sha256'], 'plan')
    cases = read(plan)['planned']
    q = first + rest
    need(len(first) == 59 and len(rest) == 64 and len(cases) == 132, 'counts')
    need(len({(r['model'], r['id']) for r in q}) == 123, 'duplicates')
    need(all((r in q) == (r['status'] == 'PENDING_RUNTIME_ADMISSION') for r in cases), 'admission')
    held = {item['slot']: item for item in data['held']}
    need(set(held) == {43,47,57} and len(data['held']) == 3, 'holds')
    for slot, item in held.items():
        need(q[slot-1]['id'] == item['id'] and item['model'] == q[slot-1]['model'] == '1365126a'
             and item['score'] is None and not item['automatic_retry'], 'held identity')
    need(held[57]['model_bounds'] == [0,1] and held[57]['budget_call_bounds'] == [0,1200]
         and held[57]['recorded_steps'] is None and held[57]['container_exit'] is None, 'unknown')
    need(data['remaining'] == [dict(slot=i, model=r['model'], id=r['id'])
                                for i,r in enumerate(q[57:], 58)], 'suffix')
    counts = Counter()
    outcomes = Counter()
    calls = Counter()
    owners = set()
    for slot,row in enumerate(q[:57], 1):
        if slot in held:
            continue
        model = row['model']
        path = RUNS / model / (row['id'] + '.json.xz')
        with lzma.open(path, 'rt') as stream:
            run = json.load(stream)
        need(run['status'] == 'VERIFIED' and run['model'] == model and run['id'] == row['id'], 'identity')
        need(run['process_uuid'] not in owners and run['container_exit'] == run['process_exit']
             == run['server_exit'] == 0, 'ownership')
        need(run['steps'] == run['calls'] == len(run['frames']) == len(run['telemetry']), 'steps')
        owners.add(run['process_uuid'])
        counts[model] += 1
        outcomes[run['outcome']] += 1
        calls[model] += run['calls']
        if slot == 56:
            need(run['manifest_sha256'] == data['slot56_manifest'] and run['calls'] == 375, 'late receipt')
    need(len(owners) == 54 and counts == data['verified'] and outcomes == data['outcomes'], 'results')
    need(sum(calls.values()) == 18039 and calls == data['calls'], 'call count')
    need(q[57] == data['first_case'] and q[57]['repeat_of'] == q[44]['id'] and
         q[57]['model'] == q[44]['model'], 'scheduled repeat')
    sample = data['sample']
    need(len(sample) == 3 and sample[0]['tensor'] == data['probe_tensor'], 'first frame')
    for i, step in enumerate(sample,1):
        need(i == step['step'] and step['tensor'] == step['input'] and abs(step['time_s']-.05*i)<1e-9, 'sample')
    print('54 verified, 18039 calls, 3 held, 66 unstarted at handoff. Checked slot 58 sample.')


if __name__ == '__main__':
    verify()
