"""Re-score the five completed SDK3 cohorts from hash-checked run records."""

import csv
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import fmean


HERE = Path(__file__).resolve().parent
PUBLISHED = Path('/workspace/sdk3-github-intake-20261125.3TUs7v/checkout/docs/evidence/sdk3-model-comparison-20261125')
BASE = Path('/workspace/sdk3-comparison-completion-20261125.JBVw6Y')
NEW = Path('/workspace/sdk3-sequential-followup-20261125.V6NuGR/phase-1-live/e0623b24')
IDS = {'fairy-tale': '3f1a78e6', 'light-speed-2': 'ea2f516f', 'light-speed': 'f22b8b34', 'md-v3': '1365126a'}
SCHEDULE = {'lead_brake': 240, 'stop_go': 240, 'cut_in': 200}


def read(path):
    return json.loads(path.read_bytes())


def manifest(path):
    return {line[66:]: line[:64] for line in path.read_text().splitlines() if line}


def sealed(path, root, hashes):
    key = path.relative_to(root).as_posix()
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    if digest != hashes[key]:
        raise ValueError(f'manifest digest mismatch at {path}')
    return json.loads(raw), digest


def clamp(x):
    return min(1., max(0., x))


def percentile(values, pct):
    ordered = sorted(values)
    return ordered[ceil(pct*len(ordered))-1]


def earlier_paths(model, group, seed, scene):
    inputs = BASE/'inputs'
    label = f'{seed}-{scene}'
    area = 'baseline' if model in ('md-v3', 'light-speed-2') else model
    if group in SCHEDULE:
        return [inputs/'longitudinal'/area/f'{label}-{model}'/'run.json']
    if group == 'fixed55':
        parent = inputs/'md-v3-full-s'/'models' if model == 'md-v3' else inputs/'fixed'/model
    elif group.endswith('_ramp'):
        parent = inputs/'ramps'/area/'models'/model
    else:
        parent = inputs/'integrated'/model
    return [parent/label/f'run-{i}'/'run.json' for i in range(2)]


def newer_paths(group, seed, scene):
    label = f'{seed}-{scene}'
    if group in SCHEDULE:
        return [NEW/'longitudinal'/'models'/f'{label}-e0623b24'/'run.json']
    tree = 'ramps' if group.endswith('_ramp') else group
    return [NEW/tree/'models'/'e0623b24'/label/f'run-{i}'/'run.json' for i in range(2)]


def earlier_cases(report, model):
    for track, group in (('lateral', 'fixed55'), ('integrated55', 'integrated55'), ('integrated45', 'integrated45')):
        for row in report[track]:
            assert row['comparable'] and row['models'][model]['status'] == 'VERIFIED'
            yield group, row['seed'], row['scenario'], row['models'][model]
    assert report['ramp']['camera_pairs_verified'] == 4
    for row in report['ramp']['models'][model]['cases']:
        yield row['scenario'], row['seed'], row['scenario'], row
    for row in report['longitudinal']:
        assert row['comparable'] and row['models'][model]['status'] == 'VERIFIED'
        yield row['scenario'], row['seed'], row['scenario'], row['models'][model]


def newer_cases(result):
    assert result['model'] == 'e0623b24' and result['comparable']
    for row in result['cases']:
        assert row['comparable']
        group = row['scenario'] if row['kind'] in ('ramps', 'longitudinal') else row['kind']
        yield group, row['seed'], row['scenario'], row['proof']


