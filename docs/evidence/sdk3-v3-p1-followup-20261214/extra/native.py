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


from contextlib import nullcontext
from hashlib import sha256
import gzip
import math


def world(p):
    if p['track']=='T6':
        from scripts.sdk3_longitudinal_campaign import open_straight_world
        provider,lanes,geometry,_ = open_straight_world(p['seed'])
        return provider, lanes, geometry
    if p['track']=='T5':
        from bigbench.curved_lane_scenarios import SCENARIOS
        from bigbench.metadrive_camera import NativeMetaDriveProvider
        from bigbench.sdk3_native_ramp import registered_lanes, describe
        from bigbench.sdk3_terrain_priority import install_rgb_terrain_priority
        from metadrive.constants import CameraTagStateKey, Semantics
        scene=p['scenario']
        provider=NativeMetaDriveProvider(seed=p['seed'],map_config=SCENARIOS[scene].map_config())
        try:
            lanes=registered_lanes(provider.env.current_map,scene)
            install_rgb_terrain_priority(provider.env.engine,terrain_label=Semantics.TERRAIN.label,
                                         tag_key=CameraTagStateKey.RGB)
            return provider, lanes, describe(lanes,scene)
        except BaseException:
            provider.close()
            raise
    from bigbench.full_s_validation import validate_route
    provider, lanes, _ = lateral(p)
    return provider, lanes, validate_route(lanes)


def open_driver(p, life):
    if p['model']!='cd210':
        from scripts.sdk3_sidewalk_full_s import open_official_policy
        name={'1365126a':'md-v3','c5a2b4de':'c5a2b4de'}[p['model']]
        return open_official_policy(name,Path('/model.onnx'),life,LIFE)
    from scripts.sdk3_sidewalk_full_s import local_memory
    from session_check import initialize,PINS
    from cd210_contract import official,vetted_slices,ACTION_TIMES,COMMIT
    life['sessions']={}
    def mark(name,stage):
        life['sessions'][name]=stage
        if name=='vision':
            life['official_model_process_bounds']=[1,1] if stage['stage']=='OPEN' else [0,int(stage['memory']['admitted'])]
        atomic_json(LIFE,life)
    sessions=initialize(local_memory,mark)
    meta={k:vetted_slices(k,s.get_modelmeta().custom_metadata_map['output_slices'])
          for k,s in zip(('vision','policy'),sessions,strict=True)}
    for head, key, limits in [('vision','lane_lines',[117,645,None]),('vision','road_edges',[653,917,None]),
                              ('policy','plan',[0,990,None])]:
        require(meta[head][key]==limits, 'CD210 B6 slice drift')
    life.update(model_sha256=sha256(json.dumps(PINS,sort_keys=True).encode()).hexdigest(),pins=PINS,
                model_commit=COMMIT, action_times_s=ACTION_TIMES,metadata=meta, ort='1.20.1',
                providers=['CPUExecutionProvider'], policy_created=True, completed_graphs=0)
    atomic_json(LIFE,life)
    return sessions,official()


class OutputSink:
    """Keep the raw arrays in memory only through the one-way B6 observation."""
    def write(self,payload):
        return len(payload)

    def flush(self):
        pass


def bind(driver,inputs,prelude,history,gate,life):
    from bigbench.model_world_frame import WorldFramePolicyAdapter,SOURCE_ACTION_FRAME
    if life['model']=='cd210':
        import numpy as np
        from cd210_contract import Feedback,GRAPH_WIDTHS
        sessions, api = driver
        raw={}
        def arm(rows):
            require(rows==gate['history'] and life['completed_graphs']==0,'CD210 history mismatch')
            life['camera_gate_passed']=True
            atomic_json(LIFE,life)
        def call(name,session,feed):
            n=life['completed_graphs']
            require(life.get('camera_gate_passed') and n<2400 and name==('vision','policy')[n%2],
                    'unadmitted or duplicate call')
            life['official_inference_bounds']=[n,n+1]
            atomic_json(LIFE,life)
            value,=session.run(['outputs'],feed)
            life.update(official_inference_bounds=[n+1,n+1],completed_graphs=n+1)
            atomic_json(LIFE,life)
            require(value.dtype==np.float16 and value.shape==(1,GRAPH_WIDTHS[name]) and np.isfinite(value).all(),
                    'invalid CD210 graph output')
            raw[name]=value.copy()
            return value
        inner=Feedback(sessions,api,inputs,prelude,history,gate['history'],life['model_sha256'],arm,call,OutputSink())
        def snapshot():
            require(set(raw)=={'vision','policy'},'missing graph')
            return dict(raw=raw.pop('vision'),plan=raw.pop('policy'),vision_slices={'lane_lines':(117,645),
                        'road_edges':(653,917)},plan_slices={'plan':(0,990)})
    else:
        inner=driver
        captured=[]
        inner.preparer=inputs
        inner.output_observer=lambda raw, action: captured.append(raw)
        def snapshot():
            require(len(captured)==1,'graph observer')
            return dict(raw=captured.pop(),vision_slices=inner.contract.output_slices)
    policy=WorldFramePolicyAdapter(inner,source_action_frame=SOURCE_ACTION_FRAME)
    policy.reset()
    return policy,snapshot


