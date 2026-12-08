"""Verify the public research closeout, without starting the simulator."""

from collections import Counter
from hashlib import file_digest
import json
from math import fsum, isclose
from pathlib import Path
from re import fullmatch

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'sdk3-evaluation-v2-20261201'
COMPARISON = HERE.parent / 'sdk3-model-comparison-20261125'
SECTIONS = ('s_curve', 'ramps', 'longitudinal')


def read(path):
    return json.loads(path.read_text())


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_manifest():
    for entry in (HERE / 'SHA256SUMS').read_text().splitlines():
        checksum, name = entry.split('  ', 1)
        require(name == Path(name).name, 'manifest names must refer to the closeout folder')
        require(digest(HERE / name) == checksum, f'checksum mismatch in {name}')


def case_key(row):
    return row['group'], row['seed'], row['scenario'] if 'scenario' in row else row['scene']


def verify_results():
    check_manifest()
    results = read(HERE / 'evaluations.json')
    original = read(BASE / 'v2-results.json')
    rubric = read(BASE / 'rubric.json')
    coverage = read(HERE / 'official-catalog-coverage.json')
    provenance = read(HERE / 'provenance.json')
    source_files = {
        'published_v2_results': BASE / 'v2-results.json',
        'published_rubric': BASE / 'rubric.json',
        'published_four_model_comparison': COMPARISON / 'comparison.json',
        'catalog_evidence': HERE / 'official-catalog-coverage.json',
    }
    require(all(digest(path) == provenance['sha256'][key] for key, path in source_files.items()),
            'historical source hashes')
    require(results['criteria_sha256'] == digest(BASE / 'rubric.json'), 'v2.0 rubric input')
    ranking, reference = results['common_ranking'], results['reference_results']
    records = ranking + reference
    models = {r['id']: r for r in records}
    catalog = {r['id']: r for r in coverage['models']}
    require(len(ranking) == 11 and len(reference) == 3 and len(models) == 14, 'model coverage')
    require(len(catalog) == 13 and set(models) == set(catalog) | {'cd210'}, 'official snapshot membership')
    require(coverage['revision'] == results['official_catalog_revision'], 'official snapshot revision')
    require(all(models[key]['checkpoint_sha256'] == val['sha256'] for key, val in catalog.items()),
            'official weight hashes')
    require([r['rank'] for r in ranking] == list(range(1, 12)) and
            ranking == sorted(ranking, key=lambda r: -r['points']), 'large model ordering')
    require(results['common_totals'] == {'processes': sum(r['processes'] for r in ranking),
                                         'graph_calls': sum(r['graph_calls'] for r in ranking)}, 'common totals')
    for v in original['ranking']:
        row = models[v['id']]
        require((row['points'],row['sections'],row['passed'],row['strict_repeat_passed'],row['graph_calls']) ==
                (v['score'],v['sections'],v['passed'],v['strict_repeat'],v['inferences']), f'published v2 result {v["id"]}')
    fairy = models['2e54b310']
    require((fairy['points'], fairy['passed'], fairy['graph_calls']) == (64.77, 11, 7210)
            and fairy['sections'] == dict.fromkeys(SECTIONS), 'Fairy Tale 2 coverage and missing section marks')
    require(models['96244b1f']['variant'] == 'no_navigation'
            and models['96244b1f']['track_passed'] == {'s_curve':0,'ramps':2,'longitudinal':3}, 'N16 scope')
    cheddar = original['small_model_reference']
    require(models['26ada517']['points'] == cheddar['points'], 'published Cheddar score')

    cases = read(HERE / 'condition-evidence.json')
    require(len(cases) == 7 and set(cases) == {r['id'] for r in records if r['conditions_available']},
            'retained condition coverage')
    for key, rows in cases.items():
        require(len(rows) == len({case_key(r) for r in rows}) == 19, f'condition identities {key}')
        require(sum(r['passed'] for r in rows) == models[key]['passed'], f'condition passes {key}')
        require(sum(r['calls'] for r in rows) == models[key]['graph_calls'], f'condition graph calls {key}')

    cd = read(HERE / 'cd210-reference-v2.json')
    runs = read(HERE / 'cd210-run-index.json')
    require(len(runs['runs']) == runs['run_count'] == cd['official_driving_processes'] == 35, 'CD210 actual processes')
    require(sum(r['graph_calls'] for r in runs['runs']) == runs['graph_calls'] == cd['graph_calls'] == 17876, 'CD210 actual calls')
    require(all(r['graph_calls'] == 2*r['steps'] and
                all(fullmatch('[a-f0-9]{64}', value) for value in r['artifact_sha256'].values())
                for r in runs['runs']), 'CD210 dual graphs and retained original digests')
    condition_runs = Counter(case_key(r) for r in runs['runs'])
    condition_calls = Counter()
    for row in runs['runs']:
        condition_calls[case_key(row)] += row['graph_calls']
    require(all(condition_runs[case_key(r)] == r['repeats'] and condition_calls[case_key(r)] == r['graph_calls']
                for r in cd['conditions']), 'CD210 per-condition evidence')
    require(cd['verified_conditions']==19 and cd['strict_repeat_passed']==16 and cd['passed']==12, 'CD210 verified results')
    for group, _, weight, count in rubric['groups']:
        rows = [r for r in cd['conditions'] if r['group'] == group]
        weighted = fsum(r['v2_condition']['score'] * weight / (100 * count) for r in rows)
        require(len(rows) == count and isclose(weighted,cd['groups'][group]['points'],abs_tol=1e-10),
                f'CD210 recalculated group {group}')
    score = fsum(r['points'] for r in cd['groups'].values())
    require(isclose(score,cd['points'],abs_tol=1e-10) and cd['points']==models['cd210']['points'],
            'CD210 recalculated total')
    return ranking, reference, cases

def verify_office(ranking, reference, cases):
    import fitz
    from openpyxl import load_workbook

    book=load_workbook(HERE/'model-scorecard-v2-20261208.xlsx',read_only=True,data_only=True)
    with fitz.open(HERE/'model-evaluation-model-profiles-ko.pdf') as doc:
        require(len(doc)==24, 'model profile page count')
        model_destinations=doc.resolve_names()
        for index, (sheet, rows) in enumerate((('대형 순위',ranking),('참고 평가',reference))):
            excel=list(book[sheet].values)[1:]
            require(len(excel)==len(rows), f'worksheet count {sheet}')
            for i,(r,x) in enumerate(zip(rows,excel,strict=True)):
                require(x[2] == r['id'] and isclose(x[3],r['points'],abs_tol=1e-10)
                        and all((value is None and r['sections'].get(key) is None)
                                or (value is not None and isclose(value,r['sections'][key],abs_tol=1e-10))
                                for value,key in zip(x[4:7],SECTIONS,strict=True)), f'Excel score {r["id"]}')
                expected=9+i+(len(ranking) if index else 0)
                require(model_destinations[f'model-{r["id"]}']['page']==expected
                        and f'{r["points"]:.2f}' in doc[expected].get_text(), f'PDF profile {r["id"]}')
        require(len(list(book['조건별 기록'].values))-1 == sum(map(len,cases.values())), 'Excel condition table')
    book.close()

if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--office',action='store_true',help='also check the PDF and XLSX with PyMuPDF and openpyxl')
    args=parser.parse_args()
    result=verify_results()
    if args.office:
        verify_office(*result)
    print('Verified: 11 common models, 3 references, 7 × 19 conditions, CD210 35 processes and 17,876 calls.')
