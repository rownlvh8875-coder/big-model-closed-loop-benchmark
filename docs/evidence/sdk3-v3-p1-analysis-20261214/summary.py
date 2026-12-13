"""Produce a readable, non-official report from the checked comparison only."""
from pathlib import Path
import json
import sys


def fmt(x):
    return '보류' if x is None else f'{x:.2f}'


def write(target,source):
    comparison=json.loads((target/'comparison.json').read_bytes())
    evidence=json.loads((source/'progress.json').read_bytes())
    lines=['# v3.0 시범 평가 비교','',
           '이 결과는 탐색용입니다. 공식 v2.0 순위를 유지합니다. 반경 250m에서 사전검사를 통과하지 못한 3건씩을 제외해 차로 유지 정밀도 범위가 11/14입니다. 관측한 조건만으로 계산한 부분 점수를 구분합니다.','',
           '|모델|v2.0 점수|v2.0 순위|v3.0 부분 점수|회복·안정성 95% 구간|검증 프로세스|그래프 호출|',
           '|---|---:|---:|---:|---:|---:|---:|']
    for model,card in comparison['models'].items():
        base=card['v2']
        ci=card['bootstrap']['recovery']['ci95']
        values=evidence['results'][model]
        name=base['name'] if base['name']==model or model=='cd210' else f"{base['name']} ({model})"
        lines.append(f"|{name}|{fmt(base['points'])}|{base['rank'] or '소형 참고'}|{fmt(card['v3_total'])}|"
                     f"{'~'.join(map(fmt,ci)) if ci else '보류'}|{values['completed']}|{values['calls']}|")
    lines+=['','## 영역별 결과','']
    for model,card in comparison['models'].items():
        name=card['v2']['name']
        names=['차로 유지 정밀도','안전 여유','회복·안정성','승차감','종방향']
        lines.append(f"### {name}")
        lines+=['','|항목|점수|배점|측정 범위|','|---|---:|---:|---:|']
        for label,s in zip(names,card['sections'],strict=True):
            lines.append(f"|{label}|{fmt(s['points'])}|{s['weight']}|{s['executed']}/{s['planned']}|")
        causes=card['causes']
        lines+=['',f"최초 침범이 있었던 조건의 추정 원인은 인지 {causes.get('perception',0)}건, "
                f"계획 {causes.get('planning',0)}건, 추종 {causes.get('tracking',0)}건입니다. "
                "분류에 필요한 구간이 부족한 경우는 상세 자료에 따로 남겼습니다.",'']
    low=[k for k,v in comparison['discrimination'].items() if v.get('review_weight')]
    lines+=['## 보정 검토','',
            '모델 사이 차이가 조건에 따른 변동보다 작은 지표는 '+(', '.join(low) if low else '없음')+'입니다. '
            '배점은 그대로 유지했습니다. 지연 100 또는 200ms에서 진동이 처음 관측되면 현 초안은 수치 변환이 정해져 있지 않아 관련 점수를 보류합니다.',
            '','[비교 수치와 신뢰구간](comparison.json) · [계산 방법](../sdk3-v3-p1-analysis-20261214/README.md) · [조건별 근거](../sdk3-v3-p1-runs-20261214/progress.json)']
    (target/'README.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    write(Path(sys.argv[1]),Path(sys.argv[2]))