class Straight:
    def __init__(self, p, lanes, recorder):
        from bigbench.kinematics import AgentState
        from bigbench.longitudinal_world import LeadEvent,LongitudinalScenario
        from bigbench.native_longitudinal import DeterministicLeadTimeline
        from scripts.sdk3_longitudinal_campaign import ORIGIN_M
        events=(LeadEvent(0.,0.),)
        if 'brake_mps2' in p:
            events+=(LeadEvent(p['brake_start_s'],-float(p['brake_mps2'])),)
        self.scene=LongitudinalScenario(p['scene'],p['speed_mps'],p['lead_speed_mps'],p['gap_m'],
                                       events,p.get('merge_at_s'))
        self.lead=DeterministicLeadTimeline(self.scene)
        self.state=AgentState(0.,0.,0.,0.,p['speed_mps'])
        self.origin=ORIGIN_M
        self.lanes=lanes
        self.recorder=recorder
        self.step=0
        self.outcome=None
        self.previous=0.

    def visible(self):
        return self.scene.merge_at_s is None or self.state.t>=self.scene.merge_at_s

    def observe(self,parent,world,**raw):
        from bigbench.kinematics import ModelAction,step_ideal
        from bigbench.sdk3_v3_b6 import EgoPose,truth_lanes,record_plan_center
        self.step+=1
        station=self.origin+self.state.x
        lane=self.lanes[0]
        pose=EgoPose(*map(float,lane.position(station,0.)),float(lane.heading_theta_at(station)))
        b=self.recorder.capture(self.step,curvature=parent.curvature_1pm,accel=parent.acceleration_mps2,
                                truth=truth_lanes([lane],0,station,pose),**raw)
        record_plan_center(b,[lane],0,station,pose)
        a=world.acceleration_mps2
        visible=self.visible()
        lead=self.lead.step(self.state.t,.05)
        nxt=step_ideal(self.state,ModelAction(0.,a),.05)
        gap=lead.station_m-nxt.x if visible else None
        closing=nxt.speed-lead.speed_mps
        f=dict(step=self.step,time_s=nxt.t,ego_station_m=nxt.x,ego_speed_mps=nxt.speed,
               lead_station_m=lead.station_m,lead_speed_mps=lead.speed_mps,lead_in_target_lane=visible,
               gap_m=gap,ttc_s=max(0.,gap)/closing if gap is not None and closing>1e-9 else None,
               raw_model_accel_mps2=a,jerk_mps3=(a-self.previous)/.05,applied_curvature_1pm=0.)
        self.state,self.previous=nxt,a
        if gap is not None and gap<=0.:
            self.outcome='LEAD_GAP_NONPOSITIVE'
        elif nxt.x+self.origin>=lane.length:
            self.outcome='ROUTE_END'
        elif self.step==1200:
            self.outcome='TIME_LIMIT'
        return f


