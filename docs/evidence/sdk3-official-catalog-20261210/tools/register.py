"""Build recorded graph manifests. Admit only the registered input and action family."""
import argparse
import base64
from io import BytesIO
import json
from pathlib import Path
import pickle
from bigbench.onnx_contract import ModelContract, ModelContractError

class SlicesOnly(pickle.Unpickler):
    def find_class(self,module,name):
        if (module,name)!=('builtins','slice'):
            raise ValueError('Unsupported graph metadata constructor')
        return slice
    def persistent_load(self,pid):
        raise ValueError('Unsupported graph metadata reference')

def slices(text,width):
    if not isinstance(text,str) or not 0<len(text)<=4096:
        raise ValueError('Missing or excessive graph slice metadata')
    with BytesIO(base64.b64decode(''.join(text.split()),validate=True)) as src:
        fields=SlicesOnly(src).load()
        if src.read(1) or type(fields) is not dict:
            raise ValueError('Invalid graph slice metadata')
    out={}
    for key,value in fields.items():
        if (type(key) is not str or type(value) is not slice or value.step is not None
                or type(value.start) is not int or type(value.stop) is not int
                or not 0<=value.start<value.stop<=width):
            raise ValueError('Invalid model output boundaries')
        out[key]=[value.start,value.stop]
    return out

HERE=Path(__file__).resolve().parent
REFERENCE='https://github.com/ajouatom/openpilot/blob/e318f767ff7dc96d25a3bcc2b46f9f3daf6e9e42/openpilot/selfdrive/modeld/modeld.py'
KNOWN=('md-v3','light-speed','light-speed-2','fairy-tale','8d736683','6b5b705f')

def read(path):
    return json.loads(path.read_bytes())

def classify(receipt, checkout, dest):
    graph=receipt['graph']
    ins,outs=graph['inputs'],graph['outputs']
    if isinstance(outs.get('outputs',{}).get('shape'),list) and len(outs['outputs']['shape'])==2:
        bounds=slices(graph['metadata'].get('output_slices'),outs['outputs']['shape'][1])
    else:
        raise ValueError('No registered public output schema')
    identity={'id':receipt['id'],'hf_revision':receipt['revision'],'source':(
        'https://huggingface.co/commaai/openpilot_driving_models/blob/'+receipt['revision']+'/'+receipt['path']),
        'checkpoint':receipt['path'].removesuffix('/big_driving_supercombo.onnx'),
        'sha256':receipt['sha256'],'nbytes':receipt['bytes'],
        'input_shapes':{k:v['shape'] for k,v in ins.items()}, 'input_dtypes':{k:v['dtype'] for k,v in ins.items()},
        'output_shapes':{k:v['shape'] for k,v in outs.items()},'output_dtypes':{k:v['dtype'] for k,v in outs.items()},
        'output_slices':bounds,'frame_skip':4,'frame_skip_basis':REFERENCE,
        'graph_inspection_only':True}
    specs={m:read(checkout/'model_specs'/f'{m}.json') for m in KNOWN}
    matched=[m for m,s in specs.items() if all(identity[k]==s[k] for k in ('input_shapes','output_shapes','output_slices'))]
    canonical=specs['fairy-tale']
    added=sorted(set(ins)-set(canonical['input_shapes']))
    removed=sorted(set(canonical['input_shapes'])-set(ins))
    dtypes=all(v['dtype']==('UINT8' if k in ('new_img','state_img_q') else 'FLOAT') for k,v in ins.items())
    dtypes &= outs['outputs']['dtype']=='FLOAT' and all(v['dtype']==ins[k.removeprefix('next_')]['dtype']
                                                      for k,v in outs.items() if k.startswith('next_') and k.removeprefix('next_') in ins)
    layout_ok=bool(matched and dtypes and graph['external_initializers']==0)
    if layout_ok:
        identity.update(action_frame='MODEL_BODY_FRD', action_basis=REFERENCE,
                        matched_registered_layouts=matched)
    identity.update(registered_v2_layout=layout_ok,added_inputs=added,missing_inputs=removed)
    place=dest if layout_ok else dest/'inventory'
    place.mkdir(parents=True,exist_ok=True)
    file=place/f'{receipt["id"]}.json'
    with file.open('x') as f:
        json.dump(identity,f,indent=2)
        f.write('\n')
    if layout_ok:
        ModelContract.load(file)
    return identity

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('checkout',type=Path)
    ap.add_argument('dest',type=Path)
    ap.add_argument('ids',nargs='*')
    args=ap.parse_args()
    for p in sorted(HERE.glob('????????.json')):
        receipt=read(p)
        if args.ids and receipt['id'] not in args.ids:
            continue
        if receipt.get('hash_verified') and 'graph' in receipt:
            row=classify(receipt,args.checkout,args.dest)
            print(receipt['id'],row['registered_v2_layout'],row['added_inputs'],row['missing_inputs'])
