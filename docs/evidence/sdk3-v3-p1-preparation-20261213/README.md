# v3.0 P1 시험 계획의 입력 검증

이 단계는 실행 전 자료 대조입니다. 신규 모델 프로세스와 그래프 호출은 모두 0회입니다. P1은 모델 3종에 대해 각각 기본 40건과 재현 확인 4건을 상한으로 합니다. P2는 포함하지 않습니다.

[검증 코드](prepare.py)는 분석용 점수와 주행 원본을 분리합니다. 신규 대형 모델 중 공식 v2.0에서 19개 조건을 모두 검증한 모델의 점수, 통과 수, 독립 반복, 35개 프로세스와 추론 합계를 다시 확인합니다. 그중 총점이 가장 높은 후보의 35개 원본과 가중치 해시까지 대조합니다. 기준 입력은 [PR #162의 모델 목록](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/blob/927cd9c8a4ba839eed26ffae218885a14ef54c28/docs/evidence/sdk3-official-catalog-20261210/inventory.json), [PR #164](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/pull/164)의 종료 결과, [P0의 실제 카메라 검사](../sdk3-v3-p0-20261210/README.md)입니다.

[입력 시험 결과](input-validation.json)는 12월 13일의 공개 기록을 사용합니다. c5a2b4de의 19조건·35개 원본·9,096회 호출이 일치했습니다. 1조건 누락, 1조건 중복, 총점 0.01점 변경, 독립 카메라 결과 누락, 주행 해시 변경을 각각 거부했습니다. 입력 시험에서 원본을 임시로 묶은 ZIP은 읽기 검증에만 쓰며 공식 종료 자료로 사용하지 않습니다.

## 재현

커밋 9698044ba2b955d3300289c172f053f53f6ebdd1을 기반으로 작성했습니다. Python 3.11 표준 라이브러리를 사용합니다. 아래 명령은 저장소 루트에서 실행합니다.

```bash
set -eu
work=$(mktemp -d)
v2=docs/evidence/sdk3-v2-new-checkpoints-20261210
tool=docs/evidence/sdk3-v3-p1-preparation-20261213
git fetch origin refs/pull/162/head refs/pull/164/head
git show 927cd9c8a4ba839eed26ffae218885a14ef54c28:docs/evidence/sdk3-official-catalog-20261210/inventory.json > "$work/inventory.json"
git archive 580f0d53b3d6d5045abac5b01b37c7df83b52741 "$v2" | tar -x -C "$work"
(cd "$tool" && sha256sum --quiet -c SHA256SUMS)
python -B "$tool/check_inputs.py" "$work/$v2" "$work/inventory.json" > "$work/replay.json"
cmp "$tool/input-validation.json" "$work/replay.json"
```

종료된 v2.0과 독립 카메라 결과가 모두 게시되면, 해당 커밋의 v2.0 증거 폴더를 첫 인자로 넣어 다음 명령으로 계획을 생성할 수 있습니다. 중간 기록만으로 계획을 확정하지 않습니다.

```bash
python -B "$tool/prepare.py" "$final_v2_evidence" "$work/inventory.json" "$work/plan.json"
```

계획에는 카메라 검사에서 통과하지 못한 조건의 사유와 모델별 반복 번호를 기록합니다. 실행 전 별도 검증 대상은 동결 SDK3·ONNX 입력 계약, 각 조건의 실제 카메라와 도로, 가용 자원, 이전에 실행한 이력입니다. 계획 생성 도구에는 모델 실행 기능이 없습니다.

## 카메라 조건과 시험 설정 연결

커밋 894db1e7bd42be74c2a90e6848626b03d3c22ff3의 S자 시작 함수에 기존 계획을 연결할 때 T4·T6의 도로 생성 번호가 개별 조건에 없음을 확인했습니다. [연결 코드](camera_settings.py)는 두 무모델 보고서의 생성 번호 20261109를 대조하고 원본과 반복 조건에 함께 기록합니다. 속도, 도로 반경, 카메라 정합, 앞차 움직임과 끼어들기 간격도 대조합니다. 사전검사를 통과하지 못한 조건은 차단 상태를 유지합니다.

저장소 루트에서 Python 3.11과 NumPy로 `PYTHONPATH=. python -B -m unittest discover -s docs/evidence/sdk3-v3-p1-preparation-20261213 -p test_camera_settings.py -v`를 실행합니다. [시험 3개](camera-tests.txt)는 최초 T4 검사와 T6 8개 원본을 사용했습니다. 이때 차단한 T4 7개 중 4개는 아직 독립 검사를 기다립니다. 모델 실행과 ONNX 호출은 0회입니다.