class Ramp:
    def __init__(self,p,provider,lanes,recorder):
        from bigbench.sdk3_native_ramp import camera_pose,START_FRACTION
        from pilot_audit import PilotAudit
        self.lanes=lanes
        self.station=float(lanes[0].length)*START_FRACTION
        self.state=camera_pose(lanes[0],START_FRACTION)
        self.recorder=recorder
        self.index=self.step=0
        self.outcome=None
        self.adjacent=None
        if p['scenario']=='in_ramp':
            a,b,j=lanes[-1].index
            self.adjacent=provider.env.current_map.road_network.graph[a][b][j-1]
            require('BROKEN' in str(lanes[-1].line_types[0]) and 'BROKEN' in str(self.adjacent.line_types[1]),
                    'shared dashed boundary')
        self.audit=PilotAudit(lanes,self.adjacent)

    def observe(self,parent,world,**raw):
        from bigbench.kinematics import step_ideal
        from bigbench.full_s_validation import route_state
        from bigbench.sdk3_v3_b6 import EgoPose,truth_lanes,record_plan_center,termination
        self.step+=1
        pose=EgoPose(self.state.x,self.state.y,self.state.heading)
        b=self.recorder.capture(self.step,curvature=parent.curvature_1pm,accel=parent.acceleration_mps2,
                                truth=truth_lanes(self.lanes,self.index,self.station,pose),**raw)
        record_plan_center(b,self.lanes,self.index,self.station,pose)
        self.state=step_ideal(self.state,world,.05,speed_override=8.)
        t=route_state(self.lanes,self.index,self.state)
        self.index,self.station=t['lane_index'],t['longitudinal_m']
        pilot=self.audit.observe(t,self.state,self.step,'RAMP_COMPLETED')
        width=pilot['corridor_width_m']
        offset=t['lateral_right_m']+(width-t['lane_width_m'])/2
        self.outcome=termination(self.step,route_end=t['terminal_crossed'],lane_width_m=width,
                                 signed_center_offset_m=offset)
        if self.adjacent is not None and self.audit.status in ('OUTER_EDGE_INTRUSION','BEFORE_MERGE_INTRUSION'):
            self.outcome=self.audit.status
        return dict(step=self.step,time_s=self.state.t,world_x_m=self.state.x,world_y_m=self.state.y,
                    heading_rad=self.state.heading,speed_mps=self.state.speed,route=t,pilot=pilot,
                    parent_model_action=asdict(parent),undelayed_world_action=asdict(world),
                    applied_world_action=asdict(world))


def acquire(trial, inputs, actor, tick, p):
    from bigbench.kinematics import AgentState
    from bigbench.native_longitudinal import LeadState
    from bigbench.sdk3_v3_trial import upstream_straight
    state=trial.state
    if actor is not None:
        actor.capture_world=inputs.capture
        lead=trial.lead.state
        if tick<0:
            state=AgentState(tick*.05,tick*.05*state.speed,0.,0.,state.speed)
            lead=LeadState(lead.station_m+tick*.05*lead.speed_mps,lead.speed_mps)
        return actor.capture(state,lead,in_lane=trial.visible()), dict(ego=asdict(state),lead=asdict(lead),
                                                                     lead_in_target_lane=trial.visible())
    if tick<0:
        lane=trial.lanes[0]
        s=trial.station+tick*.05*state.speed
        if s<0:
            lane=upstream_straight(lane,trial.prelude_lanes)
            s+=float(lane.length)
        require(0<=s<=lane.length,'no prehistory outside native lanes')
        perturbation=p.get('perturbation',{})
        x,y=lane.position(s,perturbation.get('initial_offset_m',0.))
        heading=float(lane.heading_theta_at(s))+math.radians(perturbation.get('initial_heading_deg',0.))
        state=AgentState(tick*.05,float(x),float(y),heading,state.speed)
    return inputs.capture(state),asdict(state)


