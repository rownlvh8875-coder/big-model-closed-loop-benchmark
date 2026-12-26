# v3.0 가상 S자 시험 구성 요소 검증

기준 커밋은 97301de04da0f933e670bd76f09e10fd9233931e입니다. [공개 P0 도로 좌표](../sdk3-v3-p0-20261210/t4-model-free.json)를 사용한 오프라인 검증입니다. 이 검증의 실제 모델 프로세스, ONNX 호출, 새 카메라 렌더는 모두 0입니다. v2.0 실행기와 점수는 변경하지 않았습니다.

[동작 검증](synthetic-stop-test.json)에서 반경 55m 도로를 초속 15m로 달리면서 조향을 0으로 두었습니다. 직진하는 차체는 13번째 스텝에 경계를 처음 넘고 22번째 스텝에 중심이 경계 밖으로 0.5m 이상 나갔습니다. 두 사건 사이의 9스텝을 보존했습니다. 이 수치는 특정 모델의 성능을 뜻하지 않습니다.

[시뮬레이션 코드](../../../bigbench/sdk3_v3_trial.py)에서 다음을 확인했습니다.

- T1 고정 속도는 초속 8m를 유지하고 통합 주행은 가속도를 반영합니다. 방향이나 도로 반경이 조건과 다르면 진행하지 않습니다.
- T2 시작 위치와 방향은 처음 한 번만 바꿉니다. 30m 전방에 첫 곡선이 있는 조건은 해당 직선이 실제 도로망에 하나로 연결되는지 검사합니다. 직선 연결 시험은 단위 시험용 입력으로 검증했고 실제 SDK3의 해당 위치와 영상 검증이 남아 있습니다.
- T3은 조향만 2스텝 또는 4스텝 늦게 적용합니다. 지연 이력이 비어 있는 첫 구간은 조향 0으로 시작합니다. 이번 구현에서 선택한 초기값입니다. 모델이 낸 값, 좌표 변환 직후의 값, 지연 후 적용값을 구분합니다. 감속과 가속은 늦추지 않습니다.
- T4는 조건별 속도와 카메라 차단 상태를 확인합니다. 계산 도중 오류가 발생하면 같은 시험 객체에서 다음 스텝을 진행할 수 없습니다.
- B6는 사진을 받은 시점의 차로 경계와 계획 경로를 같은 좌표계에 저장하고, 이동한 뒤의 차로 침범량을 기록합니다. 실제 카메라와 모델을 연결하는 작업 및 조건별 승인 검사는 별도로 필요합니다.

## 재현

저장소 루트에서 Python 3.11·NumPy 2.4.6으로 확인했습니다. [시험 기록](tests.txt)은 새 시험 7개와 기존 24개의 결과입니다.

```bash
set -eu
dir=docs/evidence/sdk3-v3-s-curve-components-20261213
tmp=$(mktemp -d)
(cd "$dir" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$dir/source.SHA256SUMS"
python -B -m unittest -v tests.test_sdk3_v3_trial tests.test_sdk3_v3_metrics tests.test_sdk3_v3_b6
python -B -m unittest discover -s docs/evidence/sdk3-v3-p0-20261210/tools -p test_p1_matrix.py -v
PYTHONPATH=. python -B "$dir/reproduce.py" "$tmp/result.json"
cmp "$dir/synthetic-stop-test.json" "$tmp/result.json"
```
