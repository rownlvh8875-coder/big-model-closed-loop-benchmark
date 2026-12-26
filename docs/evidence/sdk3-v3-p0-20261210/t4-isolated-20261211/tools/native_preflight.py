"""Exercise the actual frozen SDK3 optics, geometry and lead actor without any model."""
from argparse import ArgumentParser
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
from statistics import median
import sys
import uuid

sys.path[:0] = ['/workspace-repo', '/p0-tools']
from scenarios import CASES, DT, SEED
from scripts import panda_sdk3_diagnostic as owner
from scripts.sdk3_four_validation_native import bootstrap
from scripts.sdk3_four_validation_trial import atomic_json, driver_info
from bigbench.recorded_official_execution import clone

OUT = Path('/out')
SCENE = 's_curve_left_right'


def lane_check(provider, lane, station):
    """Check projected edge against fresh RGB and far-asphalt negative controls."""
    import cv2
    import numpy as np
    from bigbench.curved_lane_scenarios import world_camera_pose
    from bigbench.lane_reprojection import lane_boundary_landmarks
    from scripts.metadrive_curved_lane_audit import _camera_capture_and_projection
    pose = world_camera_pose(lane, station/float(lane.length), height_m=provider.height_m)
    landmarks = lane_boundary_landmarks((lane,), pose[:2], distances_m=(8.,10.,12.,14.,16.,18.,20.,24.,28.,32.,36.))
    rgb, predicted, _ = _camera_capture_and_projection(provider, pose, landmarks, 'road')
    luma = cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY).astype(float)
    evidence=[]
    for mark in predicted:
        # On the right shoulder one control can leave the pavement. Use the
        # inside side as a pavement reference and record both shifted samples.
        u,v = mark['source_uv']
        x,y = round(u),round(v)
        if mark['paint_color']!='white' or not (90<=x<874 and 0<=y<604):
            continue
        sign = 1 if mark['side']=='left' else -1
        pavement=float(median(luma[y,x+sign*dx] for dx in range(70,91)))
        center=float(luma[y,x])
        controls=[float(luma[y,x-32]),float(luma[y,x+32])]
        evidence.append(dict(side=mark['side'],uv=[u,v],center=center,shifted=controls,
                             pavement=pavement,contrast=center-pavement,inside_control=controls[1 if sign>0 else 0]))
    matching=[m for m in evidence if m['contrast']>=25 and m['center']-m['inside_control']>=15]
    return dict(points=evidence,match_count=len(matching),passed=len(matching)>=2)


def t4(case,folder):
    from bigbench.curved_lane_scenarios import SCENARIOS
    from bigbench.full_s_validation import route_state, validate_route
    from bigbench.kinematics import AgentState
    from bigbench.native_model_campaign import NativeWorldCamera
    from bigbench.preprocess_experiment import LiveInput
    from bigbench.sdk3_sidewalk_order import ordered_sidewalks
    from scripts.sdk3_four_validation_trial import _world
    from scripts.sdk3_sidewalk_full_s import INPUT_VARIANT
    cfg = SCENARIOS[SCENE].map_config()
    for block in cfg['config'][1:]:
        block['radius'] = float(case['radius_m'])
    provider,lanes,_ = _world(SEED,SCENE,map_config=cfg)
    try:
        geometry=validate_route(lanes)
        driver=driver_info(provider)
        length=sum(l.length for l in lanes)-lanes[0].length*.12
        first=lanes[0]
        speed=case['speed_mps']
        bends=[g['shape']['radius'] for g in geometry if g['shape']['kind']=='circular']
        # This is the actual selected lane, whose radius may differ from the
        # nominal block setting by one lane width.
        radius_ok=len(bends)==2 and all(abs(r-case['radius_m'])<=3.500001 for r in bends)
        with ordered_sidewalks(provider,SCENE):
            inputs=LiveInput(NativeWorldCamera(provider),lenses(provider),INPUT_VARIANT,folder)
            for tick in (0,1):
                s=float(first.length)*.12+tick*speed*DT
                x,y=first.position(s,0.)
                pose=AgentState(tick*DT,float(x),float(y),float(first.heading_theta_at(s)),speed)
                truth=route_state(lanes,0,pose)
                if truth['intrusion_m'] != 0:
                    raise ValueError('camera center poses must be within the prescribed lane')
                frames=inputs.capture(pose)
                inputs.prepare(frames.road,frames.wide)
            optical=[lane_check(provider,lanes[i],float(lanes[i].length)*fraction)
                     for i,fraction in ((0,.12),(len(lanes)-1,.20))]
        moved=all(inputs.rows[0]['source_sha256'][r]!=inputs.rows[1]['source_sha256'][r] for r in ('road','wide'))
        passed=bool(radius_ok and moved and all(x['passed'] for x in optical) and length>0)
        return dict(passed=passed,geometry=geometry,driver=driver,required_steps=math.ceil(length/(DT*speed)),
                    ends_by_step_cap=math.ceil(length/(DT*speed))<=1200,observed_radii=bends,radius_ok=radius_ok,
                    captures=inputs.rows,alignment=optical,changed_both_cameras=moved)
    finally:
        provider.close()


