"""Offline reproduction of the checkpoint and any supplemental P1 extracts."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import lzma
import shutil
import sys

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent
REPO = EVIDENCE.parents[1]
PRIOR = EVIDENCE / 'sdk3-v3-p1-continuation-20261222'
FOLLOW = EVIDENCE / 'sdk3-v3-p1-followup-20261214'
RUNS = EVIDENCE / 'sdk3-v3-p1-runs-20261214'
ANALYSIS = EVIDENCE / 'sdk3-v3-p1-analysis-20261214'
RUBRIC = EVIDENCE / 'sdk3-evaluation-roadmap-20261210/rubric-v3-draft.json'
sys.path[:0] = [str(REPO), str(FOLLOW / 'reporting'), str(ANALYSIS)]
from review import need, replay, validate


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def inspect_checkpoint():
    data = read(HERE / 'checkpoint.json')
    base = read(PRIOR / 'checkpoint.json')
    queue = [row for part in ('s', 'aux') for row in read(FOLLOW / 'logs' / (part + '-queue.json'))]
    master = FOLLOW / 'extra/plan.json'
    plan = read(master)['planned']
    need(digest(master) == data['plan_sha256'] == base['plan_sha256'], 'plan seal')
    need(all(data[k] == base[k] for k in ('image','source','sdk_sha256')), 'pins')
    need(data['original_attempts'] == base['held'] and
         [v['slot'] for v in base['held']] == [43, 47, 57], 'original history')
    need(len(queue) == len({(p['model'], p['id']) for p in queue}) == data['eligible'] == 123
         and data['planned'] == len(plan) == 132 and len(plan)-len(queue) == data['preflight_blocked'] == 9
         and all((p in queue) == (p['status'] == 'PENDING_RUNTIME_ADMISSION') for p in plan), 'plan')
    scope = read(HERE / 'scope.json')
    need(scope['max_attempts_per_slot'] == data['attempt_limit_each'] == 1 and
         scope['slots'] == [43, 47, 57] and scope['model'] == '1365126a', 'approval')
    extra = {}
    for held, item in zip(base['held'], data['replacements'], strict=True):
        row = item['row']
        need(held['slot'] == item['slot'] and row == queue[item['slot']-1] and
             row['id'] == held['id'] and row['model'] == held['model'] == scope['model']
             and row['track'] == 'T2' and row['max_steps'] == 1200, 'slot substitution')
        extra[row['id']] = item
    need(len(extra) == 3 and len(extra)+len(queue) == data['maximum_processes_with_prior_attempts'] == 126
         and sum(r['model'] == scope['model'] for r in queue)+len(extra) == data['maximum_mdv3_processes'] == 44
         and data['max_added_calls'] == sum(t['row']['max_steps'] for t in extra.values()) == 3600, 'budget')
    need(data['state'] == 'WAITING_FOR_SHARED_SDK3_LOCK' and not data['automatic_retries']
         and data['new_processes'] == data['new_calls'] == 0, 'snapshot')
    live = data['in_progress_at_snapshot']
    need(live['id'] == queue[59]['id'] and live['model'] == queue[59]['model'] == 'cd210'
         and live['calls'] == 2*live['steps'] and live['camera_gate_passed'], 'split model')
    seen = set()
    stats = {m:dict(completed=0,calls=0,outcomes=Counter()) for m in ('1365126a','c5a2b4de','cd210')}
    steps = {}
    for slot, row in enumerate(queue[:59], 1):
        if slot in scope['slots']:
            continue
        m, k = row['model'], row['id']
        with lzma.open(RUNS/m/(k+'.json.xz'), 'rt') as handle:
            run = json.load(handle)
        validate(run, row)
        need(run['process_uuid'] not in seen and run['container_exit'] == run['process_exit']
             == run['server_exit'] == 0 and run['sdk_sha256'] == data['sdk_sha256'], 'receipt')
        if m == scope['model']:
            need(run['model_sha256'] == data['mdv3_sha256'], 'model digest')
        seen.add(run['process_uuid'])
        steps[m,k] = run['steps']
        stats[m]['completed'] += 1
        stats[m]['calls'] += run['calls']
        stats[m]['outcomes'][run['outcome']] += 1
    need(steps[scope['model'], queue[56]['repeat_of']] == data['repeat_parent_steps'] == 448, 'repeat base')
    need(stats == data['completed'] and len(seen) == data['completed_processes'] == 56 and
         sum(s['calls'] for s in stats.values()) == data['completed_calls'] == 18787, 'snapshot totals')
    return extra


def combine(supplement):
    extra = inspect_checkpoint()
    current = read(RUNS / 'progress.json')
    base = replay(REPO, RUNS)
    need(base == current['results'] and sum(v['completed'] for v in base.values()) ==
         current['verified_model_processes'] and sum(v['calls'] for v in base.values()) ==
         current['verified_graph_calls'], 'primary rows')
    with TemporaryDirectory() as temp:
        work = Path(temp)
        for path in RUNS.glob('*/*.json.xz'):
            parent = work / path.parent.name
            parent.mkdir(exist_ok=True)
            shutil.copyfile(path, parent / path.name)
        added = []
        for path in sorted(supplement.glob('*/*.json.xz')):
            with lzma.open(path, 'rt') as stream:
                run = json.load(stream)
            key = run['id']
            target = work / '1365126a' / (key + '.json.xz')
            need(key in extra and path.relative_to(supplement) == target.relative_to(work)
                 and not target.exists(), 'duplicate or out-of-scope result')
            validate(run, extra[key]['row'])
            pins = read(HERE / 'checkpoint.json')
            need(run['model_sha256'] == pins['mdv3_sha256'] and run['sdk_sha256'] == pins['sdk_sha256']
                 and run['gate_sha256'] == extra[key]['prior_gate_sha256']
                 and run['container_exit'] == run['server_exit'] == run['process_exit'] == 0
                 and all(run['provenance'][field] == pins[name] for field,name in
                         [('source','source'),('image','image'),('plan','plan_sha256')]), 'retest pins')
            shutil.copyfile(path, target)
            added.append(extra[key]['slot'])
        table = replay(REPO, work)
    count = sum(v['completed'] for v in table.values())
    need(count == current['verified_model_processes'] + len(added) <= 123, 'aggregate count')
    ready = (count == 123 and len(added) == 3 and current['stage'] == 'SUFFIX_COMPLETE_THREE_HELD'
             and all(v['completed'] == 41 and len(v['repeat_checks']) == 4 and
                     all(c['status'] == 'MATCH' for c in v['repeat_checks']) for v in table.values()))
    return dict(verified_slots=sorted(added), verified_model_processes=count,
                verified_graph_calls=sum(v['calls'] for v in table.values()), results=table,
                original_attempts=read(HERE/'checkpoint.json')['original_attempts'],
                three_model_comparison='ELIGIBLE' if ready else 'WITHHELD')


def comparison(status):
    from compare import load_rubric, analyze
    need(status['three_model_comparison'] == 'ELIGIBLE', 'incomplete or failed repeats')
    return analyze(status['results'], load_rubric(RUBRIC))


if __name__ == '__main__':
    results = HERE / 'verified'
    status = combine(results)
    if (results / 'progress.json').exists():
        need(read(results / 'progress.json') == status, 'different totals')
    if status['three_model_comparison'] == 'ELIGIBLE':
        need(comparison(status) == read(results / 'comparison.json'), 'different analysis')
    else:
        need(not (results / 'comparison.json').exists(), 'premature comparison')
    print('Checkpoint verified: 56 runs, 18,787 calls. Supplemental slots:', status['verified_slots'])
    print('Combined:', status['verified_model_processes'], 'runs,', status['verified_graph_calls'],
          'calls.', status['three_model_comparison'])
