"""Score the observed official prefixes and the exploratory routes without re-running models."""
from argparse import ArgumentParser
import csv
from hashlib import sha256
import json

from pathlib import Path
import subprocess

from pilot_audit import STABLE_STEPS, MARGIN_TOLERANCE
from v2_frozen_evaluate import clamp, percentile, route_sample


def record(path, obj):
    with path.open('x') as handle:
        json.dump(obj, handle, indent=2, allow_nan=False)
        handle.write('\n')


def read(path):
    return json.loads(path.read_bytes())


def check(test, why):
    if not test:
        raise ValueError(why)


def verified_run(directory, case, model, plan):
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=directory,check=True)
    receipt = read(directory/'report.json')
    attempt = read(directory/'attempt.json')
    owner = read(directory/'native-child.json')
    state = read(directory/'container-state.json')
    run = read(directory/'run.json')
    frames = run['frames']
    check(attempt['status']=='RAW_RESULT' and owner['returncode']==state['ExitCode']==0
          and state['OOMKilled'] is False and receipt['child_finalized_before_server_stop']
          and receipt['provider_closed'] and owner['pid']==receipt['pid'] and run['process_id']==owner['pid']
          and receipt['status']=='RETURNED' and receipt['sdk_sha256']==plan['sdk_sha256']
          and 'llvmpipe' in receipt['driver']['renderer'] and len(frames)>0
          and [row['step'] for row in frames] == list(range(1,len(frames)+1))
          and run['seed']==case['seed'] and run['scenario']==case['scenario'] and run['trial_completed']
          and not run['model_test_double'] and not run['injected_session'] and not run['ground_truth_control_used']
          and run['actual_inference_bounds']==[len(frames)]*2 and len(frames)<=600,
          'unverified runtime, model identity, or incomplete raw traces')
    if model=='cd210':
        check(receipt['model_commit']==plan['cd210_pins'][0]['commit'] and receipt['camera_gate_passed']
              and receipt['model_process_bounds']==[1,1]
              and all(row['started']==row['completed']==len(frames) for row in receipt['graph_calls'].values())
              and all(doc['providers']==['CPUExecutionProvider'] and doc['ort']=='1.20.1'
                      for doc in receipt['session_creation'].values())
              and set(receipt['session_creation'])=={'vision','policy'},
              'unverified live CD210 model calls or CPU session')
    else:
        check(receipt['model_sha256']==run['model_sha256']==plan['models'][model]['sha256']
              and receipt['ort']=='1.20.1' and receipt['providers']==['CPUExecutionProvider']
              and receipt['official_model_process_bounds']==[1,1], 'unverified large CPU model')
        accept = read(directory.parents[3]/'qualified-cameras'/f"{case['key']}.json")
        inputs = read(directory/'input-rows.json')
        check(len(inputs) == len(frames)
              and {k:v for k,v in inputs[0].items() if k!='initial_recurrent_sha256'}==accept['rows'][0]
              and len(inputs[0]['initial_recurrent_sha256'])==64
              and all(c in '0123456789abcdef' for c in inputs[0]['initial_recurrent_sha256'])
              and all(receipt[k]==accept[k] for k in ('geometry','driver','intrinsics','input_variant'))
              and all(frame['new_img_sha256']==row['actual_tensor_sha256']
                      for frame,row in zip(frames,inputs,strict=True)), 'fresh camera gate and model tensor mismatch')
    return run, (directory/'container-id.txt').read_text().strip()


