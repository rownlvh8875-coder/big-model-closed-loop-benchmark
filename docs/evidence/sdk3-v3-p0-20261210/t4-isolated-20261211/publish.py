from hashlib import sha256
from pathlib import Path
import json
import subprocess
import sys

stage = Path.cwd()
previous = Path(sys.argv[1])
target = Path(sys.argv[2])
source = previous / 'native/T4'

def verify(folder):
    subprocess.run(['sha256sum', '--quiet', '-c', 'SHA256SUMS'], cwd=folder, check=True)
    return sha256((folder / 'SHA256SUMS').read_bytes()).hexdigest()

def read(path):
    return json.loads(path.read_bytes())

initial_manifest = verify(source)
base = read(source / 'report.json')
assert not base['onnxruntime_imported'] and base['graph_calls'] == base['model_processes'] == 0
initial = {case['id']: case for case in base['cases']}
cases = []
manager_exit = int((stage / 'logs/manager.exit').read_text())
for case_id in (stage / 'cases.txt').read_text().splitlines():
    folder = stage / 'native' / case_id
    assert initial[case_id]['error'] == 'ValueError: unexpected active bin configuration for the SDK3 candidate'
    result = {'case': case_id, 'qualified': False, 'model_processes': 0, 'graph_calls': 0}
    cases.append(result)
    if not (folder / 'SHA256SUMS').is_file():
        result['status'] = 'INCOMPLETE_EVIDENCE' if folder.exists() else 'NOT_STARTED'
        continue
    result['source_manifest_sha256'] = verify(folder)
    result['launcher_exit'] = int((folder / 'launcher.exit').read_text())
    output = folder / 'report.json'
    if not output.is_file():
        result['status'] = 'NO_CAMERA_REPORT'
        continue
    report = read(output)
    assert not report['onnxruntime_imported'] and report['graph_calls'] == report['model_processes'] == 0
    assert len(report['cases']) == 1 and report['cases'][0]['id'] == case_id
    for field in ('core_sha256', 'sdk_sha256', 'load_order', 'panda_version', 'seed'):
        assert base[field] == report[field]
    case = report['cases'][0]
    result['receipt'] = case
    state_path = folder / 'docker-state.json'
    state = read(state_path) if state_path.exists() else {}
    result['docker_exit'] = state.get('ExitCode')
    result['owner_finalized_before_display_stop'] = report.get('child_finalized_before_server_stop', False)
    complete = (
        result['launcher_exit'] == result['docker_exit'] == 0
        and state['Status'] == 'exited' and not state['OOMKilled']
        and result['owner_finalized_before_display_stop']
    )
    result['status'] = 'VERIFIED' if complete else 'INCOMPLETE_EVIDENCE'
    result['qualified'] = complete and case.get('passed') is True

report = {
    'method': 'One frozen SDK3 Docker container and camera worker per previously affected T4 condition',
    'prior_shared_worker_manifest_sha256': initial_manifest,
    'manager_exit': manager_exit,
    'model_processes': 0,
    'graph_calls': 0,
    'cases': cases,
    'prior_qualified_without_repeat': ['t4-r55-v15'],
    'radius_250_unchanged': [case['id'] for case in base['cases'] if case['radius_m'] == 250],
}
(target / 'isolated-camera-results.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
