"""Open retained no-model camera manifests using the frozen probe verifiers."""
import json
from pathlib import Path
import subprocess

from scripts.run_sdk3_benchmark_case import camera_gate
from scripts.verify_sdk3_ramps import verify_probe

ROOT = Path(__file__).resolve().parent

def pair(case):
    seed, scene = case['seed'], case['scenario']
    dirs = [ROOT / 'probes' / f'{scene}-{seed}-{index}' for index in range(2)]
    for directory in dirs:
        subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=directory,check=True)
    if scene != 'in_ramp':
        return camera_gate('lateral', dirs, seed, scene)
    A, B = (verify_probe(d, seed, scene) for d in dirs)
    if not (A['cid'] != B['cid'] and A['nonce'] != B['nonce'] and A['rows']==B['rows']
            and A['context']==B['context'] and A['source']==B['source']
            and A['rate']['admitted'] and B['rate']['admitted']):
        raise ValueError('two independent matching registered ramp camera probes required')
    return dict(A['context'], rows=A['rows'])

if __name__ == '__main__':
    scope = json.loads((ROOT/'trial-plan.json').read_text())
    out = ROOT/'qualified-cameras'
    out.mkdir()
    failures = {}
    for case in scope['cases']:
        try:
            result = pair(case)
        except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as err:
            failures[case['key']] = f'{type(err).__name__}: {err}'
            continue
        (out / f"{case['key']}.json").write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    (out/'failures.json').write_text(json.dumps(failures,indent=2)+'\n')
    print(f'{len(scope["cases"])-len(failures)}/{len(scope["cases"])} camera conditions admitted')
