"""Use the pinned openpilot decoder and queues with the two official CPU ONNX graphs."""
import ast
import base64
from collections import deque
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import pickle
from types import SimpleNamespace
import numpy as np

UPSTREAM = Path(__file__).resolve().parent / 'upstream'
COMMIT = '5b6436a90cf6902b8aaa71c2b6f3d7164d8ae391'
ACTION_TIMES = (.35, .85)
QUEUE_SHAPES = {'features_buffer': (1, 25, 512), 'desire_pulse': (1, 25, 8)}
GRAPH_WIDTHS = {'vision': 1576, 'policy': 1000}
GRAPH_SLICES = {'vision': {'hidden_state': (1064, 1576)}, 'policy': {'plan': (0, 990), 'desire_state': (990, 998)}}


def need(claim, problem):
    if not claim:
        raise ValueError(problem)


def digest(array):
    return sha256(array.tobytes()).hexdigest()


@dataclass(frozen=True)
class Action:
    desiredCurvature: float = 0.
    desiredAcceleration: float = 0.
    shouldStop: bool = False


def select_source(file, namespace, *, selected=(), skip_import=False):
    path = UPSTREAM / file
    module = ast.parse(path.read_text(), filename=str(path))
    if selected:
        module.body = [node for node in module.body
                       if getattr(node, 'name', None) in selected or
                       (isinstance(node, ast.Assign) and len(node.targets) == 1
                        and isinstance(node.targets[0], ast.Name) and node.targets[0].id in selected)]
        need(len(module.body) == len(selected), f'incomplete upstream definitions from {file}')
    if skip_import:
        module.body = [node for node in module.body if not isinstance(node, ast.ImportFrom)]
    exec(compile(module, str(path), 'exec'), namespace)


def official():
    ns = {'np': np, 'log': SimpleNamespace(ModelDataV2=SimpleNamespace(Action=Action))}
    select_source('realtime.py', ns, selected=('DT_MDL',))
    select_source('constants.py', ns)
    select_source('drive_helpers.py', ns, selected=('MIN_SPEED', 'smooth_value', 'get_accel_from_plan',
                                                     'curv_from_psis', 'get_curvature_from_plan'))
    select_source('parse_model_outputs.py', ns, skip_import=True)
    select_source('modeld.py', ns, selected=('LAT_SMOOTH_SECONDS', 'LONG_SMOOTH_SECONDS', 'MIN_LAT_CONTROL_SPEED',
                                             'get_action_from_model', 'InputQueues'))
    c = ns['ModelConstants']
    need((ns['DT_MDL'], c.MODEL_RUN_FREQ, c.MODEL_CONTEXT_FREQ, c.N_FRAMES, c.FEATURE_LEN, c.DESIRE_LEN,
          c.IDX_N, c.PLAN_WIDTH) == (.05, 20, 5, 2, 512, 8, 33, 15), 'upstream constants changed')
    return SimpleNamespace(queues=ns['InputQueues'], parser=ns['Parser'](), action=ns['get_action_from_model'])


class SliceMetadata(pickle.Unpickler):
    def find_class(self, module, name):
        need((module, name) == ('builtins', 'slice'), 'unsupported ONNX metadata constructor')
        return slice

    def persistent_load(self, pid):
        raise ValueError('unexpected ONNX metadata reference')


def vetted_slices(graph, text):
    need(isinstance(text, str) and 0 < len(text) <= 2048, 'missing or excessive ONNX output metadata')
    payload = base64.b64decode(''.join(text.split()), validate=True)
    with BytesIO(payload) as file:
        slices = SliceMetadata(file).load()
        need(not file.read(1), 'unexpected bytes after ONNX metadata')
    need(type(slices) is dict and all(type(k) is str and type(v) is slice for k, v in slices.items()),
         'unknown ONNX output metadata schema')
    for key, limits in GRAPH_SLICES[graph].items():
        actual = slices[key]
        need((actual.start, actual.stop, actual.step) == (*limits, None), f'official output bounds for {graph}/{key}')
    return {k: [v.start, v.stop, v.step] for k, v in slices.items()}