def route_sample(run):
    frames, geometry = run['frames'], run['geometry']
    passed = run['traversal_passed']
    assert type(passed) is bool and frames
    assert passed == (run['outcome'] in ('FULL_S_COMPLETED', 'RAMP_COMPLETED'))
    intruded = run['outcome'] == 'LANE_INTRUSION'
    assert all(row['route']['intrusion_m'] == 0. for row in (frames[:-1] if intruded else frames))
    safe = frames[:-1] if intruded else frames
    lengths = [g['length_m'] for g in geometry]
    start = lengths[0]*run['initial_fraction']
    length = sum(lengths)-start
    if safe:
        last = safe[-1]['route']
        distance = sum(lengths[:last['lane_index']])+last['longitudinal_m']-start
    else:
        distance = 0.
    progress = 1. if passed else clamp(distance/length)
    remaining = []
    margin_m = []
    for frame in frames:
        route = frame['route']
        available = route['lane_width_m']/2-route['half_width_m']
        margin = available-abs(route['lateral_right_m'])
        remaining.append(clamp(margin/available))
        margin_m.append(margin)
    return dict(passed=passed, intrusion=intruded, progress=progress, margin=percentile(remaining,.05),
                distance_m=max(0., min(length,distance)), min_margin_m=min(margin_m), steps=len(frames))


def lateral_score(runs, proof, rubric):
    samples = [route_sample(run) for run in runs]
    statuses = [r['outcome'] for r in runs]
    assert statuses == [r['outcome'] for r in proof['runs']]
    assert [s['steps'] for s in samples] == [r.get('steps', r.get('inference_bounds', [None])[0]) for r in proof['runs']]
    valid_pair = type(proof['strict_repeat_passed']) is bool and type(proof['traversal_passed']) is bool
    passed = all(s['passed'] for s in samples)
    assert valid_pair and passed == proof['traversal_passed']
    progress = min(s['progress'] for s in samples)
    margin = min(s['margin'] for s in samples)
    pts = rubric['lateral']
    score = pts['completion']*passed + pts['progress']*progress + pts['lane_margin']*margin*passed
    return dict(score=score, passed=passed, repeated=proof['strict_repeat_passed'], outcomes=statuses,
                critical=any(s['intrusion'] for s in samples),
                progress=progress, margin=margin, distance_m=min(s['distance_m'] for s in samples),
                min_margin_m=min(s['min_margin_m'] for s in samples))


def longitudinal_score(run, proof, group, rubric):
    assert len(run['trace']) == run['steps_completed'] == proof['steps']
    gap = run['minimum_synthetic_gap_m']
    ttc = run['minimum_ttc_s']
    assert (gap, ttc, run['termination']) == (proof['minimum_synthetic_gap_m'], proof['minimum_ttc_s'], proof['termination'])
    rows = run['trace']
    visible = [r for r in rows if r['lead_in_target_lane']]
    assert visible and gap == min(r['gap_m'] for r in visible)
    nearest = min((r['ttc_s'] for r in visible if r['ttc_s'] is not None), default=None)
    assert nearest == ttc
    jerk = percentile([abs(r['jerk_mps3']) for r in rows], .95)
    tracking = fmean(abs(r['ego_speed_mps']-r['lead_speed_mps']) for r in visible)
    passed = run['termination']=='STEP_LIMIT' and len(rows)==SCHEDULE[group] and gap>0.
    pts = rubric['longitudinal']
    score = passed * (pts['completion'] +
        pts['ttc']*(1. if ttc is None else clamp((ttc-pts['ttc_zero'])/(pts['ttc_full']-pts['ttc_zero']))) +
        pts['smoothness']*clamp((pts['jerk_zero']-jerk)/(pts['jerk_zero']-pts['jerk_full'])) +
        pts['speed_tracking']*clamp((pts['error_zero']-tracking)/(pts['error_zero']-pts['error_full'])))
    return dict(score=score,passed=passed,repeated=None,outcomes=[run['termination']],critical=gap<=0.,
                gap_m=gap,ttc_s=ttc,jerk_p95=jerk,speed_mae=tracking,steps=len(rows),
                first_stop_s=run['ego_first_stop_s'], first_restart_s=run['ego_first_restart_s'])


