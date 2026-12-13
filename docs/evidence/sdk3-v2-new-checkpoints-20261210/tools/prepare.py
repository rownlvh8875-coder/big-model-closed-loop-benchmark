"""Pin the approved new cohort and the clean frozen runtime with registrations only."""
import json
from pathlib import Path
import shutil
import subprocess

R=Path(__file__).resolve().parents[2]
V=R/'v2'
BASE=Path('/workspace/sdk3-resume-recovery-20261203.aCVTLm/source-491a00d')
PIN='491a00ddf66f28ebc01cbfc6f8a625bf51465f4a'
RUN=V/'runtime-source'

def git(*argv,cwd):
    return subprocess.check_output(['git',*argv],cwd=cwd,text=True).strip()

def write(p,o):
    with p.open('x') as f:
        json.dump(o,f,indent=2)
        f.write('\n')

def add_registrations(p, anchor, lines):
    source=p.read_text()
    if source.count(anchor)!=1:
        raise ValueError(f'Registration insertion anchor moved: {p.name}')
    p.write_text(source.replace(anchor,anchor+''.join(lines)))

def main():
    inv=json.loads((R/'census/inventory.json').read_text())
    specs={p.stem:json.loads(p.read_text()) for p in (V/'specs').glob('*.json')}
    specs={k:v for k,v in specs.items() if any(row['sha256']==v['sha256'] for row in inv['candidates'])}
    if not specs:
        raise ValueError('All newly discovered weights are unregistered or unverified')
    probes=BASE.parent/'merge-pilot-20261209.aUauj4'/'probes'
    if git('rev-parse','HEAD',cwd=BASE)!=PIN:
        raise ValueError('Frozen original native checkout changed')
    git('worktree','add','--detach',str(RUN),PIN,cwd=BASE)
    for k in sorted(specs):
        shutil.copyfile(V/'specs'/f'{k}.json',RUN/'model_specs'/f'{k}.json')
    add_registrations(RUN/'scripts/sdk3_sidewalk_full_s.py','OFFICIAL_MODELS = {\n',
                      [f"    {k!r}: ('model-frd', {s['sha256']!r}, {s['nbytes']}),\n" for k,s in sorted(specs.items())])
    add_registrations(RUN/'bigbench/benchmark_results.py','MODELS = {\n',
                      [f"    {k!r}: {s['sha256']!r},\n" for k,s in sorted(specs.items())])
    git('add','--','scripts/sdk3_sidewalk_full_s.py','bigbench/benchmark_results.py','model_specs',cwd=RUN)
    git('commit','-m','Register hash-pinned comparable December 10 evaluation candidates',cwd=RUN)
    cases=[]
    for group,scenes,seeds in (
        ('fixed55',('s_curve_left_right','s_curve_right_left'),(20261109,20261110)),
        ('integrated55',('s_curve_left_right','s_curve_right_left'),(20261109,20261110)),
        ('integrated45',('s_curve_left_right_radius45','s_curve_right_left_radius45'),(20261109,20261110)),
        ('ramps',('in_ramp','out_ramp'),(20261109,20261110)),
        ('longitudinal',('lead_brake','stop_go','cut_in'),(20261109,)),
    ):
        cases.extend(dict(group=group,seed=seed,scenario=scene,repeats=1 if group=='longitudinal' else 2)
                     for seed in seeds for scene in scenes)
    write(V/'campaign-plan.json',dict(classification='official-v2-new-checkpoints',
        frozen_src=PIN,registered_src=git('rev-parse','HEAD',cwd=RUN),
        prior_fixed_camera_proof_different_checkout_unchanged_optics=True, prior_fixed_probe_root=str(probes),
        models=list(sorted(specs)),cases=cases,processes_per_model=35,max_inferences_per_model=19880))

if __name__=='__main__':
    main()
