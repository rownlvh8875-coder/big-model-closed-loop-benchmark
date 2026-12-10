# 12월 10일 공식 모델 목록과 그래프 계약 검증

기존 13개 목록의 경로·바이트 수·LFS SHA-256을 이전 고정 Hugging Face 트리에서 재확인했습니다. 현재 공식 main은 `0b9d74164b782e17056581933a59d93c8f483498`이며 재귀 트리에 가중치 17개, 새 SHA-256 4개가 있습니다. 신규 가중치 4개는 공식 고정 경로에서 받아 전체 바이트 수와 SHA-256을 검증했습니다. 모델 실행과 추론은 이 단계에서 각각 0회입니다.

| 체크포인트 | 공식 바이트 | 기존 v2.0 계약 |
| --- | ---: | --- |
| 2830994e | 767,337,190 | 보류. 추가 입력 `behavior_cond` (`FLOAT [1,1]`) |
| 96459b27 | 766,137,036 | 기존 이름·형태·자료형·출력 슬라이스와 일치 |
| c5a2b4de | 766,137,036 | 기존 이름·형태·자료형·출력 슬라이스와 일치 |
| f835f455 | 766,224,136 | 기존 이름·형태·자료형·출력 슬라이스와 일치 |

지원 대상은 기존 모델의 단일 FRD→FLU 좌표 변환을 그대로 적용합니다. 보류 모델에서 새 입력의 값이나 의미를 가정하지 않았습니다. 명세에는 실제 그래프 입출력을 기록했고 기존 로더에서 읽을 수 없는 명세는 `model_specs/inventory/`에 두었습니다. 정적 검사는 실제 카메라로 주행했음을 의미하지 않습니다.

- [전체 공식 목록](inventory.json) · [새 모델 CSV](candidates.csv) · [정확한 입출력 명세](graph-io.json)
- 모델은 공개 공식 경로에서 내려받습니다. 저장소에는 가중치 대신 경로·크기·해시와 메타데이터만 있습니다.
## 재현

아래는 저장소 루트에서 고정 트리와 가중치 메타데이터를 새 작업 폴더에 받는 명령입니다. Python 환경에 ONNX·NumPy가 필요하며 모델 주행은 실행하지 않습니다.

```bash
repo=$PWD
scratch=$(mktemp -d)
mkdir "$scratch/census" "$scratch/weights" "$scratch/specs"
cp "$repo/docs/evidence/sdk3-official-catalog-20261210/tools/"*.py "$scratch/census/"
ln -s "$repo" "$scratch/repo"
cd "$scratch"
python -B census/inventory.py --revision 0b9d74164b782e17056581933a59d93c8f483498
python -B census/receive.py new
python -B census/receive.py historical
PYTHONPATH="$repo" python -B census/register.py "$repo" specs
```

## 기존 여섯 모델 명세

e0623b24, Fairy Tale 2, Cinque v2, Cinque v3, Mountain Dew, Cheddar의 공식 ONNX 전체 바이트·SHA-256과 그래프 입출력을 대조해 명세를 추가했습니다. 이번에는 기존 모델을 주행시키지 않았습니다. 각 명세는 기존 공개 평가 구분을 보존하며 Cheddar는 기존 소형 참고 결과로 연결합니다. [기존 모델 명세 확인 기록](historical-specs.json)
