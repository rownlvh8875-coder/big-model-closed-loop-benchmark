"""Use the recovered SDK3 v2.0 evaluator on the latest two sealed cohorts."""
import argparse
import ast
from hashlib import sha256
from math import fsum, isclose
import re
import subprocess
from collections import Counter
from pathlib import Path

from evaluate import manifest, read, score_model, SCHEDULE

HERE = Path(__file__).resolve().parent
MD = Path('campaign/8d736683')
FOLLOWUP = Path('continuation-20261130/new-results')
LAST = Path('targeted-6b5b705f-20261201/results')
FIRST = Path('campaign/6b5b705f')
SECTIONS = {
    's_curve': ('fixed55', 'integrated55', 'integrated45'),
    'ramps': ('in_ramp', 'out_ramp'),
    'longitudinal': ('lead_brake', 'stop_go', 'cut_in'),
}
LOCKED_SHA = 'fc3be6f45eb752b4c3594bf90e6741128b3051754d2e895f371007bf61330b85'


def original_layout(root, model, group, seed, scene):
    tag = f'{seed}-{scene}'
    if group in SCHEDULE:
        return [root/'longitudinal/models'/f'{tag}-{model}'/'run.json']
    case = root/'ramps/models'/model/tag if group.endswith('_ramp') else root/group/'models'/tag
    return [case/f'run-{i}'/'run.json' for i in range(2)]


def audited_hashes(run):
    hashes = {}
    for area in (MD, FOLLOWUP, LAST):
        subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=run/area,check=True)
        for path,digest in manifest(run/area/'SHA256SUMS').items():
            hashes[(area/path).as_posix()] = digest
    base = run/FOLLOWUP.parent
    subprocess.run(['sha256sum','--quiet','-c','continuation-inputs.SHA256SUMS'],cwd=base,check=True)
    old = read(base/'interruption-and-plan.json')['original_case_proofs']
    for name,digest in old.items():
        assert sha256((run/name).read_bytes()).hexdigest()==digest, name
        hashes[name]=digest
    return hashes


def new_rows(run, rubric, registered):
    expected={(key,seed,scene) for key in SECTIONS['s_curve'] for seed in (20261109,20261110)
              for scene in ((x+'_radius45' for x in ('s_curve_left_right','s_curve_right_left'))
                            if key=='integrated45' else ('s_curve_left_right','s_curve_right_left'))}
    expected.update((key,seed,key) for key in SECTIONS['ramps'] for seed in (20261109,20261110))
    expected.update((key,20261109,key) for key in SCHEDULE)
    groups = {key:(points,count) for key,_,points,count in rubric['groups']}
    hashes = audited_hashes(run)
    source='13fb56ee36846ad9b3bf02a5c5549efde73b7025'
    columns=[]
    all_conditions=[]
    for model,area in (('8d736683',MD),('6b5b705f',LAST)):
        official = registered[model]['sha256']
        result = read(run/area/'results.json')
        assert result['source']==source and result['comparable'] and result['model']==model
        assert len(result['cases'])==19 and all(row['comparable'] for row in result['cases'])
        pairs=[(row['scenario'] if row['kind'] in ('ramps','longitudinal') else row['kind'],
                row['seed'],row['scenario'],row['proof']) for row in result['cases']]
        assert {(key,seed,scene) for key,seed,scene,_ in pairs}==expected
        def locate(group,seed,scene):
            path=area
            if model=='6b5b705f':
                path=FOLLOWUP
                if group=='fixed55' and seed==20261109:
                    path=FIRST if scene=='s_curve_left_right' else LAST
            return original_layout(run/path,model,group,seed,scene)
        rows = score_model(model,pairs,locate,run,hashes,official,rubric,groups)
        for row in rows:
            row['sources']=[Path(v).relative_to(run).as_posix() for v in row['sources']]
        inferences=sum(row['inferences'] for row in rows)
        procs=sum(len(row['sources']) for row in rows)
        assert result['bounds']=={'model_processes':[procs]*2,'inferences':[inferences]*2}
        columns.append({
            'id':model, 'score':fsum(row['points'] for row in rows), 'passed':sum(r['passed'] for r in rows),
            'strict_repeat':sum(r['repeated'] is True for r in rows), 'inferences':inferences,
            'processes':procs, 'critical_failures':sum(r['critical'] for r in rows), 'record':'원본 재채점',
            'sections':{name:fsum(r['points'] for r in rows if r['group'] in members)
                        for name,members in SECTIONS.items()},
            'result_sha256':hashes[(area/'results.json').as_posix()],
        })
        all_conditions.extend(rows)
    return columns,all_conditions


