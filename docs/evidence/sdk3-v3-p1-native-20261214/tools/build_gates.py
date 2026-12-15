"""Extract camera-only references from sealed v2 and P0 receipts, never input pixels."""
from container_host import ROOT, record, read, sha, check
from pathlib import Path
import os
import subprocess

def save(key, path, data, first):
    subset = None if first is None else {k: first[k] for k in ('source_sha256','canvas_sha256','actual_tensor_sha256')}
    record(ROOT/'gates'/f'{key}.json', dict(geometry=data['geometry'],driver=data['driver'],
                                            first=subset,source_sha256=sha(path)))

def build(v2, p0):
    for group in ('fixed55','integrated55','integrated45'):
        for direction in ('left_right','right_left'):
            scene = 's_curve_'+direction+('_radius45' if group=='integrated45' else '')
            folder = v2/group/('20261109-'+scene)
            subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=folder,check=True)
            path = folder/'camera-admission.json'
            check('camera-admission.json' in (folder/'SHA256SUMS').read_text(), 'camera receipt missing')
            gate = read(path)
            first = gate['rows'][0]
            for i in (0,1):
                f = read(folder/f'run-{i}'/'run.json')['frames'][0]
                check(first['actual_tensor_sha256']==f['new_img_sha256'] and all(
                    first['source_sha256'][k]==f['source_'+k+'_rgb_sha256'] for k in ('road','wide')), 'v2 control')
            save('t1-'+group+'-'+direction, path, gate, first)
            if group=='fixed55':
                for delay in (100,200):
                    save(f't3-{direction}-{delay}ms',path,gate,first)
                if direction=='left_right':
                    for p in read(ROOT/'tools/plan.json')['planned'][:40]:
                        if p['track']=='T2':
                            save(p['id'],path,gate,None)
    for relative in ('t4-model-free.json','t4-isolated-20261211/isolated-camera-results.json','t6-model-free.json'):
        path = p0/relative
        subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=p0,check=True)
        for item in read(path)['cases']:
            row = item.get('receipt',item)
            if row and row.get('passed'):
                save(row['id'],path,row,row['captures'][0])

if __name__ == '__main__':
    build(Path(os.environ['P1_V2_CONTROLS']), Path(os.environ['P1_P0_EVIDENCE']))
