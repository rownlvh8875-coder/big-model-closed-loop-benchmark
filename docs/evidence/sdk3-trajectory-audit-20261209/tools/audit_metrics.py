"""Audit published v2 and derive exploratory metrics without running any models."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import csv
import json
import math
from pathlib import Path
from statistics import fmean

from bigbench.full_s_receipts import recorded_route
from bigbench.full_s_validation import route_state
from bigbench.kinematics import AgentState

GROUPS = ('fixed55', 'integrated55', 'integrated45', 'in_ramp', 'out_ramp',
          'lead_brake', 'stop_go', 'cut_in')
MODELS = {'md-v3': '1365126a', 'light-speed-2': 'ea2f516f', 'fairy-tale': '3f1a78e6',
          'light-speed': 'f22b8b34', 'cd210': 'cd210'}

def check(test, message):
    if not test:
        raise ValueError(message)

def read(path):
    return json.loads(path.read_bytes())

def byte_hash(path):
    return sha256(path.read_bytes()).hexdigest()

def find_cd210(recovery, index, *, run_json_only=False):
    expected = {row['artifact_sha256']['run.json']: row for row in index['runs']}
    accepted = {}
    for folder in sorted(recovery.glob('cd210-*')):
        for path in sorted(folder.rglob('run.json')):
            raw = path.read_bytes()
            fingerprint = sha256(raw).hexdigest()
            if fingerprint not in expected or fingerprint in accepted:
                continue
            row = expected[fingerprint]
            files = ('run.json',) if run_json_only else row['artifact_sha256']
            check(all((path.parent / name).is_file() and byte_hash(path.parent / name) == row['artifact_sha256'][name]
                      for name in files), f'CD210 bundle mismatch: {path}')
            run = json.loads(raw)
            check(run['seed'] == row['seed'] and run['scenario'] == row['scenario']
                  and run.get('outcome', run.get('termination')) == row['outcome'], f'CD210 case mismatch: {path}')
            accepted[fingerprint] = (row, run, str(path))
    check(accepted.keys() == expected.keys(), f'CD210 digests verified {len(accepted)}/{len(expected)}')
    return accepted

def fixed55_projection(xy, lanes):
    index = 0
    rows = []
    for frame in xy:
        route = route_state(lanes, index, AgentState(0, frame['world_x_m'], frame['world_y_m'], 0, 8))
        index = route['lane_index']
        rows.append(route)
    return rows

def metrics(geometry, routes):
    offsets = [route['lateral_right_m'] for route in routes]
    inside = []
    for route in routes:
        lane = geometry[route['lane_index']]
        curvature = lane['curvature_1pm']
        if abs(curvature) > 1e-6 and .4 <= route['longitudinal_m'] / lane['length_m'] <= .6:
            inside.append(-math.copysign(1., curvature) * route['lateral_right_m'])
    return dict(frames=len(routes), max_abs_offset_m=max(map(abs, offsets)),
                rms_offset_m=math.sqrt(fmean(offset * offset for offset in offsets)),
                min_edge_margin_m=min(r['lane_width_m']/2-r['half_width_m']-abs(r['lateral_right_m'])
                                      for r in routes),
                mid_bend_samples=len(inside), mean_inward_mid_bend_m=fmean(inside) if inside else None)

def terminal_ramp(model, seed, route, geometry=None):
    return dict(model=model, seed=seed, lane=route['lane_id'], lane_index=route['lane_index'],
                station_m=route['longitudinal_m'], right_m=route['lateral_right_m'],
                intrusion_m=route['intrusion_m'],
                joins_max_gap_m=(max(math.dist(a['end'], b['start']) for a, b in zip(geometry, geometry[1:]))
                                 if geometry else None),
                joins_max_heading_delta_rad=(max(abs(math.remainder(a['end_heading_rad'] - b['start_heading_rad'],
                                                                     2*math.pi))
                                                for a, b in zip(geometry, geometry[1:]))
                                            if geometry else None))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repository', type=Path)
    parser.add_argument('cd210_raw_root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--run-json-only', action='store_true',
                        help='check only the archived run.json against the public index; the other raw receipts are excluded')
    args = parser.parse_args()
    tree = args.repository / 'docs/evidence'
    closeout = tree / 'sdk3-research-closeout-20261208'
    paths = dict(comparison=tree/'sdk3-model-comparison-20261125/comparison.json',
                 cd210_index=closeout/'cd210-run-index.json', public_conditions=closeout/'condition-evidence.json',
                 rankings=closeout/'evaluations.json')
    data = {k: read(p) for k,p in paths.items()}
    comparison, conditions = data['comparison'], data['public_conditions']
    accepted = find_cd210(args.cd210_raw_root, data['cd210_index'], run_json_only=args.run_json_only)
    cd210_cases = defaultdict(list)
    lateral_rows = []
    ramp = []
    for fingerprint,(meta, run, path) in accepted.items():
        group, seed, scenario = (meta[key] for key in ('group', 'seed', 'scenario'))
        cd210_cases[group, seed, scenario].append((run,fingerprint))
        if group in GROUPS[:5]:
            frames = run['frames']
            routes = [frame['route'] for frame in frames]
            check(len(routes) == meta['steps'] and len(routes) >= 2, 'complete CD210 lateral prefix')
            lateral_rows.append(dict(model='cd210', group=group, seed=seed, scene=scenario,
                                     trace_basis='sha_verified_route_frames', source_sha256=fingerprint,
                                     frame_count=len(routes), outcome=run['outcome'],
                                     **{f'observed_{k}':v for k,v in metrics(run['geometry'],routes).items()}))
    fixed = defaultdict(dict)
    fixed_ids = ['md-v3', 'light-speed-2', 'fairy-tale', 'light-speed', 'cd210']
    for case in comparison['lateral']:
        seed, scene = case['seed'], case['scenario']
        cd210 = cd210_cases['fixed55', seed, scene]
        check(len(cd210) == 2 and cd210[0][0]['geometry'] == cd210[1][0]['geometry'], 'CD210 fixed55 geometry')
        geometry = cd210[0][0]['geometry']
        lanes = recorded_route(geometry)
        fixed[seed,scene]['cd210'] = [([f['route'] for f in run['frames']], digest, run['outcome'])
                                       for run,digest in cd210]
        for model in fixed_ids[:-1]:
            runs = case['models'][model]['runs']
            check(len(runs) == 2, 'required two published fixed55 trajectories')
            projected = []
            for report in runs:
                rows = fixed55_projection(report['frames'], lanes)
                check(len(rows)==report['steps'] and rows[-1]['lane_id']==report['last_lane']
                      and abs(rows[-1]['longitudinal_m']-report['last_station_m'])<1e-8
                      and abs(rows[-1]['intrusion_m']-report['intrusion_m'])<1e-8
                      and all(row['intrusion_m']==0 and not row['terminal_crossed'] for row in rows[:-1])
                      and ((rows[-1]['intrusion_m']>0)==(report['outcome']=='LANE_INTRUSION'))
                      and ((rows[-1]['terminal_crossed'] and rows[-1]['intrusion_m']==0)
                           ==(report['outcome']=='FULL_S_COMPLETED')), f'{model}: fixed55 endpoint reproduction')
                projected.append((rows, None, report['outcome']))
            fixed[seed,scene][model] = projected
    fixed_rows=[]
    for (seed,scene), models in sorted(fixed.items()):
        geometry=cd210_cases['fixed55',seed,scene][0][0]['geometry']
        horizon=min(len(routes)-1 for runs in models.values() for routes,_,_ in runs)
        check(horizon>0,'common prefix before terminal action')
        for model,runs in models.items():
            for index,(routes,digest,outcome) in enumerate(runs):
                fixed_rows.append(dict(model=MODELS[model],group='fixed55',seed=seed,scene=scene,run=index,
                                       trace_basis='sha_verified_route_frames' if digest else 'public_xy_projected',
                                       source_sha256=digest or byte_hash(paths['comparison']),outcome=outcome,
                                       common_prefix_steps=horizon, common_prefix_seconds=horizon*.05,
                                       common_prefix_last_lane_index=routes[horizon-1]['lane_index'],
                                       **{f'observed_{k}':v for k,v in metrics(geometry,routes).items()},
                                       **{f'common_{k}':v for k,v in metrics(geometry,routes[:horizon]).items()}))
    for model, track in comparison['ramp']['models'].items():
        for case in track['cases']:
            if case['scenario']=='in_ramp' and model in MODELS:
                rows = [r['final_route'] for r in case['runs']]
                check(all(row == rows[0] for row in rows), 'same ramp terminals across repeats')
                ramp.append(terminal_ramp(MODELS[model], case['seed'], rows[0]))
    for (group, seed, _), runs in cd210_cases.items():
        if group=='in_ramp':
            run=runs[0][0]
            check(len(runs)==2 and all(r['frames'][-1]['route']==run['frames'][-1]['route'] for r,_ in runs),
                  'consistent verified CD210 termination')
            ramp.append(terminal_ramp('cd210',seed,run['frames'][-1]['route'],run['geometry']))
    breaches = {}
    for group in GROUPS[:5]:
        rows=[r for cases in conditions.values() for r in cases if r['group']==group]
        intrusion=[r['intrusion_m']*1000 for r in rows if r['outcome']=='LANE_INTRUSION']
        breaches[group]=dict(conditions=len(rows), passed=sum(r['passed'] for r in rows),
                             first_intrusions=len(intrusion), minimum_mm=min(intrusion,default=None),
                             maximum_mm=max(intrusion,default=None),
                             at_most_1mm=sum(v<=1 for v in intrusion), at_most_10mm=sum(v<=10 for v in intrusion),
                             at_most_100mm=sum(v<=100 for v in intrusion))
    rank=data['rankings']['common_ranking']
    sections={name:[row['sections'][name] for row in rank if row['sections'][name] is not None]
              for name in ('s_curve','ramps','longitudinal')}
    output=dict(source_sha256={k:byte_hash(p) for k,p in paths.items()},
                model_processes_this_audit=0,onnx_calls_this_audit=0,
                scorecard_pass_counts=[row['passed'] for row in rank],
                scorecard_sections={group:[min(points),max(points)] for group,points in sections.items()},
                public_scope=[dict(model=model, passes={group:sum(r['passed'] for r in rows if r['group']==group)
                                                      for group in GROUPS}) for model,rows in conditions.items()],
                first_intrusion_threshold_audit=breaches, ramp_terminals=ramp,
                cd210_verified_processes=len(accepted),
                cd210_verification_scope='public_run_json_sha256' if args.run_json_only else 'all_seven_files',
                cd210_historical_calls=sum(meta['graph_calls'] for meta,run,path in accepted.values()),
                cd210_raw_paths=[Path(path).relative_to(args.cd210_raw_root).as_posix()
                                 for meta,run,path in accepted.values()],
                cd210_lateral_rows=lateral_rows,fixed55_rows=fixed_rows)
    check(len(fixed_rows)==40 and len(lateral_rows)==32 and len(ramp)==10,'expected evidence coverage')
    with (args.output/'audit.json').open('x', encoding='utf-8') as stream:
        json.dump(output,stream,indent=2,allow_nan=False)
        stream.write('\n')
    for name,rows in [('fixed55-trajectory-metrics',fixed_rows),('cd210-lateral-metrics',lateral_rows),
                      ('in-ramp-terminal-audit',ramp)]:
        with (args.output/f'{name}.csv').open('x', encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

if __name__ == '__main__':
    main()
