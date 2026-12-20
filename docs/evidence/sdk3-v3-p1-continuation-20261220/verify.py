"""Offline verification of the 45 completed slots and the bounded P1 continuation."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import lzma
import re

HERE = Path(__file__).resolve().parent
FOLLOW = HERE.parent / 'sdk3-v3-p1-followup-20261214'
RUNS = HERE.parent / 'sdk3-v3-p1-runs-20261214'


def read(path):
    return json.loads(path.read_bytes())


def need(value, error):
    if not value:
        raise ValueError(error)


def verify():
    snapshot = read(HERE / 'checkpoint.json')
    plan = FOLLOW / 'extra/plan.json'
    need(sha256(plan.read_bytes()).hexdigest() == snapshot['plan_sha256'], 'plan hash')
    rows = read(plan)['planned']
    s, aux = (read(FOLLOW / 'logs' / f'{name}-queue.json') for name in ('s', 'aux'))
    order = s + aux
    need((len(rows), len(s), len(aux)) == (132, 59, 64), 'budget')
    need(len({(r['model'], r['id']) for r in order}) == 123, 'duplicate slot')
    need(all((r in order) == (r['status'] == 'PENDING_RUNTIME_ADMISSION') for r in rows), 'scope')
    need(snapshot['remaining'] == [dict(slot=i, model=r['model'], id=r['id'])
                                   for i, r in enumerate(order[47:], 48)], 'suffix')
    need(len(snapshot['remaining']) == 76 and order[47] == snapshot['next_case'], 'first unused')
    held = snapshot['held']
    need(len(held) == 2, 'hold count')
    for issue, pos, steps in zip(held, (43, 47), (23, 0), strict=True):
        row = order[pos - 1]
        need(issue['slot'] == pos and issue['model'] == row['model'] == '1365126a'
             and issue['id'] == row['id'] and issue['container_exit'] == 255
             and issue['score'] is None and not issue['automatic_retry']
             and issue['last_bounds'] == [steps, steps] and issue['recorded_steps'] == steps,
             'interruption status')
    owners = set()
    counts = {}
    calls = 0
    for row in order[:42] + order[43:46]:
        model = row['model']
        with lzma.open(RUNS / model / (row['id'] + '.json.xz'), 'rt') as stream:
            run = json.load(stream)
        need(run['id'] == row['id'] and run['model'] == model and run['status'] == 'VERIFIED', 'identity')
        need(run['process_uuid'] not in owners and run['process_exit'] == run['container_exit'] == 0, 'owner')
        owners.add(run['process_uuid'])
        need(run['steps'] == run['calls'] == len(run['frames']) == len(run['telemetry']), 'trajectory')
        counts.setdefault(model, Counter()).update([run['outcome']])
        calls += run['calls']
    need(len(owners) == snapshot['verified'] == 45 and calls == snapshot['verified_calls'] == 14665, 'totals')
    need(counts == snapshot['outcomes'], 'outcomes')
    sample = snapshot['next_sample']
    need(len(sample) == 5 and order[46]['id'] == order[47]['id']
         and order[47]['model'] == 'c5a2b4de', 'distinct model')
    for i, step in enumerate(sample, 1):
        need(step['step'] == i and abs(step['time_s'] - i * 0.05) < 1e-9, 'step')
        need(step['input_sha256'] == step['tensor_sha256']
             and re.fullmatch('[a-f0-9]{64}', step['input_sha256']), 'camera input')
    need(sample[0]['input_sha256'] == snapshot['probe_tensor_sha256'], 'probe')
    print('45 verified / 14665 calls, 2 held. 76 eligible at handoff, 5 sampled steps in slot 48.')


if __name__ == '__main__':
    verify()
