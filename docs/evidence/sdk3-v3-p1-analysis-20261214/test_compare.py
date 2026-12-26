"""Numerical tests on explicit fixtures, with no model or simulator."""
import unittest
from compare import (MODELS, DRAWS, REF, EVIDENCE, dispersion, load_rubric, overlap, paired,
                     resample, section_scores, tau_b, analyze)


def series(*values):
    return {name:{str(i):dict(P1=x) for i,x in enumerate(row)} for name,row in zip(MODELS,values)}


class AnalysisTests(unittest.TestCase):
    def test_tau(self):
        self.assertEqual(tau_b([1,2,3],[2,3,5]),1.)
        self.assertEqual(tau_b([3,2,1],[2,3,5]),-1.)
        self.assertIsNone(tau_b([3,3,3],[2,3,5]))
        self.assertIsNone(tau_b([3,2,None],[2,3,5]))

    def test_variance(self):
        d=dispersion(series([0,2],[2,4],[4,6]),'P1')
        self.assertAlmostEqual(d['ratio'],8/3)
        self.assertIsNone(dispersion(series([1,1],[2,2],[3,3]),'P1')['ratio'])
        self.assertEqual(dispersion(series([1,None],[2,3],[3,2]),'P1')['common'],1)

    def test_pairs_and_separation(self):
        cycle=paired(series([1,3,2],[2,1,3],[3,2,1]))
        for strength in cycle['strength'].values():
            self.assertAlmostEqual(strength,1/3)
        self.assertIsNone(paired(series([1],[2],[3]))['strength'])
        ties=paired(series([1,1],[1,1],[1,1]))
        self.assertEqual(ties['pairs'][0]['ties'],2)

    def test_ci(self):
        self.assertTrue(overlap([1,2],[2,3]))
        self.assertFalse(overlap([1,2],[3,4]))
        self.assertIsNone(overlap(None,[2,3]))

    def test_no_partial_comparison(self):
        table={k:dict(completed=0) for k in MODELS}
        with self.assertRaises(ValueError):
            analyze(table,{})

    def test_bootstrap(self):
        rubric=load_rubric(EVIDENCE/'sdk3-evaluation-roadmap-20261210/rubric-v3-draft.json')
        t2=[dict(track='T2',id=str(i),R1=1.,R2=0.,R3=0.) for i in range(12)]
        rows=t2+[dict(track='T3',id='delay',R5='>200')]
        ci=resample(rows,rubric)
        self.assertEqual(ci['recovery'],dict(valid_draws=DRAWS,ci95=[20.,20.]))
        self.assertIsNone(ci['total']['ci95'])
        rows[-1]['R5']=100
        self.assertIsNone(section_scores(rubric,rows)['sections'][2]['points'])
        with self.assertRaises(ValueError):
            resample(rows[1:],rubric)


    def test_full_synthetic_grid(self):
        import json
        import tempfile
        from summary import write
        from pathlib import Path
        rubric=load_rubric(EVIDENCE/'sdk3-evaluation-roadmap-20261210/rubric-v3-draft.json')
        plans=json.loads((EVIDENCE/'sdk3-v3-p1-plan-20261213/plan.json').read_bytes())['planned']
        table={}
        for model in MODELS:
            rows=[]
            for p in plans:
                if p['model']!=model or p['repeat_of'] or p['status']=='P0_CAMERA_BLOCKED':
                    continue
                row=dict(id=p['id'],track=p['track'])
                for sec in rubric['sections']:
                    if p['track'] in sec['tests']:
                        for spec in sec['metrics']:
                            key=spec['id'].split('_')[0]
                            if key=='R5':
                                if p['id'].endswith('200ms'):
                                    row[key]='>200'
                            elif key=='S5':
                                row[key]=False
                            elif key not in ('R1','R2','R3') or p['track']=='T2':
                                row[key]=.5
                rows.append(row)
            scores=section_scores(rubric,rows)
            table[model]=dict(completed=41,camera_blocked=3,calls=0,v2=REF[model],
                              repeat_checks=[dict(status='MATCH') for _ in range(4)],
                              v3=dict(scores,status='PARTIAL',conditions=rows,causes={}))
        result=analyze(table,rubric)
        self.assertEqual(len(result['leave_one_out']['tau_b']),37)
        self.assertEqual(len(result['discrimination']),17)
        self.assertTrue(all(c['same_grade'] for c in result['total_interval_overlap']))
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)
            (target/'comparison.json').write_text(json.dumps(result,allow_nan=False))
            (target/'progress.json').write_text(json.dumps(dict(results=table)))
            write(target,target)
            self.assertIn('소형 참고',(target/'README.md').read_text())
        table[MODELS[0]]['repeat_checks'][0]['status']='MISMATCH'
        with self.assertRaises(ValueError):
            analyze(table,rubric)


if __name__=='__main__':
    unittest.main()