def stack_vision(frames):
    need(len(frames) == 5, 'five live 20 Hz frame pairs must precede vision')
    return {name: np.concatenate((frames[0][i], frames[-1][i]), axis=0)[None]
            for i, name in enumerate(('img', 'big_img'))}


def new_queues(api):
    q = api.queues(5, 20, 2)
    q.update_dtypes_and_shapes({key: np.dtype('float32') for key in QUEUE_SHAPES}, QUEUE_SHAPES)
    q.reset()
    return q


def policy_inputs(queues, vision):
    queues.enqueue({'features_buffer': vision[:, 1064:1576].astype(np.float32),
                    'desire_pulse': np.zeros(8, dtype=np.float32)})
    inputs = {key: value.astype(np.float16) for key, value in queues.get(*QUEUE_SHAPES).items()}
    inputs['traffic_convention'] = np.array([[1., 0.]], dtype=np.float16)
    return inputs


def decode(api, raw, previous, speed):
    decoded = api.parser.parse_policy_outputs({'plan': raw[:, :990].astype(np.float32),
                                               'desire_state': raw[:, 990:998].astype(np.float32)})
    plan = decoded['plan']
    need(plan.shape == (1, 33, 15) and np.isfinite(plan).all(), 'nonfinite or malformed CD210 plan')
    action = api.action(decoded, previous, *ACTION_TIMES, speed)
    return plan, action


def match_first(expected, initial_rows, first, time_s, speed):
    need(len(expected) == 5 and [row['tick'] for row in expected] == [-4, -3, -2, -1, 0],
         'verified live reference history required')
    initial = expected[-1]['pose']
    ego = initial.get('ego', initial)
    need(initial_rows == expected[:4] and first == expected[-1]
         and time_s == 0. and speed == ego['speed'], 'five-frame first camera gate mismatch before graph execution')


class Feedback:
    is_mock = False
    _injected_session = False

    def __init__(self, sessions, api, preparer, prelude, rows, reference, pin, on_gate, call_graph, outputs):
        self.sessions = sessions
        self.api = api
        self.preparer = preparer
        self.prelude = prelude
        self.initial_rows = rows
        self.reference = reference
        self.contract = SimpleNamespace(sha256=pin)
        self.on_gate = on_gate
        self.call_graph = call_graph
        self.outputs = outputs
        self.audit_rows = []

    def reset(self):
        self.audit_rows.clear()
        self.previous = Action()
        self.frames = deque(self.prelude, maxlen=5)
        self.queues = new_queues(self.api)

    def step(self, observation):
        from bigbench.kinematics import ModelAction
        frame = self.preparer.prepare(observation.frame, observation.wide_frame)
        if not self.audit_rows:
            first = dict(tick=0, pose=self.reference[-1]['pose'], **self.preparer.rows[-1])
            match_first(self.reference, self.initial_rows, first, observation.time_s, observation.speed_mps)
            self.on_gate([*self.initial_rows, first])
        self.frames.append(frame)
        vision_inputs = stack_vision(self.frames)
        vision = self.call_graph('vision', self.sessions[0], vision_inputs)
        policy_input = policy_inputs(self.queues, vision)
        policy = self.call_graph('policy', self.sessions[1], policy_input)
        plan, self.previous = decode(self.api, policy, self.previous, observation.speed_mps)
        raw = (self.previous.desiredCurvature, self.previous.desiredAcceleration)
        for array in (vision, policy, plan):
            self.outputs.write(array.tobytes())
        self.outputs.flush()
        state = sha256()
        for array in (*self.frames, *self.queues.q.values()):
            state.update(array.tobytes())
        self.audit_rows.append(dict(
            new_img_sha256=digest(frame), raw_model_action=list(raw), raw_action_sha256=digest(np.array(raw, '<f8')),
            state_after_step_sha256=state.hexdigest(),
            actual_cd210_vision_inputs={name: digest(value) for name, value in vision_inputs.items()},
            actual_cd210_policy_inputs={name: digest(value) for name, value in policy_input.items()},
            vision_output_sha256=digest(vision), policy_output_sha256=digest(policy), plan_sha256=digest(plan),
        ))
        return ModelAction(*raw)
