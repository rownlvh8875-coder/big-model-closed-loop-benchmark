"""Regression check of receipt lookup and four immutable SDK3 P1 trajectory extracts."""
from hashlib import sha256
from pathlib import Path
import json
import lzma
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / 'sdk3-v3-p1-followup-20261214'
RUNS = HERE.parent / 'sdk3-v3-p1-runs-20261214'
sys.path.insert(0, str(HERE.parents[2]))
sys.path.insert(0, str(PRIOR / 'reporting'))
sys.path.insert(0, str(HERE))
import extract
from review import need, validate


def check_paths():
    """Stop before processing evidence. No model, renderer, writes or actual subprocess."""
    root = Path('sealed-run')
    expected = [root / (name + '.json') for name in
                ('admission', 'lifecycle', 'report', 'container-state', 'native-child', 'gate')]
    seen = []

    class EndOfTest(Exception):
        pass

    def observe(path):
        if path == root / 'plan-row.json':
            raise EndOfTest
        seen.append(path)
        return {}

    with patch.object(extract, 'read', side_effect=observe), patch.object(extract.subprocess, 'run'):
        try:
            extract.extract(root, {}, Path('unused'))
        except EndOfTest:
            pass
        else:
            raise ValueError('Unexpected path through receipt loader')
    need(seen == expected, 'wrong receipt lookup')


def report():
    check_paths()
    need(sha256((HERE / 'extract.py').read_bytes()).hexdigest() ==
         (HERE / 'publisher-inputs.sha256').read_text().split()[0], 'extractor hash')
    queue = json.loads((PRIOR / 'logs/s-queue.json').read_bytes())
    records = []
    for p in queue[:4]:
        need(p['group'] == 'fixed55' and p['repeat_of'] is None, 'unexpected slot')
        path = RUNS / p['model'] / (p['id'] + '.json.xz')
        run = json.loads(lzma.decompress(path.read_bytes()))
        validate(run, p)
        rows = run['frames']
        crossings = [f for f in rows if f['route']['intrusion_m'] > 0]
        need(rows[-1]['route']['terminal_crossed'] and run['outcome'] == 'ROUTE_END', 'end gate')
        records.append(dict(model=p['model'], condition=p['id'], steps=run['steps'], graph_calls=run['calls'],
                            terminal=run['outcome'], first_intrusion_step=crossings[0]['step'] if crossings else None,
                            max_intrusion_mm=round(max(f['route']['intrusion_m'] for f in rows)*1000, 3),
                            sha256=sha256(path.read_bytes()).hexdigest()))
    return dict(kind='exploratory_v3_P1', source_commit='04a0a23b9d8c755d7156097f91c4299d861e6ca3',
                records=records, verified_processes=len(records),
                verified_graph_calls=sum(r['graph_calls'] for r in records), additional_graph_calls=0)


if __name__ == '__main__':
    print(json.dumps(report(), indent=2, allow_nan=False))