def prior_rows():
    counts={}
    for line in (HERE/'historical-counts.stdout').read_text().splitlines():
        if re.fullmatch(r'[0-9a-f]{8} [\d.]+ \d+ \d+ \d+',line):
            id,_,yes,repeated,calls=line.split()
            counts[id]=int(yes),int(repeated),int(calls)
    assert len(counts)==8
    source=(HERE/'mountain-dew-ranking.stdout').read_text().splitlines()
    exact=dict(ast.literal_eval(next(line[6:] for line in source if line.startswith('ranks '))))
    assert len(exact)==8
    old=[]
    def row(id,sections,stats,resolution='full'):
        completed,repeated,inf=stats
        return dict(id=id,score=exact[id],passed=completed,strict_repeat=repeated,inferences=inf,
                    processes=35,sections=sections,section_precision=resolution, record='당시 검산 기록')
    for line in (HERE/'historical-sections.stdout').read_text().splitlines():
        if not re.match(r'^[0-9a-f]{8} ',line):
            continue
        id,_,scores=line.partition(' {')
        words=id.split()
        id=words[0]
        printed_score,printed_pass=words[-2:]
        sections=ast.literal_eval('{'+scores)
        assert set(sections)==set(SECTIONS)
        assert isclose(fsum(sections.values()),exact[id],rel_tol=0,abs_tol=1e-10)
        assert isclose(float(printed_score),exact[id],rel_tol=0,abs_tol=1e-9)
        assert int(printed_pass)==counts[id][0]
        old.append(row(id,sections,counts[id]))
    m=re.fullmatch(r"870a4823 (\d+\.\d+) (\[.*\]) (\d+)",source[0])
    assert m and f"{exact['870a4823']:.2f}"==m[1] and int(m[3])==5
    old.append(row('870a4823',dict(zip(SECTIONS,map(float,ast.literal_eval(m[2])))),(5,16,8968),'0.01'))
    assert {r['id'] for r in old}==set(exact)
    c=next(line for line in (HERE/'cheddar-reference.stdout').read_text().splitlines() if line.startswith("{'model'"))
    cheddar=ast.literal_eval(c)
    assert cheddar['model']=='26ada517' and cheddar['inferences']==counts['26ada517'][2]
    return old,cheddar


def main():
    import csv
    import json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run_root',type=Path)
    p.add_argument('inventory_csv',type=Path)
    p.add_argument('names',type=Path)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    rubric=read(HERE/'rubric.json')
    assert sha256((HERE/'rubric.json').read_bytes()).hexdigest()==LOCKED_SHA
    with args.inventory_csv.open(newline='') as handle:
        registration={row['checkpoint']:row for row in csv.DictReader(handle)}
    old,cheddar=prior_rows()
    current,conditions=new_rows(args.run_root.resolve(),rubric,registration)
    names=read(args.names)['models']
    ranks=sorted([*old,*current],key=lambda r:-r['score'])
    for ix,row in enumerate(ranks,1):
        id=row['id']
        pub=names.get(id)
        if pub:
            assert pub['sha256']==registration[id]['sha256']
        row.update(rank=ix,name=(pub or {}).get('public_name') or registration[id]['model'] or id,
                   sha256=registration[id]['sha256'], hf_url=registration[id]['hf_file_at_pin'],
                   name_source=(pub or {}).get('evidence'))
    assert len(ranks)==10 and len({r['id'] for r in ranks})==10
    assert len(conditions)==38 and sum(len(row['sources']) for row in conditions)==70
    assert all(row['strict_repeat']==16 and row['processes']==35 for row in ranks)
    totals={'processes':sum(r['processes'] for r in ranks),'inferences':sum(r['inferences'] for r in ranks)}
    output=dict(rubric_sha256=LOCKED_SHA,rubric=rubric,ranking=ranks,new_conditions=conditions,totals=totals,
                small_model_reference=cheddar,old_interrupted_6b5b705f={'verified_inferences':287,'upper_bound':600})
    with args.output.open('x',encoding='utf-8') as handle:
        json.dump(output,handle,ensure_ascii=False,indent=2,allow_nan=False)
        handle.write('\n')
    for row in ranks:
        print(row['rank'],row['id'],row['name'],f"{row['score']:.8f}",row['passed'],row['strict_repeat'],row['inferences'],
              [round(v,5) for v in row['sections'].values()],row['record'])
    print(totals)


if __name__=='__main__':
    main()
