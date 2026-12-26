"""One owned simulator process. The model-free path has no ONNX mounts."""
from argparse import ArgumentParser
from dataclasses import asdict
from pathlib import Path
import json
import os
import sys
import uuid

sys.path[:0] = ['/workspace-repo', '/p1']
import bigbench
bigbench.__path__.insert(0, '/p1')
from native_preflight import lenses, bootstrap, owner, clone, driver_info, atomic_json

OUT = Path('/out')
LIFE = OUT / 'lifecycle.json'


def require(test, reason):
    if not test:
        raise ValueError(reason)


def row_identity(row):
    return {key: row[key] for key in ('source_sha256', 'canvas_sha256', 'actual_tensor_sha256')}


def lateral(plan):
    from bigbench.curved_lane_scenarios import SCENARIOS
    from scripts.sdk3_four_validation_trial import _world
    scene = 's_curve_' + plan.get('direction', 'left_right')
    cfg = SCENARIOS[scene].map_config()
    r = plan.get('radius_m', 45 if plan.get('group') == 'integrated45' else 55)
    for block in cfg['config'][1:]:
        block['radius'] = float(r)
    provider, lanes, terrain = _world(plan['seed'], scene, map_config=cfg)
    return provider, lanes, scene


def play(plan, probe, life, provider, lanes, scene, inner):
    from bigbench.full_s_validation import validate_route
    from bigbench.model_world_frame import SOURCE_ACTION_FRAME, WorldFramePolicyAdapter
    from bigbench.native_model_campaign import NativeWorldCamera
    from bigbench.policies import ModelObservation
    from bigbench.preprocess_experiment import LiveInput
    from bigbench.sdk3_sidewalk_order import ordered_sidewalks
    from bigbench.sdk3_v3_b6 import Recorder
    from bigbench.sdk3_v3_trial import Trial
    from scripts.sdk3_sidewalk_full_s import INPUT_VARIANT

    incoming = []
    if plan.get('pose') == 'upstream_straight_30m':
        graph = provider.env.current_map.road_network.graph
        incoming = [l for nodes in graph.values() for l in nodes.get(lanes[0].index[0], ())]
    trial = Trial(plan, lanes, Recorder(OUT), incoming=incoming)
    geometry = validate_route(lanes)
    first = asdict(trial.state)
    gate = json.loads((OUT/'gate.json').read_text())
    require('llvmpipe' in life['driver']['renderer'] and life['driver'] == gate['driver'], 'renderer drift')
    require(geometry == gate['geometry'], 'lane geometry drift')
    life.update(geometry=geometry, initial_state=first, variant=INPUT_VARIANT,
                approach_lane=str(trial.lanes[0].index), initial_station_m=trial.station)
    expected = gate['first']
    if not probe:
        require(expected is not None, 'unverified first camera')
    class AdmittedInput(LiveInput):
        def prepare(self, road, wide):
            result = super().prepare(road, wide)
            if self.count == 1:
                observed = row_identity(self.rows[0])
                life.update(first=observed)
                require(expected is None or observed == expected, 'first RGB, canvas or tensor mismatch')
                atomic_json(LIFE, life)
            return result

    with ordered_sidewalks(provider, scene):
        inputs = AdmittedInput(NativeWorldCamera(provider), lenses(provider), INPUT_VARIANT, '/tmp')
        if probe:
            pair = inputs.capture(trial.state)
            inputs.prepare(pair.road, pair.wide)
            require(pair.road.sha256 != pair.wide.sha256 and 'onnxruntime' not in sys.modules,
                    'need two distinct model-free cameras')
            return
        require(inner.output_observer is None, 'telemetry binder')
        inner.preparer = inputs
        observed = []
        inner.output_observer = lambda raw, parent: observed.append((raw, parent))
        policy = WorldFramePolicyAdapter(inner, source_action_frame=SOURCE_ACTION_FRAME)
        policy.reset()
        life.update(status='RUNNING')
        atomic_json(LIFE, life)
        with (OUT/'steps.jsonl').open('x', buffering=1) as log:
            while trial.outcome is None:
                n = trial.step
                state = trial.state
                pair = inputs.capture(state)
                require(pair.road.sha256 != pair.wide.sha256, 'distinct camera pair')
                life.update(official_inference_bounds=[n, n+1])
                atomic_json(LIFE, life)
                world = policy.step(ModelObservation(pair.road, state.speed, state.t, wide_frame=pair.wide))
                require(len(observed) == 1 and len(inner.audit_rows) == len(policy.bridge_receipts) == n+1,
                        'one validated prediction and one frame conversion per step')
                life.update(official_inference_bounds=[n+1, n+1])
                raw, parent = observed.pop()
                f = trial.observe(parent, world, raw=raw, vision_slices=inner.contract.output_slices)
                f.update(source_road_rgb_sha256=inputs.last_source_rgb_sha256['road'],
                         source_wide_rgb_sha256=inputs.last_source_rgb_sha256['wide'],
                         road_frame_sha256=pair.road.sha256, wide_frame_sha256=pair.wide.sha256,
                         **inner.audit_rows[-1])
                payload = dict(frame=f, telemetry=trial.recorder.rows[-1], input=inputs.rows[-1],
                               bridge=policy.bridge_receipts[-1])
                log.write(json.dumps(payload, separators=(',', ':'), allow_nan=False)+'\n')
                life.update(steps=trial.step, outcome=trial.outcome)
                atomic_json(LIFE, life)


