"""Construct the two real CPU sessions with the existing gate. Never run either graph."""

from hashlib import file_digest
from importlib.metadata import distributions
from pathlib import Path
import sys

from scripts.sdk3_sidewalk_full_s import DEPS


PINS = {
    'vision': (46877473, 'ee29ee5bce84d1ce23e9ff381280de9b4e4d96d2934cd751740354884e112c66'),
    'policy': (14060847, '78477124cbf3ffe30fa951ebada8410b43c4242c6054584d656f1d329b067e15'),
}
IO = {
    'vision': (
        {'img': ('tensor(uint8)', [1,12,128,256]), 'big_img': ('tensor(uint8)', [1,12,128,256])},
        {'outputs': ('tensor(float16)', [1,1576])}),
    'policy': (
        {'desire_pulse': ('tensor(float16)', [1,25,8]), 'features_buffer': ('tensor(float16)', [1,25,512]),
         'traffic_convention': ('tensor(float16)', [1,2])},
        {'outputs': ('tensor(float16)', [1,1000])}),
}


def metadata(values):
    return {value.name: (value.type, value.shape) for value in values}


def initialize(verify_memory, on_stage):
    dependencies={d.metadata['Name'].lower():d.version for d in distributions(path=['/model-deps'])}
    if dependencies!=DEPS:
        raise RuntimeError('expected the pinned SDK3 model dependencies')
    sys.path.insert(0,'/model-deps')
    import onnxruntime as ort
    assert ort.__version__=='1.20.1'
    options=ort.SessionOptions()
    options.intra_op_num_threads=options.inter_op_num_threads=1
    sessions=[]
    for name,(size,digest) in PINS.items():
        path=Path('/cd210',f'driving_{name}.onnx')
        with path.open('rb') as stream:
            assert (path.stat().st_size,file_digest(stream,'sha256').hexdigest())==(size,digest)
        before=verify_memory()
        on_stage(name,{'stage':'BEFORE_OPEN','memory':before,'size':size,'sha256':digest})
        if not before['admitted']:
            raise RuntimeError(f'original 12/8 GiB gate did not admit {name} at session creation')
        session=ort.InferenceSession(str(path),sess_options=options,providers=['CPUExecutionProvider'])
        actual=(metadata(session.get_inputs()),metadata(session.get_outputs()))
        assert session.get_providers()==['CPUExecutionProvider'] and actual==IO[name]
        sessions.append(session)
        on_stage(name,{'stage':'OPEN','memory_before_open':before,'memory_after_open':verify_memory(),
                       'size':size,'sha256':digest,'providers':session.get_providers(),'ort':ort.__version__,
                       'inputs':actual[0],'outputs':actual[1]})
    return sessions
