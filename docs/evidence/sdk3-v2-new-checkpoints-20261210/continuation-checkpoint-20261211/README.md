# 신규 모델 v2.0 주행 중간 검증

재개 이후 처음으로 종료와 원본 검증이 끝난 조건을 담았습니다.
재개분 1조건, 2개 모델 프로세스, ONNX 612회와 엄격 반복 일치 1조건을 확인했습니다.
[이전 봉인](../restart-20261211/README.md)과 합산한 종료 검증 수치는 7조건, 14개 모델 프로세스, 4,730회입니다. 진행 중인 주행과 종료가 불확실한 주행은 합계에서 제외했습니다.

| 모델 | 조건 | 판정 | 호출 | 엄격 반복 |
| --- | --- | --- | ---: | --- |
| c5a2b4de | integrated55 · 20261109 · s_curve_left_right | LANE_INTRUSION, LANE_INTRUSION | 612 | True |

조건별 결과는 v2.0 고정 기준으로 대조했습니다. 모델별 공식 총점과 순위는 19조건의 원본 검증 후 집계합니다.

[검증 JSON](checkpoint.json) · [조건별 CSV](verified-conditions.csv) · [주행 원본 ZIP](verified-continuation-runs.zip)

이 폴더에서 `sha256sum -c SHA256SUMS`로 게시 파일을 검사합니다. JSON에는 ZIP 내부의 각 궤적 파일과 당시 Cloud 조건 봉인의 SHA-256을 기록했습니다. 공통 점수 기준은 위 JSON에 기록된 해시의 `rubric.json`을 사용했습니다.
