# 12월 10일 신규 대형 모델 v2.0 실행 기록

공식 가중치와 등록된 입출력·출력 슬라이스가 모두 일치한 96459b27, c5a2b4de, f835f455를 기존 동결 Linux SDK3와 ORT 1.20.1 CPU에 등록했습니다. 최초 침범 종료와 v2.0의 19조건 배점을 그대로 씁니다. 모델당 35프로세스·19,880회 이하, 총 105프로세스·59,640회 이하입니다. 모델별 점수는 19조건이 검증된 뒤에 집계합니다.

- [실행 계획](campaign-plan.json)은 각 조건과 반복 수, 등록 소스 리비전을 기록합니다.
- [실시간 실행 스냅샷](first-model-lifecycle.json)은 처음 두 조건의 모델 준비 단계에서 실효 가용 RAM이 8GiB에 미달했고 원본 모델이 열리지 않았던 기록, 그리고 다른 조건에서 시작된 실제 공식 모델 호출을 포함합니다. 준비 실패와 주행 판정은 분리합니다.
- 관련 소스의 기존 검증 함수로 카메라·소유·종료·입력 바이트와 원본 주행을 검증합니다. 결과가 검증되는 경우 기존 11개 성적에 더해 별도의 누적 표를 생성합니다.

[후속 실행 스냅샷](current-progress.json)은 확정된 호출의 하한과 진행 중 호출의 상한을 구분합니다.

[재기동 후 부분 결과와 속행 범위](restart-20261211/README.md)

[재개 주행 중간 검증](continuation-checkpoint-20261211/README.md)에 새로 종료된 조건과 궤적 원본을 기록했습니다.

[통합 S자 55m 중간 검증](integrated55-checkpoint-20261211/README.md)에 추가 3조건의 주행 원본과 누적 수치를 기록했습니다.

[통합 S자 45m 중간 검증](integrated45-checkpoint-20261211/README.md)에 추가 3조건의 원본과 누적 수치를 기록했습니다.

[S자·램프 주행 중간 검증](ramps-checkpoint-20261211/README.md)에 추가 5조건의 원본과 누적 수치를 기록했습니다.

[c5a2b4de 공식 평가와 누적 순위](c5a2b4de-v2-verified-20261212/README.md)에 검증된 19조건의 점수, 두 모델의 중단 범위와 미실행 목록을 기록했습니다.

[추가 주행 원본 3조건](live-checkpoint-20261212T013507Z/README.md)의 독립 검증 결과를 보존합니다.

[추가 주행 원본 3조건](live-checkpoint-20261212T030912Z/README.md)의 독립 검증 결과를 보존합니다.

[추가 주행 원본 3조건](live-checkpoint-20261212T041116Z/README.md)의 독립 검증 결과를 보존합니다.

[추가 주행 원본 3조건](live-checkpoint-20261212T071422Z/README.md)의 독립 검증 결과를 보존합니다.

[추가 주행 원본 3조건](live-checkpoint-20261212T095129Z/README.md)의 독립 검증 결과를 보존합니다.

[12월 13일 속행](resume-checkpoint-20261213/README.md)에 누적 검증, 보류 조건, 남은 실행 범위와 원본을 기록했습니다.

[12월 13일 두 번째 속행](resume-checkpoint-20261213b/README.md)에 새 검증과 보류 조건, 재개 범위를 기록했습니다.

[추가 주행 원본 1조건](live-checkpoint-20261213T100428Z/README.md)의 독립 검증 결과를 보존합니다.

[추가 주행 원본 1조건](live-checkpoint-20261213T105217Z/README.md)의 독립 검증 결과를 보존합니다.

[추가 주행 원본 1조건](live-checkpoint-20261213T114124Z/README.md)의 독립 검증 결과를 보존합니다.

[추가 주행 원본 1조건](live-checkpoint-20261213T122230Z/README.md)의 독립 검증 결과를 보존합니다.

[추가 주행 원본 1조건](live-checkpoint-20261213T130536Z/README.md)의 독립 검증 결과를 보존합니다.

[추가 주행 원본 1조건](live-checkpoint-20261213T133440Z/README.md)의 독립 검증 결과를 보존합니다.

## 종료 기록

원본 검증 조건 53개, 새로 순위에 반영된 모델 1개입니다. [실행 원본 목록과 종료 근거](terminal-evidence.json)

[공식 순위 CSV](v2-ranking.csv) · [조건별 점수와 범위](v2-results.json)
