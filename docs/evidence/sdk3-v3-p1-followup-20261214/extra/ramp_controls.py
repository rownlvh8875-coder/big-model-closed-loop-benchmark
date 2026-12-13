"""Bind both ramp probes and initial frames from independent prior v2 trials."""
from control import *


def build():
    for scene in ('in_ramp','out_ramp'):
        gates=[]
        manifests=[]
        for i in (0,1):
            d=Path(os.environ['P1_RAMP_CONTROLS'])/('20261109-'+scene)/f'run-{i}'
            subprocess.run(['sha256sum','--strict','--quiet','-c','SHA256SUMS'],cwd=d,check=True)
            manifests.append(sha(d/'SHA256SUMS'))
            q=read(d/'report.json')
            check(q['status']=='RETURNED' and q['provider_closed'] and q['server_returncode']==0
                  and q['official_inference_bounds']==q['official_model_process_bounds']==[0,0]
                  and q['sdk_sha256']==SDK and q['seed']==20261109 and q['scenario']==scene,'probe identity')
            a=q['probe_rows'][0]['hashes']
            gate=dict(geometry=q['geometry'],driver=q['driver'],
                      first={k:a[k] for k in ('source_sha256','canvas_sha256','actual_tensor_sha256')})
            gates.append(gate)
        check(gates[0]==gates[1], 'both historical cameras must agree')
        record(ROOT/'more-gates'/f't5-{scene}.json',dict(gates[0],source_sha256=manifests))


if __name__=='__main__':
    build()