def child(args):
    probe = args.mode == 'probe'
    plan = json.loads((OUT/'plan-row.json').read_text())
    life = dict(status='PREPARING', id=plan['id'], model=plan['model'], mode=args.mode, track=plan['track'],
                pid=os.getpid(), process_uuid=args.nonce, provider_closed=False,
                official_inference_bounds=[0,0], official_model_process_bounds=[0,0], steps=0)
    provider = None
    try:
        atomic_json(LIFE, life)
        require(args.owner == os.getppid() and Path('/tmp/.X11-unix/X99').exists()
                and not os.environ.get('LD_PRELOAD'), 'owned X display')
        require(plan['status']=='PENDING_RUNTIME_ADMISSION' and plan in json.loads(
                Path('/p1/plan.json').read_text())['planned'], 'not a sealed P1 slot')
        if probe:
            require(not any(Path(p).exists() for p in ('/model.onnx','/cd210','/model-deps')), 'probe isolation')
        handles = bootstrap(life)
        inner = None
        if not probe:
            from scripts.sdk3_sidewalk_full_s import open_official_policy
            name = {'1365126a':'md-v3', 'c5a2b4de':'c5a2b4de'}[plan['model']]
            inner = open_official_policy(name, Path('/model.onnx'), life, LIFE)
        provider, lanes, scene = lateral(plan)
        life['driver'] = driver_info(provider)
        play(plan, probe, life, provider, lanes, scene, inner)
        life.update(status='RETURNED')
    except BaseException as exc:
        life.update(status='FAILED', failure=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        try:
            if provider is not None:
                provider.close()
                life.update(provider_closed=True)
        finally:
            atomic_json(LIFE, life)
            atomic_json(OUT/'report.json', life)
    return 0


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('mode', choices=('probe','model'))
    parser.add_argument('nonce')
    parser.add_argument('--owner', type=int)
    args = parser.parse_args()
    args.out = str(OUT)
    args.model_trial = args.mode == 'model'
    if args.owner is not None:
        raise SystemExit(child(args))
    def command(a, parent):
        return [sys.executable, '-I', '-S', '-B', __file__, a.mode, a.nonce, '--owner', str(parent)]
    def wait(worker, server, _):
        return owner.wait_child_then_stop_server(worker, server, 8950 if args.model_trial else 550)
    raise SystemExit(clone(owner.run_with_server, owned_child_command=command, wait_child_then_stop_server=wait)(args))