def score_model(checkpoint, cases, locate, root, hashes, official_sha, rubric, groups):
    results = []
    for group, seed, scene, proof in cases:
        paths = locate(group, seed, scene)
        raw = [sealed(path,root,hashes) for path in paths]
        runs = [doc for doc,_ in raw]
        assert all(run['model_sha256']==official_sha and not run['model_test_double']
                   and not run['injected_session'] and (run['seed'],run['scenario'])==(seed,scene) for run in runs)
        if group in SCHEDULE:
            metrics = longitudinal_score(runs[0],proof,group,rubric)
        else:
            metrics = lateral_score(runs,proof,rubric)
        points = metrics['score']*groups[group][0]/(100*groups[group][1])
        results.append(dict(model=checkpoint,group=group,seed=seed,scene=scene,
                            **metrics,points=points,sources=[str(path) for path in paths],
                            sha256=[digest for _,digest in raw],
                            inferences=sum(run['actual_inference_bounds'][0] for run in runs)))
    assert len(results)==19 and len({(r['group'], r['seed'], r['scene']) for r in results})==19
    assert all(sum(r['group']==group for r in results)==count for group,(_,count) in groups.items())
    return results


def main():
    rubric = read(HERE/'rubric.json')
    groups = {key:(points,count) for key,_,points,count in rubric['groups']}
    assert sum(weight for weight,_ in groups.values())==100
    assert sum(count for _,count in groups.values())==19
    assert sum(rubric['lateral'].values())==100
    assert sum(rubric['longitudinal'][key] for key in ('completion','ttc','smoothness','speed_tracking'))==100
    assert all(sum(profile[1])==100 for profile in rubric['sensitivity'])
    old_manifest = manifest(PUBLISHED/'SHA256SUMS')
    old, old_digest = sealed(PUBLISHED/'comparison.json', PUBLISHED, old_manifest)
    old_file = PUBLISHED/'inputs.SHA256SUMS'
    old_manifest_digest = sha256(old_file.read_bytes()).hexdigest()
    assert old_manifest_digest == old_manifest['inputs.SHA256SUMS']
    old_hashes = manifest(old_file)
    new_file = NEW/'SHA256SUMS'
    new_hashes = manifest(new_file)
    new, new_digest = sealed(NEW/'results.json',NEW,new_hashes)
    with (PUBLISHED/'model-inventory.csv').open(newline='') as stream:
        models = {row['checkpoint']:row for row in csv.DictReader(stream)}
    assert sha256((PUBLISHED/'model-inventory.csv').read_bytes()).hexdigest() == old_manifest['model-inventory.csv']
    metrics = []
    for name, checkpoint in IDS.items():
        assert old['model_sha256'][name] == models[checkpoint]['sha256']
        metrics.extend(score_model(checkpoint,earlier_cases(old,name),
             lambda group,seed,scene:earlier_paths(name,group,seed,scene),BASE,old_hashes,models[checkpoint]['sha256'],rubric,groups))
    metrics.extend(score_model('e0623b24',newer_cases(new),newer_paths,NEW,new_hashes,models['e0623b24']['sha256'],rubric,groups))
    evidence = dict(baseline_summary_sha256=old_digest,baseline_run_manifest_sha256=old_manifest_digest,
                    candidate_summary_sha256=new_digest,candidate_run_manifest_sha256=sha256(new_file.read_bytes()).hexdigest(),
                    candidate_source_sha=new['source'],rubric_sha256=sha256((HERE/'rubric.json').read_bytes()).hexdigest())
    assert len(metrics)==95 and sum(len(r['sources']) for r in metrics)==175
    output = dict(evidence=evidence,rubric=rubric,models=models,rows=metrics)
    with (HERE/'measurements.json').open('x') as stream:
        json.dump(output,stream,ensure_ascii=False,indent=2,allow_nan=False)
    for model in (*IDS.values(),'e0623b24'):
        rows = [row for row in metrics if row['model']==model]
        print(model,round(sum(row['points'] for row in rows),4),sum(r['passed'] for r in rows),sum(r['critical'] for r in rows),
              sum(r['inferences'] for r in rows),[round(sum(r['points'] for r in rows if r['group']==key),3) for key in groups])


if __name__ == '__main__':
    main()
