# v3.0 시범 실행 전 계획

[공식 v2.0 종료 결과](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/tree/06fff6c6db129830bf7b572ae2791708b6b3a2bc/docs/evidence/sdk3-v2-new-checkpoints-20261210)에서 19조건과 원본을 검증한 신규 후보 중 최고점은 c5a2b4de입니다. CD210, MD-v3와 이 후보가 시범 대상입니다.

[무모델 검사](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/tree/55d07ab7112432a69f6050580a43f29a352afbca/docs/evidence/sdk3-v3-p0-20261210)와 대조한 132개 계획 행 중 카메라 사전검사 미통과는 9개, 실행 환경의 최종 검사가 남은 항목은 123개입니다. [계획과 조건별 사유](plan.json)에 반복 대상과 각 입력의 해시가 있습니다.

계획 작성 중 신규 모델 프로세스·그래프 호출은 각각 0회입니다. 실제 P1 주행 결과와 점수는 별도 검증이 필요합니다. P2는 실행하지 않습니다.

[재현 방법](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/tree/55d07ab7112432a69f6050580a43f29a352afbca/docs/evidence/sdk3-v3-p1-preparation-20261213)의 종료 입력에는 위 링크의 두 커밋을 사용합니다. 이 폴더에서 `sha256sum -c SHA256SUMS`로 파일을 확인할 수 있습니다.
