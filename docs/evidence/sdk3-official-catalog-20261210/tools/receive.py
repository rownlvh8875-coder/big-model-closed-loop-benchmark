"""Receive exact official ONNX files and record graph metadata without inference."""
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import quote

import onnx

HERE = Path(__file__).resolve().parent
WEIGHTS = HERE.parent/'weights'
OLD = {'e0623b24', '2e54b310', '1a421175', 'f78ed37d', '870a4823', '26ada517'}

def shape(values):
    out = {}
    for x in values:
        t = x.type.tensor_type
        dims = [p.dim_value if p.HasField('dim_value') else p.dim_param or None for p in t.shape.dim]
        out[x.name] = dict(dtype=onnx.TensorProto.DataType.Name(t.elem_type), shape=dims)
    return out

def describe(path):
    model = onnx.load(str(path), load_external_data=False)
    fields = {str(m.key):m.value for m in model.metadata_props}
    use = {k: fields[k] for k in ('output_slices','model_name','model_id','source','frame_skip','action_frame') if k in fields}
    for name in ('output_slices','frame_skip'):
        if name in use:
            try:
                use[name] = json.loads(use[name])
            except (ValueError,TypeError):
                pass
    return dict(inputs=shape(model.graph.input),outputs=shape(model.graph.output),
                external_initializers=sum(w.data_location==onnx.TensorProto.EXTERNAL for w in model.graph.initializer),
                metadata_keys=sorted(fields), metadata=use)

def receive(row, kind):
    ident = row['path'][:8]
    result = dict(row, id=ident, kind=kind, model_processes=0, graph_calls=0)
    partial=WEIGHTS/f'{ident}.partial'
    target=WEIGHTS/f'{ident}.onnx'
    pub=f'https://huggingface.co/commaai/openpilot_driving_models/resolve/{row["revision"]}/{quote(row["path"])}'
    with (WEIGHTS/f'{ident}.stderr.log').open('xb') as error:
        rc=subprocess.run(['curl','-fsSL','--max-time','480','--output',str(partial),pub],stderr=error).returncode
    size=partial.stat().st_size if partial.is_file() else 0
    actual=None
    if size:
        with partial.open('rb') as f:
            actual=file_digest(f,'sha256').hexdigest()
            os.posix_fadvise(f.fileno(),0,0,os.POSIX_FADV_DONTNEED)
    result.update(curl_exit=rc,received_bytes=size,received_sha256=actual,
                  hash_verified=rc==0 and actual==row['sha256'] and size==row['bytes'])
    if result['hash_verified']:
        partial.rename(target)
        try:
            result['graph']=describe(target)
        except (ValueError, OSError, RuntimeError) as error:
            result['graph_error']=type(error).__name__
        with target.open('rb') as f:
            os.posix_fadvise(f.fileno(),0,0,os.POSIX_FADV_DONTNEED)
    (HERE/f'{ident}.json').write_text(json.dumps(result,indent=2)+'\n')
    print(ident,kind,result['hash_verified'],sorted(result.get('graph',{}).get('inputs',{})),flush=True)

if __name__=='__main__':
    import sys
    inventory=json.loads((HERE/'inventory.json').read_text())
    rows=[(row,'new') for row in inventory['candidates']] if sys.argv[1]=='new' else [
        (row,'historical') for row in inventory['all'] if row['path'][:8] in OLD]
    for row,kind in rows:
        receive(row,kind)