def t6(case,folder):
    from bigbench.kinematics import AgentState
    from bigbench.longitudinal_world import LongitudinalScenario, LeadEvent
    from bigbench.native_longitudinal import DeterministicLeadTimeline
    from bigbench.preprocess_experiment import LiveInput
    from bigbench.sdk3_longitudinal import CorridorLeadRenderer
    from scripts.sdk3_longitudinal_campaign import open_straight_world, ORIGIN_M
    from scripts.sdk3_sidewalk_full_s import INPUT_VARIANT
    provider,lanes,geometry,_=open_straight_world(SEED)
    actor=None
    try:
        driver=driver_info(provider)
        lead_events=(LeadEvent(0.,0.),)
        if 'brake_mps2' in case:
            lead_events+=(LeadEvent(case['brake_start_s'],-float(case['brake_mps2'])),)
        scene=LongitudinalScenario(case['scene'],case['speed_mps'],case['lead_speed_mps'],case['gap_m'],
                                   lead_events,case.get('merge_at_s'))
        timeline=DeterministicLeadTimeline(scene)
        actor=CorridorLeadRenderer(provider,target_lane=lanes[0],adjacent_lane=lanes[1],origin_station_m=ORIGIN_M)
        inputs=LiveInput(actor.world_camera,lenses(provider),INPUT_VARIANT,folder)
        actor.capture_world=inputs.capture
        # Force no steering and no simulated model actions during this render-only witness.
        checkpoint=40 if scene.merge_at_s else 21 if 'brake_mps2' in case else 10
        ages=(0,checkpoint-1,checkpoint)
        evidence=[]
        for tick in range(checkpoint+1):
            t=tick*DT
            if tick in ages:
                ego=AgentState(t,t*scene.ego_speed_mps,0.,0.,scene.ego_speed_mps)
                in_lane=scene.merge_at_s is None or t>=scene.merge_at_s
                pair=actor.capture(ego,timeline.state,in_lane=in_lane)
                inputs.prepare(pair.road,pair.wide)
                evidence.append(dict(t=t,in_lane=in_lane,gap=timeline.state.station_m-ego.x,speed=timeline.state.speed_mps))
            timeline.step(t,DT)
        optical=lane_check(provider,lanes[0],ORIGIN_M)
        moved=all(len({row['source_sha256'][r] for row in inputs.rows})==len(inputs.rows) for r in ('road','wide'))
        event=True
        if scene.merge_at_s:
            event=not evidence[-2]['in_lane'] and evidence[-1]['in_lane'] and abs(evidence[-1]['gap']-case['gap_at_merge_m'])<1e-7
        elif scene.lead_speed_mps:
            event=evidence[-1]['speed'] < scene.lead_speed_mps
        else:
            event=all(row['speed']==0 for row in evidence)
        covered=min(l.length for l in lanes)-ORIGIN_M >= max(65.,case['gap_m']+case['speed_mps']*3)
        return dict(passed=moved and event and covered and optical['passed'], geometry=geometry,driver=driver,
                    event_ok=event,changed_both_cameras=moved,alignment=[optical],capture_states=evidence,
                    captures=inputs.rows,road_coverage_ok=covered,scene=asdict(scene))
    finally:
        if actor is not None:
            actor.close()
        provider.close()


def lenses(provider):
    from bigbench.optical_calibration import assert_intrinsics_match,intrinsics_from_panda_lens,reference_source
    lenses={role:intrinsics_from_panda_lens(
        provider.env.engine.sensors['bigbench_'+role].get_lens(),964,604) for role in ('road','wide')}
    for role,lens in lenses.items():
        assert_intrinsics_match(lens,reference_source(role))
    return lenses


def child(args):
    if os.getppid()!=args.owner or not Path('/tmp/.X11-unix/X99').exists() or Path('/model.onnx').exists() or Path('/cd210').exists():
        raise ValueError('owned model-free SDK3 display required')
    report=dict(model_processes=0, graph_calls=0, seed=SEED, cases=[])
    bootstrap(report)
    cases = (CASES[args.case],) if args.case else tuple(
        case for case in CASES.values() if case['track'] == args.track
    )
    for case in cases:
        folder=OUT/case['id']
        folder.mkdir()
        try:
            row=(t4 if args.track=='T4' else t6)(case,folder)
        except (ValueError,RuntimeError,TypeError,AssertionError,OSError,KeyError) as err:
            row=dict(passed=False,error=f'{type(err).__name__}: {err}')
        report['cases'].append(dict(case,**row))
        report['onnxruntime_imported']='onnxruntime' in sys.modules
        atomic_json(OUT/'report.json',report)
    return 0


if __name__=='__main__':
    parser=ArgumentParser()
    parser.add_argument('track',choices=('T4','T6'))
    parser.add_argument('--owner',type=int)
    parser.add_argument('--case', choices=tuple(CASES))
    args=parser.parse_args()
    if args.case and CASES[args.case]['track'] != args.track:
        parser.error('the selected case does not belong to this track')
    args.out=str(OUT)
    args.model_trial=False
    args.nonce=uuid.uuid4().hex
    if args.owner is not None:
        raise SystemExit(child(args))
    def command(a,parent):
        command = [sys.executable, '-I', '-S', '-B', __file__, a.track, '--owner', str(parent)]
        if a.case:
            command.extend(('--case', a.case))
        return command
    def wait(worker,server,_):
        return owner.wait_child_then_stop_server(worker,server,1700)
    raise SystemExit(clone(owner.run_with_server,owned_child_command=command,wait_child_then_stop_server=wait)(args))