def scores_for_run(run, case):
    frames = run['frames']
    pilot = run['merge_pilot']
    finish = 'RAMP_COMPLETED' if case['group']=='in_ramp' else 'FULL_S_COMPLETED'
    stop = next((r for r in frames if r['route']['intrusion_m'] > 0 or r['route']['terminal_crossed']), None)
    expected = 'STEP_LIMIT' if stop is None else 'LANE_INTRUSION' if stop['route']['intrusion_m']>0 else finish
    prefix_count = stop['step'] if stop else len(frames)
    check(pilot['official_prefix']['step']==prefix_count and pilot['official_prefix']['outcome']==expected,
          'retained official prefix does not match first original stopping event')
    legacy = route_sample(dict(run, frames=frames[:prefix_count], outcome=expected, traversal_passed=expected==finish))
    check(pilot['max_intrusion_m']==max(r['route']['intrusion_m'] for r in frames), 'original intrusion maximum differs')
    stable = 0
    stable_step = None
    for r in frames:
        mainline = r['pilot']['mainline_margin_m']
        stable = stable + 1 if mainline is not None and mainline>=0 else 0
        check(stable == r['pilot']['merge_streak'], 'merged streak differs')
        if stable >= STABLE_STEPS and stable_step is None:
            stable_step = r['step']
    check(pilot['first_stable_merge_step']==stable_step, 'first stable merge step differs')
    adjustable = 0. if case['group']=='in_ramp' else MARGIN_TOLERANCE
    def ratio(frame):
        row = frame['pilot']
        return clamp((row['corridor_margin_m']+adjustable)/(row['margin_capacity_m']+adjustable))

    accepted = pilot['exploratory_traversal_passed']
    route = next((frame['route'] for frame in reversed(frames)
                  if frame['pilot']['corridor_margin_m'] + adjustable >= 0.), None)
    lengths=[lane['length_m'] for lane in run['geometry']]
    start = lengths[0]*run['initial_fraction']
    progress = 0. if route is None else clamp((sum(lengths[:route['lane_index']])+route['longitudinal_m']-start)/(sum(lengths)-start))
    alt = dict(passed=accepted, progress=1. if accepted else progress,
               margin=percentile([ratio(r) for r in frames],0.05), steps=len(frames))
    return dict(official=legacy, exploratory=alt, original_outcome=expected, pilot=pilot)


def closeout(root, output):
    plan=read(root/'trial-plan.json')
    rubric_path=Path(__file__).parent/'cd210/rubric.json'
    rubric_sha=sha256(rubric_path.read_bytes()).hexdigest()
    check(rubric_sha=='fc3be6f45eb752b4c3594bf90e6741128b3051754d2e895f371007bf61330b85','v2 rubric differs')
    rubric=read(rubric_path)['lateral']
    def score(pair, key):
        units=[row[key] for row in pair]
        passed=all(s['passed'] for s in units)
        return rubric['completion']*passed + rubric['progress']*min(s['progress'] for s in units) + rubric['lane_margin']*passed*min(s['margin'] for s in units)
    rows=[]
    for case in plan['cases']:
        for model in plan['run_order']:
            item=dict(model=model,case=case['key'],verified=False,processes_verified=0,graph_calls_verified=0)
            try:
                verified=[]
                for i in range(2):
                    result=verified_run(root/'cases'/case['key']/model/f'run-{i}',case,model,plan)
                    verified.append(result)
                    item['processes_verified']+=1
                    item['graph_calls_verified']+=len(result[0]['frames'])*(2 if model=='cd210' else 1)
                (a,id_a),(b,id_b)=verified
                check(id_a!=id_b and a['process_uuid']!=b['process_uuid'], 'two independent workers required')
                statistics=[scores_for_run(x,case) for x in (a,b)]
                item.update(verified=True,official_v2_lateral_score=score(statistics,'official'),
                            exploratory_lateral_score=score(statistics,'exploratory'),
                            official_traversal_passed=all(o['official']['passed'] for o in statistics),
                            exploratory_traversal_passed=all(o['exploratory']['passed'] for o in statistics),
                            strict_repeat_passed=a['frames']==b['frames'] and a['merge_pilot']==b['merge_pilot'],
                            proof=statistics)
            except (OSError,ValueError,TypeError,KeyError,AssertionError,subprocess.CalledProcessError) as error:
                item.update(error=f'{type(error).__name__}: {error}')
            rows.append(item)
    record(output/'pilot-scores.json',dict(protocol=plan['protocol'],rubric_sha256=rubric_sha,
                                          official_only_lateral_subset=True,results=rows))
    keys=('model','case','verified','processes_verified','graph_calls_verified','official_traversal_passed',
          'exploratory_traversal_passed','strict_repeat_passed','official_v2_lateral_score','exploratory_lateral_score')
    with (output/'pilot-scores.csv').open('x',newline='',encoding='utf-8-sig') as stream:
        writer=csv.DictWriter(stream,keys,extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    p=ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    closeout(args.root,args.output)