def play(p,probe,life,provider,lanes,geometry,driver,actor):
    from bigbench.kinematics import ModelAction
    from bigbench.native_model_campaign import NativeWorldCamera
    from bigbench.policies import ModelObservation
    from bigbench.preprocess_experiment import LiveInput
    from bigbench.sdk3_sidewalk_order import ordered_sidewalks
    from bigbench.sdk3_v3_b6 import Recorder
    from bigbench.sdk3_v3_trial import Trial
    from scripts.sdk3_sidewalk_full_s import INPUT_VARIANT
    gate=json.loads((OUT/'gate.json').read_text())
    require(geometry==gate['geometry'] and life['driver']==gate['driver']
            and 'llvmpipe' in life['driver']['renderer'],'unqualified optics or geometry')
    split=p['model']=='cd210'
    recorder=Recorder(OUT)
    order=nullcontext()
    if p['track']=='T5':
        trial=Ramp(p,provider,lanes,recorder)
        life.update(terminal_gate_m=trial.audit.final_gate_m,
                    adjacent=str(trial.adjacent.index) if trial.adjacent is not None else None)
    elif actor is not None:
        trial=Straight(p,lanes,recorder)
    else:
        graph=provider.env.current_map.road_network.graph
        incoming=[l for nodes in graph.values() for l in nodes.get(lanes[0].index[0],())]
        trial=Trial(p,lanes,recorder,incoming=incoming)
        trial.prelude_lanes=incoming
        order=ordered_sidewalks(provider,'s_curve_'+p.get('direction','left_right'))
    life.update(geometry=geometry,initial_state=asdict(trial.state),variant=INPUT_VARIANT)
    camera=actor.world_camera if actor is not None else NativeWorldCamera(provider)
    with order:
        lens=lenses(provider)
        prelude,history=[],[]
        if split:
            for tick in (-4,-3,-2,-1):
                sampler=LiveInput(camera,lens,INPUT_VARIANT,'/tmp')
                pair,pose=acquire(trial,sampler,actor,tick,p)
                require(pair.road.sha256!=pair.wide.sha256,'distinct prelude feeds')
                prelude.append(sampler.prepare(pair.road,pair.wide))
                history.append(dict(tick=tick,pose=pose,**sampler.rows[-1]))
        class InitialGate(LiveInput):
            def prepare(self,road,wide):
                result=super().prepare(road,wide)
                if self.count==1:
                    life['first']=row_identity(self.rows[0])
                    life['history']=[*history,dict(tick=0,pose=pose0,**self.rows[0])]
                    if not probe:
                        require(life['first']==gate['first'] and life['history']==gate['history'],
                                'live camera history mismatch')
                    elif not split:
                        require(life['first']==gate['first'],'unmatched P0/v2 first frame')
                    atomic_json(LIFE,life)
                return result
        inputs=InitialGate(camera,lens,INPUT_VARIANT,'/tmp')
        pair,pose0=acquire(trial,inputs,actor,0,p)
        if probe:
            inputs.prepare(pair.road,pair.wide)
            require('onnxruntime' not in sys.modules and pair.road.sha256!=pair.wide.sha256,
                    'camera-only admission')
            require(len(life['history'])==(5 if split else 1),'prelude length')
            if split:
                for role in ('road','wide'):
                    require(len({r['source_sha256'][role] for r in life['history']})==5,'frozen camera')
            return
        policy,snapshot=bind(driver,inputs,prelude,history,gate,life)
        life.update(status='RUNNING')
        atomic_json(LIFE,life)
        with gzip.open(OUT/'steps.jsonl.gz','xt',compresslevel=3) as log:
            while trial.outcome is None:
                n=trial.step
                state=trial.state
                if n:
                    pair,_=acquire(trial,inputs,actor,0,p)
                require(pair.road.sha256!=pair.wide.sha256,'distinct camera pair')
                if not split:
                    life.update(official_inference_bounds=[n,n+1])
                    atomic_json(LIFE,life)
                action=policy.step(ModelObservation(pair.road,state.speed,state.t,wide_frame=pair.wide))
                require(len(policy.inner.audit_rows)==len(policy.bridge_receipts)==n+1,'one bridge')
                bridge=policy.bridge_receipts[-1]
                parent=ModelAction(**bridge['parent_model_action'])
                require(parent.curvature_1pm==-action.curvature_1pm
                        and parent.acceleration_mps2==action.acceleration_mps2,'single rotation')
                if not split:
                    life.update(official_inference_bounds=[n+1,n+1])
                f=trial.observe(parent,action,**snapshot())
                f.update(source_road_rgb_sha256=inputs.last_source_rgb_sha256['road'],
                         source_wide_rgb_sha256=inputs.last_source_rgb_sha256['wide'],
                         road_frame_sha256=pair.road.sha256,wide_frame_sha256=pair.wide.sha256,
                         **policy.inner.audit_rows[-1])
                if actor is not None:
                    f.update(road_camera_sha256=pair.road.sha256,wide_camera_sha256=pair.wide.sha256)
                payload=dict(frame=f,telemetry=recorder.rows[-1],input=inputs.rows[-1],bridge=bridge)
                log.write(json.dumps(payload,separators=(',',':'),allow_nan=False)+'\n')
                log.flush()
                life.update(steps=trial.step,outcome=trial.outcome)
                atomic_json(LIFE,life)
        if p['track']=='T5':
            life.update(merge_status=trial.audit.status,first_shared_crossing=trial.audit.first_shared_crossing,
                        stable_merge_step=trial.audit.first_stable_merge,first_intrusion=trial.audit.official)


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
        driver=None if probe else open_driver(plan,life)
        provider, lanes, geometry = world(plan)
        life['driver'] = driver_info(provider)
        actor=None
        try:
            if plan['track']=='T6':
                from bigbench.sdk3_longitudinal import CorridorLeadRenderer
                from scripts.sdk3_longitudinal_campaign import ORIGIN_M
                actor=CorridorLeadRenderer(provider,target_lane=lanes[0],adjacent_lane=lanes[1],
                                           origin_station_m=ORIGIN_M)
            play(plan,probe,life,provider,lanes,geometry,driver,actor)
        finally:
            if actor is not None:
                actor.close()
                life['actor_closed']=True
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
