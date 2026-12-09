"""Recompute direction-specific fixed55 prefix metrics from the verified audit handoff."""

from argparse import ArgumentParser
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import fmean

from audit_metrics import MODELS, fixed55_projection, metrics, find_cd210, read, check
from bigbench.full_s_receipts import recorded_route


def trajectories(bundle):
    evidence = bundle / 'published/docs/evidence'
    comparison = read(evidence / 'sdk3-model-comparison-20261125/comparison.json')
    index = read(evidence / 'sdk3-research-closeout-20261208/cd210-run-index.json')
    verified = find_cd210(bundle / 'trajectories', index, run_json_only=True)
    cd210 = defaultdict(list)
    for meta, run, _ in verified.values():
        if meta['group'] == 'fixed55':
            cd210[meta['seed'], meta['scenario']].append(run)
    for case in comparison['lateral']:
        key = (case['seed'], case['scenario'])
        runs = cd210[key]
        check(len(runs) == 2 and runs[0]['geometry'] == runs[1]['geometry'], 'CD210 geometry')
        geometry = runs[0]['geometry']
        lanes = recorded_route(geometry)
        models = {'cd210': [([f['route'] for f in run['frames']], run['outcome']) for run in runs]}
        for model in MODELS.keys() - {'cd210'}:
            reports = case['models'][model]['runs']
            check(len(reports) == 2, 'two runs')
            models[model] = []
            for report in reports:
                routes = fixed55_projection(report['frames'], lanes)
                last = routes[-1]
                check(len(routes) == report['steps'] and last['lane_id'] == report['last_lane']
                      and abs(last['longitudinal_m'] - report['last_station_m']) < 1e-8
                      and abs(last['intrusion_m'] - report['intrusion_m']) < 1e-8,
                      f'{key} {model} endpoint differs')
                models[model].append((routes, report['outcome']))
        yield key, geometry, models


def write_csv(path, records):
    with path.open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)


def calculate(bundle, output):
    cohorts = {'all_five': tuple(MODELS), 'without_light_speed': tuple(m for m in MODELS if m != 'light-speed')}
    by_run, horizons = [], []
    for (seed, scene), geometry, models in sorted(trajectories(bundle)):
        for cohort, members in cohorts.items():
            terminal = min(len(routes) for model in members for routes, _ in models[model])
            horizon = terminal - 1
            for member in members:
                for run_index, (routes, outcome) in enumerate(models[member]):
                    if len(routes) == terminal:
                        horizons.append(dict(cohort=cohort, seed=seed, direction=scene, prefix_steps=horizon,
                                             prefix_sim_s=horizon / 20, limiting_model=MODELS[member],
                                             run=run_index, terminal_step=terminal, terminal_outcome=outcome))
                    m = metrics(geometry, routes[:horizon])
                    by_run.append(dict(cohort=cohort, seed=seed, direction=scene, model=MODELS[member],
                                       run=run_index, prefix_steps=horizon, prefix_last_lane=routes[horizon-1]['lane_index'],
                                       rms_m=m['rms_offset_m'], max_m=m['max_abs_offset_m']))
    with (bundle / 'verification/recomputed/fixed55-trajectory-metrics.csv').open(encoding='utf-8-sig') as f:
        original = {(int(r['seed']), r['scene'], r['model'], int(r['run'])): r for r in csv.DictReader(f)}
    for row in by_run:
        if row['cohort'] == 'all_five':
            old = original[row['seed'], row['direction'], row['model'], row['run']]
            check(row['prefix_steps'] == int(old['common_prefix_steps'])
                  and row['prefix_last_lane'] == int(old['common_prefix_last_lane_index'])
                  and row['rms_m'] == float(old['common_rms_offset_m'])
                  and row['max_m'] == float(old['common_max_abs_offset_m']), 'original prefix mismatch')
    groups = defaultdict(list)
    for row in by_run:
        groups[row['cohort'], row['direction'], row['model']].append(row)
    summary = [dict(cohort=cohort, direction=direction, model=model, runs=len(rows),
                    min_prefix_steps=min(r['prefix_steps'] for r in rows),
                    max_prefix_steps=max(r['prefix_steps'] for r in rows),
                    rms_mean_of_runs_m=fmean(r['rms_m'] for r in rows),
                    peak_over_runs_m=max(r['max_m'] for r in rows),
                    mean_of_run_peaks_m=fmean(r['max_m'] for r in rows))
               for (cohort, direction, model), rows in sorted(groups.items())]
    check(len(by_run) == 72 and len(summary) == 18, 'direction audit coverage')
    write_csv(output / 'fixed55-direction-summary.csv', summary)
    write_csv(output / 'fixed55-direction-runs.csv', by_run)
    write_csv(output / 'fixed55-prefix-limits.csv', horizons)


if __name__ == '__main__':
    p = ArgumentParser()
    p.add_argument('bundle', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    calculate(args.bundle, args.output)
