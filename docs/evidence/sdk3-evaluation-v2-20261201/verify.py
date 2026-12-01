"""Cross-check the measured scores, cached workbook formulas, and PDF ranking."""
from decimal import Decimal as D
from hashlib import sha256
from math import isclose
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
import json
import fitz
from openpyxl import load_workbook

P=Path(__file__).resolve().parent
data=json.loads((P/'v2-results.json').read_bytes())
criteria=json.loads((P/'rubric.json').read_bytes())
assert criteria==data['rubric']
assert sha256((P/'rubric.json').read_bytes()).hexdigest()==data['rubric_sha256']
groups={row[0]:(D(str(row[2])),D(row[3])) for row in criteria['groups']}
assert sum(w for w,_ in groups.values())==100
assert sum(n for _,n in groups.values())==19
numbers={area:{k:D(str(v)) for k,v in criteria[area].items()} for area in ('lateral','longitudinal')}
tup=lambda x:D(str(x))
clamp=lambda x:max(D(0),min(D(1),x))
new=data['new_conditions']
for row in new:
    w,n=groups[row['group']]
    good=D(1 if row['passed'] else 0)
    if 'jerk_p95' in row:
        z=numbers['longitudinal']
        ttc=row['ttc_s']
        ttc_frac=D(1) if ttc is None else clamp((tup(ttc)-z['ttc_zero'])/(z['ttc_full']-z['ttc_zero']))
        smooth=clamp((z['jerk_zero']-tup(row['jerk_p95']))/(z['jerk_zero']-z['jerk_full']))
        follow=clamp((z['error_zero']-tup(row['speed_mae']))/(z['error_zero']-z['error_full']))
        val=good*(z['completion']+z['ttc']*ttc_frac+z['smoothness']*smooth+z['speed_tracking']*follow)
        assert row['repeated'] is None and len(row['sources'])==1
    else:
        z=numbers['lateral']
        val=z['completion']*good+z['progress']*tup(row['progress'])+z['lane_margin']*tup(row['margin'])*good
        assert row['repeated'] is True and len(row['sources'])==2
    assert isclose(float(val),row['score'],rel_tol=0,abs_tol=1e-10)
    assert isclose(float(val*w/(100*n)),row['points'],rel_tol=0,abs_tol=1e-10)
    assert all(len(s)==64 for s in row['sha256'])
assert Counter(row['model'] for row in new)=={'8d736683':19,'6b5b705f':19}
assert sum([len(row['sources']) for row in new])==70
ranks=data['ranking']
assert len(ranks)==10 and sorted(ranks,key=lambda r:-r['score'])==ranks
assert sum(z['inferences'] for z in ranks)==88536 and sum(z['processes'] for z in ranks)==350
for r in (row for row in ranks if row['record']=='원본 재채점'):
    theirs=[a for a in new if a['model']==r['id']]
    assert isclose(sum(x['points'] for x in theirs),r['score'],rel_tol=0,abs_tol=1e-10)
    assert sum(x['inferences'] for x in theirs)==r['inferences']
xlsx=P/'model-scorecard-v2.xlsx'
with ZipFile(xlsx) as archive:
    assert archive.testzip() is None and 'xl/charts/chart1.xml' in archive.namelist()
w=load_workbook(xlsx,data_only=True)
f=load_workbook(xlsx)
for i,r in enumerate(ranks,7):
    assert w['순위표'][f'C{i}'].value==r['id']
    assert w['순위표'][f'A{i}'].value==r['rank']
    assert isclose(w['순위표'][f'G{i}'].value,r['score'],rel_tol=0,abs_tol=1e-10)
for i,r in enumerate(new,7):
    assert f['조건별 재채점'][f'O{i}'].data_type==f['조건별 재채점'][f'P{i}'].data_type=='f'
    assert isclose(w['조건별 재채점'][f'P{i}'].value,r['points'],rel_tol=0,abs_tol=1e-11)
doc=fitz.open(P/'model-evaluation-v2-ko.pdf')
assert len(doc)==6
ranking_text=doc[3].get_text()
assert all(r['id'] in ranking_text and f"{r['score']:.2f}" in ranking_text for r in ranks)
assert all('\ufffd' not in p.get_text() and len(p.get_text())>250 for p in doc)
assert all(all(-2<=b[0]<b[2]<=p.rect.width+2 and -2<=b[1]<b[3]<=p.rect.height+2 for b in p.get_text('blocks')) for p in doc)
assert len({l['uri'] for l in doc[5].get_links()})==3
print('Verified 38 independently recalculated conditions, 10 matching ranks, 350 runs, 88,536 inferences, and 6 PDF pages.')
