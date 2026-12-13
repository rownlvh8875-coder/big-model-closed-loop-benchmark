"""Verify a completed, sealed P1 run and emit only portable benchmark telemetry."""
from pathlib import Path
from hashlib import sha256
import gzip
import json
import lzma
import subprocess
import sys
from review import need, validate, verify_step


def read(p):
    return json.loads(p.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def extract(out,p,public):
    subprocess.run(['sha256sum','--quiet','--strict','-c','SHA256SUMS'],cwd=out,check=True)
    a,l,r,c,o,g=[read(out / f'{n}.json') for n in ('admission','lifecycle','report','container-state','native-child','gate')]
    need(read(out/'plan-row.json')==p and a['nonce']==l['process_uuid'] and l['pid']==o['pid']
         and int((out/'launcher.exit').read_text())==o['returncode']==o['server_returncode']==c['ExitCode']==0
         and c['Status']=='exited' and not c['Error'] and not c['OOMKilled'] and not o.get('failure')
         and l['status']=='RETURNED' and r['child_finalized_before_server_stop'] and l['provider_closed']
         and all(r[k]==v for k,v in l.items()) and l['official_model_process_bounds']==[1,1]
         and l['first']==g['first'] and l['geometry']==g['geometry'] and l['driver']==g['driver']
         and l['ort']=='1.20.1' and l['providers']==['CPUExecutionProvider'],'run evidence')
    need(a['plan']=='8baf110f7ae1b45e6861022b4c8edd5acd7ccac9210650946d4aba33734e2c94'
         and l['sdk_sha256']=='27cd80fb1c06feaa7da8b5658cce918d1e3ab71c304a0c0ce42e30688ac008f3'
         and a['image']=='sha256:b9d673de93f1857e4dfa5ed6a48330d568ef96fce7f3cc975f0c688877e6e26e'
         and a['source']=='eaf3f3ed19a4a99ed9fe654dc45eb877c7ef26b0','pins')
    n=l['steps']*(2 if p['model']=='cd210' else 1)
    need(l['official_inference_bounds']==[n,n] and l['outcome'],'bounds')
    run={k:l[k] for k in ('id','model','track','process_uuid','model_sha256','initial_state','steps',
                         'outcome','geometry','sdk_sha256','ort','providers','first')}
    run.update(status='VERIFIED',calls=n,manifest_sha256=digest(out/'SHA256SUMS'),
               gate_sha256=digest(out/'gate.json'),owner_record_sha256=digest(out/'native-child.json'),
               report_sha256=digest(out/'report.json'),provenance={k:a[k] for k in ('image','source','plan','tool_digests')},
               process_exit=0,server_exit=0,container_exit=0,telemetry=[])
    if p['track']=='T5':
        run['merge']={k:l.get(k) for k in ('first_shared_crossing','stable_merge_step','merge_status')}
    if p['model']=='cd210':
        need(len(l['history'])==5 and l['history']==g['history'] and l['completed_graphs']==n
             and l['camera_gate_passed'],'split admission')
        run.update(pins=l['pins'],history_sha256=sha256(json.dumps(l['history'],sort_keys=True).encode()).hexdigest())
    frames=[]
    source=out/'steps.jsonl'
    with (source.open() if source.exists() else gzip.open(out/'steps.jsonl.gz','rt')) as f:
        for i,line in enumerate(f,1):
            d=json.loads(line)
            verify_step(d,i)
            x=d['frame']
            drop={'raw_model_action','raw_action_sha256','state_after_step_sha256','actual_cd210_vision_inputs',
                  'actual_cd210_policy_inputs','vision_output_sha256','policy_output_sha256','plan_sha256'}
            frames.append({k:v for k,v in x.items() if k not in drop})
            run['telemetry'].append(d['telemetry'])
    run['trace' if p['track']=='T6' else 'frames']=frames
    validate(run,p)
    raw=json.dumps(run,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    need(not any(s in raw for s in (b'/workspace/',b'/home/',b'://',b'Bearer ',b'X-Amz-')), 'unpublishable path')
    data=lzma.compress(raw,preset=2)
    need(lzma.decompress(data)==raw,'compression')
    folder=public/p['model']
    folder.mkdir(exist_ok=True)
    with (folder/(p['id']+'.json.xz')).open('xb') as f:
        f.write(data)
    return run
