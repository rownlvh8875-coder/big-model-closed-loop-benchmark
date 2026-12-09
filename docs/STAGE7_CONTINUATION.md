# Stage 7 continuation — verified results, renderer cause still open

## 2026-12-09 KST · 원본과 후속 재현성 기록 대조

시작 기준은 `main`과 연구 릴리스 `v1.0.0`의 `5821708355f4abfd97004f0c08231ad36c366c52`입니다. 이 문서 아래의 체크포인트는 당시 기록입니다.

### PR #15와 Actions 원본 보존 범위

PR #15는 검증한 최종 HEAD `f1dc88d476942de05f913cbc828a5fa5912e78a3`에서 기존 `main`에 `0c678facbf72c269c2453f472e64d8192b70d675`로 2026-11-11 KST에 병합됐습니다. 현재 API에서 최종 HEAD의 체크 9개 성공을 확인했습니다. 당시 병합 직전 기록에는 미해결 리뷰 없음과 원본 ZIP 검산이 남아 있습니다. 실행 `42927840424`의 HEAD는 그보다 앞선 `8a69c334dd6ca1dff20b13e5873368383c2b8da2`입니다. 네이티브 4개 작업과 독립 집계 1개가 성공했습니다. [PR #15 최종 검증](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/pull/15#issuecomment-6783307935) · [Actions 42927840424](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/actions/runs/42927840424)

병합 전 ZIP 5개의 크기·SHA-256, 서로 다른 네이티브 프로세스 32개와 독립 집계의 일치를 확인했습니다. 현재 Actions API는 이 실행과 `42924910245`에 아티팩트 0개를 반환하고, 각 집계 아티팩트 `13816160190`과 `13813004995`의 ID 조회는 HTTP 404입니다. 그래서 이번에는 저장소에 보존된 집계·픽셀 기록과 GitHub 작업 상태를 대조했습니다. [당시 ZIP 10개 해시와 25개 변경 픽셀](STAGE7_RGB_SCHEDULER_FINDINGS.md)

| 고정 자세 실험 42927840424 | 원본 Road / Wide RGB | 변환 Road / Wide RGB | I420 |
| --- | --- | --- | --- |
| 순차 촬영 · PSSM 원본 | 33/40 · 34/40 | 33/40 · 36/40 | 29/40 |
| 두 카메라 묶음 촬영 · PSSM 원본 | 40/40 · 40/40 | 40/40 · 40/40 | 40/40 |
| 순차 촬영 · PSSM 태스크 제거 | 40/40 · 40/40 | 40/40 · 40/40 | 40/40 |
| 두 카메라 묶음 촬영 · PSSM 태스크 제거 | 40/40 · 40/40 | 40/40 · 40/40 | 40/40 |

32개 프로세스는 고정 자세 렌더링 시험이며 ONNX 추론은 0회였습니다. 묶음 촬영은 태스크 진행 순서를 바꿨고, PSSM 태스크 제거는 렌더러 개입입니다. 원본 ONNX를 실행한 `42924910245`는 별도 8개 공식 모델 프로세스, 96스텝, 엄격 반복 0/4입니다. 네 조건의 원본 RGB 최초 차이는 2스텝의 Wide 1픽셀 / Road 8픽셀 / Wide 3픽셀 / Road 13픽셀이고, I420 최초 차이는 각각 6/2/6/2스텝입니다. 계측 없는 원본 재검증 `42900493535`에서도 0/4였으며, 최초 차이는 2/3/2/2스텝입니다. [RGB 원본 관측](STAGE7_ORIGINAL_RGB_PIXEL_PROBE.md) · [계측 없는 원본](STAGE7_ORIGINAL_MDV3_RECHECK.md)

### 깊이 경합의 확인 범위와 기존 공식 시험 검산

후속 무수정 SDK3 행렬의 20261110 좌→우에서 직전 6스텝의 카메라·행동·상태가 일치했습니다. 7스텝에는 같은 진입 자세에서 Road 원본 RGB 한 픽셀이 먼저 갈라졌고, 그 스텝의 변환 Road RGB·I420 입력·행동·재귀 상태도 달라졌습니다. Wide 원본은 8스텝에서 처음 갈라졌습니다. 행동 적용 뒤의 7스텝 위치 차이는 7스텝 영상의 선행 원인으로 사용하지 않습니다. [원본 관측군과 대조군](STAGE7_SDK3_RGB_FORENSICS_RESULT.md)

Mesa softpipe의 후속 단일 픽셀 진단에서 Road 7스텝 `(596, 494)`의 지형과 도로 구조물의 D24 깊이 표현이 동일했습니다. 원래 `GL_LESS`에서 해당 깊이 한 점을 분리하자 28개 이미지의 대조에서 이 한 점만 `[167, 163, 158]`에서 `[199, 187, 0]`으로 바뀌었습니다. 이 실험은 해당 픽셀의 깊이 경합을 확인했습니다. 초기 25개 변경 픽셀 전체의 인과관계, 물리 GPU, 다른 MSAA 샘플 수와 계측 없는 원래 드로우 순서 전체는 검증 범위에 포함되지 않습니다. [한 픽셀 실험 원본 요약](evidence/sdk3-renderer-completion-01/depth-mechanism-03/target-depth-cause.json)

저장소의 양쪽 실행 JSON 16개에서 기존 정확 비교기를 다시 실행했습니다. 아래 분모 48은 네 조건의 12스텝을 쌍으로 비교한 수입니다. 각 행은 서로 다른 기존 시험의 독립 프로세스 8개·96회 추론을 나타냅니다.

| 공식 MD-V3 기존 시험 | 원본 Road / Wide | 변환 Road / Wide | 실제 `new_img` | 행동 / 재귀 | 엄격 반복 |
| --- | --- | --- | --- | --- | --- |
| 무수정 SDK3 softpipe | 42/48 · 43/48 | 42/48 · 43/48 | 42/48 | 42/48 · 42/48 | 3/4 FAIL |
| 지형 그리기 우선 후보 softpipe · 44115577232 | 48/48 · 48/48 | 48/48 · 48/48 | 48/48 | 48/48 · 48/48 | 4/4 PASS |

후보는 두 RGB 카메라의 지형 태그 그리기 순서를 바꾼 별도 실행입니다. 후보의 Actions `44115577232`는 실제 작업 4/4 성공입니다. Cloud의 직접 ZIP 요청은 HTTP 403이었고, 공식 GitHub 연결 경로로 원본 ZIP 4개를 수신했습니다. 현재 API의 크기·SHA-256과 일치하는지 확인한 뒤 원본 실행·종료·소유권 기록을 대조하고 기존 검증기로 8개 프로세스·96회 추론·엄격 4/4를 재계산했습니다. [후보 공식 시험](evidence/sdk3-renderer-completion-01/official-model-cohort-01/README.md) · [수신 ZIP 검증](evidence/stage7-continuation-20261209/candidate-zip-verification.json) · [두 코호트 검산](evidence/stage7-continuation-20261209/historical-rescore.json)

확대 시험은 범위별로 다릅니다. [별도 Both+unsorted 후보 확대](STAGE7_MDV3_WORLD_FRAME_EXPANSION.md)는 카메라 위치·램프·160스텝에서 12/12였습니다. [지형 우선 후보 Full-S](evidence/four-validation-20261118/README.md)는 반복성 4/4, 경로 완주 0/4, 8개 프로세스·554회 추론입니다. 가상 카메라 기하와 원본 이미지의 변환 정합성을 확인했으며, 실측 광학·해당 모델의 하드웨어 GPU/MSAA·CARLA 교차검증은 확인되지 않았습니다.

### 신규 llvmpipe 카메라 A/B · 렌더링 동등성 불충족

20261110 좌→우에서 기존 일곱 카메라 자세를 순서대로 새로 렌더링했습니다. 순서는 원본 0 → 지형 우선 0 → 지형 우선 1 → 원본 1입니다. 네 실행은 동일한 동결 이미지·SDK3·원본 카메라 소스 위에서 각기 별도 Docker/Panda/Xvfb로 실행됐습니다. Mesa llvmpipe, Road→Wide 순차 촬영, 원래 PSSM·Chase 및 14개 태스크 프레임을 유지했습니다. 원본 RGB 56장을 제한된 크기로 읽어 해시를 대조했습니다. 네 컨테이너와 Xvfb는 모두 종료 코드 0으로 정리됐으며, 공식 모델 프로세스·ONNX 추론은 모두 0입니다. [실행 계획과 순서](evidence/stage7-continuation-20261209/plan.json) · [픽셀 및 입력 검산](evidence/stage7-continuation-20261209/ab-result.json)

| 비교 | 정확히 일치한 원본 RGB | 표적 밖 변경 픽셀 합계 | 최대 RGB 채널 차이 | 변환 RGB 정확 일치 | I420 정확 일치 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 원본 0 ↔ 원본 1 | 14/14 | 0 | 0 | 14/14 | 7/7 |
| 후보 0 ↔ 후보 1 | 14/14 | 0 | 0 | 14/14 | 7/7 |
| 원본 ↔ 후보 4개 교차 비교 각각 | 5/14 | 24 | 51 | 7/14 | 1/7 |

교차 비교의 최초 차이는 1스텝 Road `(254, 363)`의 `[192, 183, 130]` → `[196, 185, 91]`과 Wide `(544, 352)`의 `[97, 100, 61]` → `[83, 90, 26]`입니다. 네 교차 비교에서 좌표와 채널값이 같았고, 두 변화 모두 과거 태스크 시계 관측의 저장 픽셀과 정확히 같습니다. 개별 변경 픽셀의 깊이·소유자와 과거 관측에서 변화가 발생한 원인은 이 시험에서 측정하지 않았습니다. [과거 RGB/I420 관측](STAGE7_ENGINE_CLOCK_PIXEL_FORENSICS.md) · [과거 PSSM·Chase 경계 관측](STAGE7_RENDERER_TASKS_SEALED_RESULT.md)

기존 깊이 진단 표적 `(596, 494)`는 네 실행 모두 `[136, 126, 70]`이었고, 첫 6스텝의 원본 12장 역시 어느 실행에서도 softpipe 기준과 해시가 일치하지 않았습니다. llvmpipe에서는 과거 표적의 색 분기를 재현하지 못했으며 지형 우선 적용의 효과가 그 표적 한 점으로 제한되지 않았습니다.

같은 조건의 별도 두 위치 카메라 프로브에서 측정한 렌즈값과 NumPy 2.4.6·OpenCV 5.0.0을 사용해 저장된 RGB로 512×256 캔버스와 `(2,6,128,256)` uint8 I420 텐서를 재계산했습니다. 네 교차 비교에서 차이가 난 텐서 원소 수는 스텝 순서로 `14, 0, 5, 5, 8, 9, 5`이며 최대 값 차이는 12입니다. 1스텝의 14개 차이는 전부 Wide 입력에 남았고 Road 쪽은 I420에서 일치했습니다. 이 수치는 오프라인 입력 전파를 보여줍니다. 모델의 실제 `new_img` 호출, 출력, 재귀 상태, 피드백 주행은 이번에 측정하지 않았습니다. [렌즈 원본 기록](evidence/four-validation-20261118/actual-02/20261110-s_curve_left_right/probe.json)

### 현재 판정과 이어서 검증할 항목

**원본 MD-V3 엄격 반복성 FAIL · 7단계 미완료.** 지형 우선 후보는 제한된 softpipe 공식 12스텝 시험에서 4/4 PASS이며, 새 llvmpipe A/B는 원본과의 RGB·I420 동등성 조건을 충족하지 않았습니다. 원래 렌더링과 동등하다고 판단해 후보를 원본 평가에 채택할 근거는 없습니다. 이번에는 기존 렌더러·모델 코드나 판정을 바꾸지 않았습니다.

[첫 Windows CI](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/actions/runs/48213566271)는 깊이 1의 체크아웃에 고정 소스 `f3928dd791677e6e22bddf48b610eb8df0633a81`이 없어 SHA-256 회귀시험에서 실패했습니다. 해당 검사를 실행하는 Windows 계약과 Linux 전체 테스트의 checkout에 전체 이력을 지정했습니다. 비교 대상 해시와 판정 기준은 그대로 사용합니다.

먼저 유효 샘플 수와 깊이 버퍼 상태를 기록하는 작은 canary로 llvmpipe의 관측 경로를 자격 확인합니다. 그 뒤 동일 자세의 Wide `(544, 352)`를 우선 대상으로, Road `(254, 363)`를 대조 지점으로 잡고 실제 드로우·깊이·최종 RGB를 연결합니다. 계측 없는 원본·후보 쌍도 함께 보존합니다. 특정 깊이 경합이 확인될 때 변경 범위를 제한하는 후보를 검토할 수 있습니다. 두 카메라의 전체 원본·변환·I420 바이트를 동일 기준으로 대조하고 원본 동등성 자격을 충족한 뒤 새 공식 4조건을 시작합니다. 기존 요청과 실험 결과는 원래 소스·실행 ID로 유지합니다.

이번 Cloud 원본은 `/workspace/stage7-priority-ab-20261209.pRZM4q`의 `plan.json`, `reference.json`, 네 실행 폴더의 `SHA256SUMS`, `manager.exit`, `offline-i420-final/ab-result.json`에 보존했습니다. 원본의 SHA-256을 확인한 후 같은 이미지 라이브러리에서 새 출력 경로로 검산합니다.

```sh
python -B -m scripts.compare_sdk3_priority_ab \
  /workspace/stage7-priority-ab-20261209.pRZM4q /새-출력/ab-result.json \
  --lens-receipt docs/evidence/four-validation-20261118/actual-02/20261110-s_curve_left_right/probe.json
```

## Current checkpoint (2026-11-14 19:51 KST — actual sealed renderer callback C and ABBA accepted)

Source62dc0ab2230339eb0cae9519ba3bb7ab59722e2d/Draft100:280pins/261old+
reviewedobserverbytes unchanged;15focused/full1252testsPASS7skip112.724s,
freshsourceC0I0M0 and4exactsourceCIjobsSUCCESS. New C51b5e2f0f6337f44a13ed4278946a2bae28875ff
soleCrequest then genuineclosedC/successupload/terminalseparateattestor/root+fresh
raw ACCEPT whilehostheld; livehostrechecked before distinct Acontrol8643b72e114cd1d117630433706d1df3098b0511
soleArequest. Actualcheckout remainsC. Unique workflow418206888/run43584877011/
attempt1 andhost132417101877/attestorSUCCESS. FullC/Aidentity/lease match AMD9V45/
119flags/[0..3]/MemTotal16760332288/image006. C1provider6pairs1824namedgetters;
A4closedproviders24pairs3936; total5/30/5760spentremaining0. Commonclocks/Texture
ONeveryarm, callbackOFF0/ON0/ON1/OFF1. C/AoriginalZIPs/root+freshreplayaccepted,
all30raw→canvas→derivedI420/48+96callbackstates/6comparisons/inventory/permit/
3TARsperphase/cleanup/OOM0/boundedmembers verified.4GiBpeakNOTRSS/headroom.
C64.301phase/153.206op; A223.641phase/284.645op/346.163control/630.808fullseconds;
finish19:34:29.343206KST. OFF0vsothers35raw+canvaspixels, firstwide1/I4201;
ON0/ON1/OFF1identical. Cvs eachONcall2samefullsampledCPUstate/order/counts/Texture
butwide(544,352)RGB97/100/61→83/90/26.2comparisonrows/1transition, timesdiffer.
[Result](STAGE7_RENDERER_TASKS_SEALED_RESULT.md),
[authority](evidence/STAGE7_RENDERER_TASKS_SEALED_01_RESULT.json),
[proofindex](evidence/renderer-tasks-sealed-01/proof-index.json),
[ledger](STAGE7_RENDERER_TASKS_SEALED_LEDGER.md).
Next: separate CPUshaderinput→GPUshadow/HDR/resolve→RAMassociation investigation,
newsource/allowance/independentobservercontrols. No justifiedrendererfix/current
GPUframe/neutrality/uniquecause/model/geometry/optics/fullSproof. Officialmodel/ORT0;
strict0/4FAIL/Stage7INCOMPLETE; no consumedrequest retry/mainmerge/Cloudpublication.
FinalevidenceDraft/exactHEADCI authority lives in PRbody and outputcloseout receipt.

## Previous checkpoint (2026-11-14 18:08 KST — bounded renderer task observer/source preparation)

New renderer_task_callbacks + renderer_task_binding preserve261frozen producer
paths; no native/provider/getter/model/ORT/GL execution or new request/workflow.
Profile exactPSSM/Chase code+self only during each original taskMgr.step, bind
camera call through frozenclocktrace, finite copiedpose+2splitMVP, task.contnormal
return, OFFeventsnull,12step/48snapshot/256KiB caps. Getterbudget35namedmethods/
snapshot (1680/process); privatecopies/indexing separate, notallC++APIcalls.
Retainedheadlesswheel72968610B/f949e89f matches acceptedimage006manifestf81fa5be
for4completePythonfiles/ASTranges, codeexecuted0.27newtests + reviewregression1;
focused51PASS, full1237tests/7skip/122.515sPASS. FreshreviewC0/I1/M0; RT-I1caught
malformedclockrowstickyfailurefixed once RED4subcases→GREEN, no rereview.
[Result](STAGE7_RENDERER_TASK_BOUNDARIES.md),
[sourceaudit](evidence/RENDERER_TASK_BOUNDARY_SOURCE_AUDIT.json),
[review](evidence/RENDERER_TASK_BOUNDARIES_01_REVIEW.md),
[ledger](STAGE7_RENDERER_TASK_BOUNDARIES_LEDGER.md).
ActualnativeNOT_RUN; next is separate sealed producer/schema/sourceclosure/new
allowance/lifecycle composition beforecanary. Original03allowance0; strict0/4FAIL,
Stage7INCOMPLETE/geometry/optics/fullS unchanged. OwnDraft/exactheadCI authority is
retained in the branch Draftbody and output/stage7-renderer-task-boundaries-01/closeout.

## Previous checkpoint (2026-11-14 17:18 KST — saved03 clock/pixel analysis)

Pinned original03 ZIPs independently rehashed; all261 producer files match frozen
source60f6d7f/current bytes. CPU-only reconstruction of30pairs/60rawframes passed;
no download/extraction/native/provider/getter/GPU/ORT/official-model work. Raw logical
retention104806080B/128MiB; report264966B/2MiB. C vs eachON has4same numeric count+
Texture signatures with differentRGB (calls4/8/11/12); ON0/ON1 all12RGB equal despite
different times. This is descriptive, not physical-frame identity or a clock cause.
Full per-pose/camera RGB states3/3/2/2 retain broad first captures. Six-capture
OFF0→ON0 copied-array subset study:16total subsets, first raw2 is lost at I420,
first I4203 differs14values/+43;4 reverses14/-43;5road3pixels→5values/-21.
All saved endpoints exactly reconstructed. No real model input association or fixes.
[Result](STAGE7_ENGINE_CLOCK_PIXEL_FORENSICS.md),
[CPU report](evidence/STAGE7_ENGINE_CLOCK_PIXEL_FORENSICS_03.json),
[ledger](STAGE7_ENGINE_CLOCK_PIXEL_FORENSICS_LEDGER.md).
Source/review/full-suite/CI closeout recorded in the result as completed below.
strict0/4FAIL/Stage7INCOMPLETE/geometry/optics/full-S unresolved; original03 allowance0.

## Previous checkpoint (2026-11-14 16:40 KST — original native camera C and ABBA accepted)

Newsource60f6d7fbadf9c0cdbeb087f6452d7b07ea77abd5/Draft96 preserves248oldfiles/
261pins;31focused/full1199testsPASS/7skip102.717s/source4exactCIjobsSUCCESS.
Freshsource reviewC0I0/newM0, inheritedHV-M1numeric/HV-M2peer deferred.
Explicitphasecaps C129files256entries/A256files512entries/192MiB unchangedbytes;
legacypercase129guard/consumed02source/failure unchanged. Sole03run43571004531/
workflow418107188/attempt1completedSUCCESS;host132375169212/attestor132375169062
SUCCESS. Cfd57f5efab90c7b410b699250a47603f364aace5 acceptedclosed6pairs/root+fresh/
completedattestor whileheld; onlythen directchildAcontrol498647977af799ba0b765440d44985565eee7d13
adds separateArequest, actualproducercheckout staysC. FullC/Aidentity/lease equal:
Intel6973P-C/118flags/[0..3]/MemTotal16759304192/image006/kernel/engine/env/resources.
All4ABBAchildren24pairs/6comparisons/controllerexit0/cleanup/source261/inventory/
prefix/env/TAR/CG and boundedmembership root+freshACCEPT. A170files198entries,
FINAL65449553B within192MiB; prepersist65446270B separatelyscoped. No OOM;
peak4GiBaggregateNOTRSS. C+A5providers/30pairs/528getters spent/0remain.
ON0/ON1/OFF1 bit-identical; firstOFF0differs35of8559936aggregatepixels, firstroad2/
I420first3; descriptive/no causalclock/GPUfreshness/neutrality/opticsproof.
[Result](STAGE7_ENGINE_CLOCK_HELD_ABBA_V3_RESULT.md),
[authority](evidence/STAGE7_ENGINE_CLOCK_HELD_ABBA_03_RESULT.json),
[ledger](STAGE7_ENGINE_CLOCK_HELD_ABBA_V3_LEDGER.md). Nativecameraexperimentaccepted;
officialmodel/ORT0, strict0of4FAIL/Stage7INCOMPLETE/geometryfullSunknown unchanged.
No oldquota/retry/mainmerge/Cloud/registrypublication.

## Previous checkpoint (2026-11-14 15:34 KST — held C accepted; four-case diagnostics rejected at final member cap)

Newsourcebee8072aa01d570a546ea709aa01103f069cf07f/Draft94 preserves235oldfiles/
248pins;23focused/full1168testsPASS/7skip/109.862s and4exactsourceCIjobsSUCCESS.
Freshsource review C0/I0/M2; HV-M1numeric/HV-M2peer gaps explicitlydeferred.
Run43565472170/workflow418069748/attempt1 is soleheldworkflow, actualproducer C
23d3dbc85202c307546876645941e513cb7e567b. Genuine closedC+successfulCstep/upload+
terminalSUCCESSattestor+root/fresh accepted6pairs while workflowhostinprogress,
neverwholeworkflowcompletion. Onlythen directchildAcontrol5ea6152755f348609d6a29f5b8b6eecf6ee9bde4
added separateArequest. Actualcheckout remainedC; fullC/Aidentity/lease matched.
All4OFF0/ON0/ON1/OFF1children exit0/reaped/groupgone/providerclosed/24pairs,
6comparisons recomputed. Final frozen _members rejected170files/65433113B at
129-filecap (not192MiBbytecap), reproducedCPU. Workflow/phaseFAIL,containerexit1/
OOMfalse,no successfulcontroller. Root+fresh ACCEPT authenticfailure and4case
CPUdiagnosticsONLY. C+A5providers/30pairs/528getters consumed/remaining0/no retry.
ON0/ON1/OFF1 rawcanvasI420identical; initialOFF0differs65aggregatepixelsof8559936
(6rawwide+59canvaswide), descriptive/no causalclockproof. SameAMD7763/fullflags/
affinity[0..3]/MemTotal16760344576/image006. Peak4GiBaggregate/OOM0/NOTRSS.
Next distinctsource needs explicit4case+metadata member/traversalbudgets, retaining
legacy129guard and consumedrequests; no model/main/Cloud/registrypublication.
[Result](STAGE7_ENGINE_CLOCK_HELD_ABBA_V2_RESULT.md),
[authority](evidence/STAGE7_ENGINE_CLOCK_HELD_ABBA_02_RESULT.json),
[ledger](STAGE7_ENGINE_CLOCK_HELD_ABBA_V2_LEDGER.md). Strict0/4FAIL/Stage7INCOMPLETE.

## Previous checkpoint (2026-11-14 14:46 KST — held-host campaign rejected queued API snapshot)

New retained-host source5ab516cb4b52b40b589b97257604fc02487de1cd/Draft92 preserves
all223old producer files and qualifies235pins;16focused/full1145tests PASS/7skip,
103.435s and4exact sourceCIjobsSUCCESS. One fresh source review C0/I0/M1; permit
parentUUID Minor reproduced and fixed once, no rereview. Sole Crequest child
01ca6198d90f3624546b3a28c43507007b6d2354 ran43563102068/workflow418051491 once.
Both native-host132350924448 and canary-attestor132350924625 failed at
producer-authentication: actual HTTP200live-run snapshots queued, strictgate
requires in_progress. C1.188167454s/attestor1.174286242s. No Cacceptance,
attestation/Acontrol/ABBA/sixcomparisons. Root+fresh ACCEPT original terminal
failure only; source-backed0load/container/provider/getter is not OSattestation;
originalgenericbounds[0,4] untouched. No retry/remainingallowance/model/publish.
Next distinct source must bound successful pending-status observation then still
require actual in_progress; exact backend/proxy/cache cause and native feasibility
remain unknown. [Result](STAGE7_ENGINE_CLOCK_HELD_ABBA_RESULT.md),
[authority](evidence/STAGE7_ENGINE_CLOCK_HELD_ABBA_01_RESULT.json),
[ledger](STAGE7_ENGINE_CLOCK_HELD_ABBA_LEDGER.md). Strict0/4FAIL/Stage7INCOMPLETE.

## Previous checkpoint (2026-11-14 13:27 KST — new canary accepted, ABBA host gate rejected)

New campaign02 source4f667825b2c4b913ed89328937bbccfd7139349f/Draft90 actually
completed C43555898389/job132328552158/artifact14098196994 at activation
adcb489f39d812544155a976eca4895aed26f561. Root+fresh original acceptance verified
223pins/both inventories+prefix/env/actual host+affinity+memory/6raw→canvas→I420pairs/
12RAM/12task/24Texture/48clock/144getters/provider1closed1/cleanexit.4GiBaggregate
peak/OOM0/NOTRSS. Source1129tests/7skipPASS94.807s and4exact CIjobs PASS.

Only after genuine fresh Cacceptance, request-only direct-child A2981d89a17b2e1339be378db560960f6a4cc2729
ran43556701512/job132331060583/artifact14098023319. WholeAfailed at exact host
identity before image load/container/native start: Ccpu9V45/119flags vs A9V74/
102flags. Remaining identity including kernel/engine/image/affinity/MemTotal
matched. Root+fresh independently authenticated this FAILURE, not an ABBA dataset.
Original generic bounds[0,4] stay unchanged; source-backed pre-native conclusion
is not OS forensic attestation. Fourcases/sixcomparisons NOT_RUN; no retry,
remaining allowance reuse or gate relaxation. Earlier01prestart2100>1800failure
was preserved and only new02budget narrowed to1800; old215source bytes unchanged.

Details: [actual result](STAGE7_ENGINE_CLOCK_SEALED_ABBA_RESULT.md),
[final authority](evidence/STAGE7_ENGINE_CLOCK_SEALED_ABBA_02_RESULT.json),
[initial ledger](STAGE7_ENGINE_CLOCK_SEALED_ABBA_LEDGER.md),
[timeout/actual-result ledger](STAGE7_ENGINE_CLOCK_SEALED_ABBA_TIMEOUT_LEDGER.md).
Evidence HEAD is not executed source. All actual source/activation/request/ZIP/API/
originals/oldreview histories retained; original root-stage freshflagsfalse are
unchanged, separate final receipts record actual fresh acceptance.

Next priority: new same-host execution lifecycle that can complete C and genuine
root/fresh original acceptance before A while preserving source/provenance/full
identity gates. No fleet provisioning, gate relaxation, new native operation or
old01/02/unusedcase replay is authorized by these consumed requests. Design/test/
review a distinct protocol/source/budget and then new C/Arequests. Scientific
strict0/4FAIL, expandedNOT_RUN, geometry/optics/fullSunknown, Stage7INCOMPLETE,
native officialmodel/ORT0, mainunmerged/Cloudandregistryunpublished remain.

## Previous checkpoint (2026-11-14 11:53 KST — sealed native camera canary accepted)

New sealed image006 actually ran the original MetaDrive camera/engine-clock
canary. Run43548412476/job132305005643/attempt1 SUCCESS at source
`4d0372201b29d993c7c74b77bc95f59fc146563e`, activation
`6fef49ae763ba386a2677484f491f2a994712c98`. Original artifact14095151728/
338901808B/SHAea391fa87f421f838b5424f6b32c34b19990c53c247a954bb55e2c726e44458b.
Root and one fresh independent original-byte reviewer accepted205sourcepins,
bothinstalledinventories/prepostenv/resource/selection identities and6raw→canvas→
derivedI420pairs/12RAM/12task/24Texture/48clock/144getters, provider1/1 and clean
exit/reaping.4GiB cgrouppeak,OOM0, NOTRSS; old04OOMunproven. Full1108tests/7existing
skips and4exactsourceCIjobs pass. Details and all failure/cost history:
[result](STAGE7_ENGINE_CLOCK_SEALED_NATIVE_RESULT.md),
[continuation ledger](STAGE7_ENGINE_CLOCK_CONTINUATION_LEDGER.md),
[final authority](evidence/STAGE7_ENGINE_CLOCK_SEALED_NATIVE_06_RESULT.json).

Earlier checkpoints below are historical, not current blockers to image/native
readiness. Preserve all consumed native01–06/oldrequests/imageinputs/raws and
producer bytes; no old rerun or unusedbudget reuse. Current source is canary-only.
Next is a separate new source/protocol/budget containing newcanaryC and directchild
ABBAA, with root+fresh Cacceptance before A and exact actual C/Ahost/image/engine/
env/resource identity. Do not loosen that identity or use current06/old4cases as
authorization. Official model/ORT0in nativecanary; strict0/4FAIL, expandedNOT_RUN,
geometry/optics/fullSunknown and Stage7INCOMPLETE remain. No mainmerge or Cloud/
registry publish. No claim of GPUfence/freshness/neutralobserver or actualgraphfeed.





## Previous checkpoint (2026-11-13 — source-only probe FD correction; real network preflight remains blocked)

Separate fix/engine-clock-builder-probe-fd from evidencea103c1e corrects only latent PF1: capability_probe now preserves both verified root/build descriptors, matching target launch. An actual trusted host Python fstat child through real capture/Popen proves both device/inode identities; metadata stubs do not run bubblewrap or create namespaces. Behavioral RED→GREEN1/0.029s, new-builder90/1.355s/full816/69.171s PASS/7optional skips. Fresh review of this separate delta/final CI are recorded in its own audit/PR; original source review/fix pass and actual producer remain distinct.

See [source-only FD result](STAGE7_ENGINE_CLOCK_BUILDER_PROBE_FD.md). No actual namespace/target retry/new request/privilege fallback. Request01/producer78deaec/run43389231348/artifact14019513519 stays consumed terminal loopback RTM_NEWADDR/EPERM; PF1 occurs later and is not its cause. Evidencea103c1e DraftPR51 exact CI4PASS/815unit7skip+1SMALL each/artifacts0. All45workflow bytes, request/registration/result/binding/audit/raw/workspaces unchanged. Source-only correction cannot prove supported backend or a built wheel/full lock/image/native readiness. Old16refsnull/native0/strictFAIL/expandedNOT_RUN/ABBAterminalFAIL/geometry-optics-fullS/Stage7INCOMPLETE remain; no main merge/Cloud publish. Earlier checkpoints historical.

## Previous checkpoint (2026-11-13 — provider-free preparation terminal network-namespace failure)

Actual producer78deaec1a3158889f0f90ede159b9466bfc9b194/requestbuilder-20261113-01/run43389231348/job131764894606/workflow417016407/attempt1 terminated at trusted-host true namespace preflight. Pinned helper0.12.0, mandatory options, owned256MiBtmpfs and measured91974352896Bhost free space passed; loopback RTM_NEWADDR returned EPERM.61Bstderr hash matches pinned network.c182 public source/errno text exactly, without replay; exact host policy cause unknown. No component transport/target launch/staging/bootstrap/build/smoke occurred. Request consumed/no retry/fallback; no wheel/full lock/image readiness/native admission. See [actual result](STAGE7_ENGINE_CLOCK_BUILDER_PREPARATION.md) and new registration/result/binding/audit.

Original artifact14019513519/582689B/SHA977a9e8c is API-bound; all5ZIP files and120nested entries(91files/27dirs/2links/1241638regularB) plus source/helper bytes and gzip/TAR tail independently checked. Original API/log/result archives/extraction retained. Active preparation branch remains78deaec, later evidence uses a separate branch; old44workflows unchanged/total45. Sourceb0bfc46 DraftPR50 exact CI4PASS(815unit/7skip+1generatedSMALL per event)/artifacts0. Additional latent PF1 omits build FD in preflight pass_fds; it occurs later than observed network failure and needs a separate source-only regression/fix, not an old-request replay. M6/M7 still deferred. Old16refsnull/nativebudget0/strictFAIL/expandedNOT_RUN/ABBAterminalFAIL/geometry-optics-fullS/Stage7INCOMPLETE/main48e79a7 unchanged, Cloud unpublished. Earlier checkpoints historical.

## Previous checkpoint (2026-11-13 — bounded builder source and fixtures implemented; remote operation follows review)

Branch `feature/engine-clock-builder-staging`, base PR49/`565bc7a124b35eaeee2f209185b8aad11e10f1b8`. New nofollow staging/open-FD verification, fixed namespace launcher/owned offline driver, strict progressbar wheel validator and one-use remote source/request protocol are implemented. Combined new fixtures74PASS/1.138s; full CPU800PASS/67.441s,7optional skips. Real metadata only compiled52sources/13046source entries/12722staged nodes/351862567file bytes/8570052serialized bytes; no actual candidate staging/execution yet. Local trusted-true probe failed readonly UID mapping, not target code. See [builder source result](STAGE7_ENGINE_CLOCK_BUILDER_STAGING.md) and audit for source/review/final/CI distinctions.

Qualified fix: fresh review96e97dc C0/I5/M2; all5Important accepted/closed in one TDD pass9aaca760, no independent rereview.88focused/814full CPUtests PASS/7optional skips. Actual named source unpack is snapshotted before metadata/build and per-file before/after maps persist; canonical link semantics reject ambiguity. Verified host tmpfs FD retains the sole256MiB writable tree for bounded available-workspace preservation (outer1GiB). M6review-SHA external binding/M7reusable deadline maximum remain deferred. No downloaded code/local mount executed. Exact final source CI precedes separate remote registration.

Existing44workflows remain byte-identical; only an inactive JSON template is added. After whole-branch source review/basic CI, continuous authorized work proceeds into a separate plan registering exact source closure and a unique provider-free remote request. Ubuntu24.04 primary host setup uses pinned bubblewrap0.12.0 because packaged0.9 lacks mandatory --ro-bind-fd; unsupported namespace/quota or a failed build stays terminal with no fallback/retry. Old requests remain consumed. New request transport of immutable public inputs is not an old operator/science replay. Old16image refsnull/nativeallowance0/Task3incomplete, strictFAIL/expandedNOT_RUN/ABBAterminalFAIL/geometry-optics-fullS/Stage7INCOMPLETE remain. No Cloud publication/main merge/native/model/ORT/GL/default/clock run. Earlier checkpoints historical.

## Previous checkpoint (2026-11-13 — signed Ubuntu package inputs and static ELF coverage verified)

Branch `evidence/engine-clock-os-library-inputs`, base PR48/`82156fe621339722ef687fb95d925aeb41968bef`. Metadata source `b5fa7a1ec90f4503806765ce6346f107ee2ae00c` verified3Ubuntu InRelease signatures/6index hashes at snapshot20261113T000000Z and task-local file-only/empty-state APT3.0.3 simulation selected46debs/13,570,700published bytes. Payload source `cf479f0e62a61fa319f3d0a3c3507fbc3d3f9268` acquired all46once, actual SHA256/size matched, allHTTP200/TLS0/redirect0/retry0. Both requests consumed/no rerun; original metadata49files23,177,543B/deb140files13,996,650B retained. Metadata51.423935s/payload35.694546s, not installed/runtime evidence. Local trusted=yes is only independently GPG/hash-verified file metadata, no system source/config/install changes.

See [OS/library result](STAGE7_ENGINE_CLOCK_OS_LIBRARY_INPUTS.md), signed source metadata/plan/receipts/package-control member manifest/static coverage/new inactive binding. Static final6.173919s/data2480+control270descriptors/412uniqueELFs incl81Python sources;510DT_NEEDED/15PT_INTERP basename candidates, unresolved/ambiguous SONAME0/missing version labels0. This is candidate static coverage, not actual loader/symbol/ABI execution. Private directory-alias classification was corrected RED→GREEN with all original data retained; one legitimate remaining rootfs link targets missing/etc/localtime. Next exact safe payload-union/root aliases/prefix/config/startup/venv staging plus bounded offline launcher/fixtures, then distinct reviewed execution request. No maintainer/setup.sh execution, loader override or prefix patch. Existing PR47/48 policies/old roots/gates and installed/image16null refs unchanged; new component namespace only. Build/full-lock/image readinessfalse/nativeallowance0/Task3incomplete. Preserve producer70/workflows44/registry8/oldnewraw/workspaces. No native/model/image/Cloud publication/main merge. StrictFAIL/expandedNOT_RUN/ABBA terminalFAIL/geometry-optics-fullS/Stage7INCOMPLETE remain. Earlier checkpoints historical.

Fresh whole-branch/raw review at `718fbec5f5ac14965f7ebb01438b3ae11b35f0f9` accepted data-only C0/I0/M0; independently3signatures/6indexes/all189rawfiles/46packages/2480+270descriptors/412ELFs rechecked. Eight declined scopes have explicit root rulings/costs in audit, no current deferred minors. Actual metadata/payload source, reviewed HEAD and final receipt/CI HEAD stay distinct. Final integration observations recorded separately in Draft PR; no installed/runtime/build/native/image permission follows.

## Previous checkpoint (2026-11-13 — Python3.11.18 archive/bootstrap candidate bytes verified)

Branch `evidence/engine-clock-python-bootstrap-inputs`, base PR47/`04a487347d3a2e5c8630b5d7834f403db25f0ebd`. Acquisition source `c758a7f2378ba5a0208963e070fe6864161bf5ca`, consumed request `python-bootstrap-20261113-01`/no replay. GitHub-maintained actions/python-versions Ubuntu24.04/x64 release3.11.18-40260280589/asset676813336 archive92,610,561bytes/SHA099ef30fc27f0d7067a67be5a5fb7fd66154cfa1e4186c88f71c3a3070c81abc matched API digest in one gh download11.395554s. Original9files93,489,457bytes retained. Static stream3.781869s/313,937,920decoded tar bytes/10,546members (9971file/566dir/9symlink), complete archive manifest2,485,757bytes. Embedded ensurepip pip24.0/setuptools79.0.1,1,038RECORDrows verified; empty WHEEL_PKG_DIR/header3.11.18 are static facts, not executable compatibility. No interpreter/bootstrap/setup/source build execution.

See [Python/bootstrap result](STAGE7_ENGINE_CLOCK_PYTHON_BOOTSTRAP_INPUTS.md), archive-member/static metadata/input/binding/audit.81ELF metadata records show absolute original prefix RUNPATH and19DT_NEEDED names without archive basename plus PT_INTERP; OS/transitive/symbol-version/loader compatibility unresolved. Included setup.sh has destructive-prefix/network-unpinned-upgrade behavior and is excluded from future execution; original bytes retained. Startup .pth is hashed, not assumed disabled by-I. Next genuine OS/loader/ABI closure and reviewed prefix/staging/startup/venv/offline bounded launcher+fixtures, then separate execution request. Do not patch prefix/loader env or fill installed/image refs from archive hashes. PR47 policy and all old gates remain fixed; new candidate namespace only. build_ready/full_lock/image_readyfalse,16refsnull/nativeallowance0/Task3incomplete. Preserve producer70/workflows44/registry8/tools/tests/policies/proposal/oldnewraw/workspaces. No native/model/image/Cloud publication/main merge. StrictFAIL/expandedNOT_RUN/ABBA terminalFAIL/geometry-optics-fullS/Stage7INCOMPLETE remain. Earlier checkpoints historical.

Fresh whole-branch/raw review at `b1e0989bde0d95403503a61fb04af9eb58834f63` accepted evidence-only C0/I0/M0;7declined scopes have root rulings/costs in audit, no current deferred minors. Reviewer-side exploratory snapshot/RECORD selection corrections passed and were not branch defects. Actual acquisition source, reviewed HEAD and final receipt/CI HEAD remain distinct; final integration is observed separately in the Draft PR. All source/bootstrap/native/image execution gates stay closed.

## Previous checkpoint (2026-11-13 — genuine progressbar source/build-tool inputs verified)

Branch `evidence/engine-clock-progressbar-build-inputs`, base PR46/`3fbc5c0193e0a45d766c7efe276fcf4f3369b42e`. Registered acquisition source `bacf44f2e1f6e010b413e4400a5c47d26ac7026b` fetched actual progressbar2.5 source plus pip26.2.2/setuptools80.9.0/wheel0.45.1 wheel bytes and3versioned JSONs once. All7HTTP200/TLS0/redirect0/retry0; payload3,137,991bytes/2.953218s, retained23rawfiles3,202,941bytes. Source10,046bytes measured SHA5d81...;18tar members/6Python AST parses/4runtimefiles. Tool1,027RECORDrows/10,035,956decodedbytes verified; default tool metadata closure has0active external requirements with explicit target3.11.18/Linux markers/no extras. This is a component closure, not Python/bootstrap/OS/full lock. setup.py imports runtime and may rewrite README, so a build is source execution, not passive metadata inspection. No source build/import or downloaded-tool execution occurred.

See [source/tool result](STAGE7_ENGINE_CLOCK_PROGRESSBAR_BUILD_INPUTS.md), component inputs/inactive build policy/audit/static findings. Request `progressbar-input-20261113-01` consumed/no rerun; original inputs/workspaces retained. No rewrite/substitution selected. Next independently authenticate genuine Python3.11.18/stdlib/venv/ensurepip/bootstrap closure, implement and fixture-review a bounded offline source-build launcher, then register a separate execution request. Target/bootstrap/sandbox/outputwheel hashes remain unresolved/null; build_readyfalse, full lock false, Task3 incomplete, image16refsnull/nativeallowance0. Preserve producer70/workflows44/registry8/old tools/tests/policy/proposal/raw/workspaces. No native/model/image/Cloud publication/main merge. StrictFAIL/expandedNOT_RUN/ABBA terminalFAIL/geometry-optics-fullS/Stage7INCOMPLETE remain. Earlier checkpoints are historical.

Fresh whole-branch/raw review at `1ee42089c67fd7ef22209504b287911c9f577c62` accepted evidence-only C0/I0/M0. Seven declined scopes have root rulings/costs in audit. Future launcher must explicitly bind its staged source and pip's actual build tree, preserving before/after snapshots through cleanup. No current deferred minors. Actual acquisition source, reviewed HEAD and final receipt/CI HEAD stay distinct; final integration observations are recorded in the Draft PR.

## Previous checkpoint (2026-11-13 — binary-only Python lock blocked)

Branch `evidence/engine-clock-python-lock-gate`, base PR45/`cc6d3a986fb54c128b9d69f4e2a4d10eb7c2c898`. One registered dry-run at source `a4b5b1a917caa4cad58510b3f1b59e184d94037d` used the retained derivative wheel f949... and fixed pins, without installation/source execution. Actual Python3.11.17/pip26.2.2 screened target CPython3.11.18/Linux amd64, manylinux<=2.28. Pip exit1 in4.533520s: `No matching distribution found for progressbar`; no successful report. Official PyPI metadata HTTP200/TLS0/redirect0 shows5release keys, all recorded files sdist, latest2.5. Source archive was not downloaded or executed. This is a binary-only packaging blocker, not graph unsatisfiability or historical rendering causation.

See [Python lock result](STAGE7_ENGINE_CLOCK_PYTHON_LOCK.md), request/operator/receipt/audit and raw log/metadata. Request `python-lock-20261113-01` consumed/no rerun; original6files19,988bytes retained. Target flags do not prove patch-version markers/base ABI/runtime compatibility; provisional candidates are not a lock. Full Python/base/Python-build/deb/asset locks, recipe and adapter remain incomplete. Next: reviewed genuine progressbar source/build-tool input policy before any source execution; then resume full lock resolution. No incomplete lock/Dockerfile/adapter/workflow or image preparation. Image16refsnull/nativeallowance0; Task3 incomplete. Preserve producer70/workflows44/registry8/old tools/tests/policy/proposal/raw/workspaces. No new native/official model/image/Cloud publication/main merge. StrictFAIL/expandedNOT_RUN/oldABBA terminalFAIL/geometry-optics-fullS/Stage7INCOMPLETE remain. Earlier checkpoints are historical.

Fresh whole-branch review accepted evidence-only at `d220a1f86f1eff512fa324c32f0162ca707e734e`, C0/I0/M0. Four declined scopes have explicit root rulings/costs in audit. Execution source, reviewed HEAD and later receipt-only/final CI HEAD remain distinct; final Draft PR/Actions observations are recorded separately. No source retry or new native/image permission follows from review acceptance.

## Previous checkpoint (2026-11-13 — actual local wheel verified and derived)

Branchevidence/engine-clock-real-wheel-preparation;basede30d68027162b4058e029b9687c5a198f1339b2/PR44. Actualone-shotlocalpackagesource63ee25b469c7f11cc901f4e0f8feed7219304866;requestwheel-input-20261113-e369b2c18129CONSUMED_SUCCESS/norerun. Fixedtransform/test/policy/sourceGitbytesunchanged. Actual3metadata+1payloadfetchesallHTTP200/TLS0/redirect0/retry0;source55128766B/SHA c6f8a42baac939a0af53a8e1cd9d48ec2bf0051917e7c19083e156a6506493d9;derived72968610B/SHAf949e89ff4bc32b72c8d09f5c61446bbc2b1f9b415b99a077c02b8df77c217f7. Original1431→derived1432members;preserved1428/72484277bytes/aggregate04b4e3b633322a4477652e5aab6a35f3640f9dd220126a4f77a82088e7fda4c7. Root independentlycheckedallnonmutablebytes/alloriginalattrs/1432RECORDfiles withoutrederive/extract/import.

Actualoperation8.682869s/transform1.048556s/selfRSS145540KiBLinux;rootcheck.779833sseparate,notimagefeasibility/neutrality. Existingreviewedproductcodeonly;no newproducttests/localfullsuiterepeat. SeeSTAGE7_ENGINE_CLOCK_REAL_WHEEL_PREPARATION.md,request/operator/receipt/root/candidate/CONSUMED/audit. Raw8files128148435Bretainedunderoutput/stage7-real-wheel-preparation/wheel-input-20261113-e369b2c18129;notActionsimage/nativeartifact. Freshindependentwholebranch/rawreview3b4179803080e8623ff7a3461b1bca686d29b65cC0/I0/MinorM1acceptedlocalbytecheckpoint;M1wordingdeferred,13declinesrootruledwithcosts;originalrequest/operator/rawreceiptsunchanged. ActualsourceHEADdistinctfromfinalevidenceHEAD/CI. No native/model/image/Cloudpublication/mainmerge;16imagepreprefsnull/nativeallowance0/Task3overallincomplete. Source70/workflows44/registry8/Task1+2+derivativecode-tests-policy-proposal/oldraw-controllerhistoriesunchanged. NextcompletegenuinePython/base/deb/assetlock+inactiveadapterdesign;neverrerunconsumedlocalrequestoroldABBA. StrictFAIL/expandedNOT_RUN/oldABBAterminal7null4cases6comparisonsNOT_RUN/geometry-optics-fullS/Stage7INCOMPLETEremain. Earliercheckpointsbelowhistorical.

## Previous checkpoint (2026-11-13 — synthetic wheel metadata derivative)

Branchfeature/engine-clock-wheel-derivative;baseb9812ae4a7d795c22fc277036064e57ae8cfd3dd/PR43. Newpurestdlibscripts/engine_clock_wheel_derivative.py/fixturetests implement derive_wheel(bytes,pins,deadline)->bytes-or-None+nonadmittingreceipt. ExactMETADATAdependencychange;WHEELGenerator/Build1headless/provenance/RECORD labelderivative;NameVersion0.4.3unchanged. Everyothermemberbytes/external_attr/create_systempreserved,includinglicense/entrypoints/directories. NoCLI/filesystem/network/process/packageIO. Callerpinmatch/policyhashnotupstreamorimplementationauth;allofficial/origin/implementation/prep/execution/nativeflagsfalse. ClassicZIP/resource/cooperativedeadlinecaps;parsercountprecheckbeforeallocation,zeroexternalattrpreserved. Syntheticoriginal/derivedbytes retained innewplanworkspace;notactualofficialwheel.

SeeSTAGE7_ENGINE_CLOCK_WHEEL_DERIVATIVE.md,new2026-11-13spec/plan/evidenceaudit-policy-fixture. Finalfocused34/.099s/full726/70.128s/7skipGREEN. Freshreviewa4684d46d4e9fde9d9a32ec0b07428dbc93bc2ebC0/ImportantR1R2/M0;singleTDDfixpassclosedcompressed-rangehidden-tail/EOFandmarker-directorycollision,rawdecodingchecks/namespace reservation;noindependentrereview. Earlier720/721pre-fix suites andallREDs/fixturemockorderingcorrectionretained;reviewedHEADandfinalcorrectedHEAD/CIseparate. Producer70/workflows44/registry8/Task1+2tools-tests-proposal/oldraw-controllerhistoriesunchanged. Task3realoriginal/derivedhash/fullgraph/base/Python/deb/recipe/adapter/imagefeasibilityremainunresolved;16preprefsnull/nativeallowance0. Next:separatelyreviewedboundedactualwheelverification/derivationevidence,thencompletelocks/adapter;no actualpackage/image/nativepreparationnow. StrictFAIL/expandedNOT_RUN/oldABBAterminal7null4cases6comparisonsNOT_RUN/geometry-optics-fullS/Stage7INCOMPLETE/mainofficial0/Cloudunpublished/mainunmergedremain. Earliercheckpointsbelowhistorical.

## Previous checkpoint (2026-11-12 — Task3 input compatibility blocked)

Branchdesign/engine-clock-image-inputs;based54d43757eabc60d4f3f5b3d7e51f665bcc9f23e/PR42. Task1/2completeandunchanged. Task3firstinputgatescreened8officialmetadatarequests/allHTTP200/no retry. Exactreleaseversionsavailable. MetaDrive0.4.3wheelPEP658metadata11315bytes/SHA4fb69fa54bb0e8118315aecdc482597af69798e17e47df3c57fbca50d4e7bcf6verified;unconditionalRequires-Distopencv-python conflictswithsupportedone-cv2-providerpolicyandfixedopencv-python-headless5.0.0.93. Thisisupstreampackagingsupportblocker,notpipsolverunsatisfiability/nohistoricalcauseclaim. No actualoverlapinstall/import/payloadhashmeasurement.

SeeSTAGE7_ENGINE_CLOCK_IMAGE_INPUTS.md,newimage-inputsspec/evidenceaudit/rawMETADATA. Freshbuilder/wholebranchreview2e89ffe95b1382823248dd7595f254e1d271afafC0/I0/M0;14declinedjudgmentsrootruledwithcosts;laterreceipt-onlyHEADandfinalCIseparate. ParentTask3firstcheckboxunchecked/allTask3notcomplete;no completelock/Dockerfile/adapter/activeworkflow/imageprep. Nextproposedpolicy:source-boundmetadata-onlyMetaDrivewheelderivativepreservingruntimepayload,properRECORD/original-transform-derivedhashes/hostilearchivefixtures/freshreview;NOTimplementedyet/noofficialwheelclaim. Onlyafterthatpolicygatecancompletebase/Python/wheel/deb/assetresolutionandadaptercontinue;actualpreparationseparategate.16refsnull/readinessfalse/nativeallowance0. Source70/workflows44/registry8/Task1+2tools-tests-proposal/raw/controllerhistoriesfixed. StrictFAIL/expandedNOT_RUN/oldABBAterminal7null4cases6comparisonsNOT_RUN/geometry-optics-fullS/Stage7INCOMPLETE/Cloudunpublished/mainunmergedremain. Earliercheckpointsbelowhistorical.

## Previous checkpoint (2026-11-12 — Task2 bounded caller-root inventory)

Branch analysis/engine-clock-runtime-inventory; base2cc22c0e82dde25429a3f0216a3eb7405b127d5b/PR41. Task1 tool/test/proposal fixed. New purestdlib scripts/engine_clock_runtime_inventory.py and31 filesystem-fixture tests implement validate_inventory/collect_inventory. No CLI/import scan/realhost-image scan/API/Docker/native/model/ORT/GPU/clock work. Expected manifest remains unauthenticated; match is caller-tree verification/native_admissionfalse. Two bounded scans (payload once, metadata twice), nofollow/same-device/checks and main-threadPOSIX alarm; no atomic/mount/actualGL/observer-neutral claim.

Finalfocused31/.335s; finalfullCPU692/76.283s/7optional skips. Freshreviewe0fc6f33e29732052c3619390b3a4dfd53a5bb62:Critical0/ImportantI1/Minor0;singleTDDfixpassclosedmissing/..requiredrootaliasfalsematch. Independent re-review notperformed. Prior30/691 andpre-error-fix690 runsarehistorical. TDD failures and fixture insertion correction retained. See STAGE7_ENGINE_CLOCK_RUNTIME_INVENTORY.md, its new spec/addendum and evidence audit/fixture; final independent review and baseline CI bind exact reviewed/final HEAD separately. Producer70/workflows44/registry8/raw/controller histories unchanged;16preprefsnull/readinessfalse/nativeallowance0. Old ABBA terminal runtimeFAIL/7null/4cases6comparisonsNOT_RUN, no retry or reuse. StrictFAIL/expandedNOT_RUN/geometry-optics-fullS/Stage7INCOMPLETE/mainofficial0/Cloudunpublished/Draftunmerged remain.

Next: Task3 real input resolution and inactive preparation adapter/tests only, separately reviewed before any actual preparation. Never reapply Task1/Task2/native helper study or consume old unused ABBA cases. Earlier checkpoints below are historical.

## Previous checkpoint (2026-11-12 — provider-free runtime contract and pure metadata validator)

Branch design/engine-clock-runtime-contract, base d7774ce40d62a19176ea2f5239edfc6644cf51ef/PR40. Preserved producer70/all44workflows/8consumedrequest-acceptance/protected13/base43/raw/controller histories. New spec,inactiveproposal,futureplan/source-referenceaudit plusTask1purestdlibmetadata validator/tests; no image/nativecollector. No collector/Dockerfile/workflow/request/imagebuild-pull-load-run/registrypublication/nativeprovider/officialweights/model/ORT/extraGPUorclockcalls. Proposal preparation refs16null/nativeallowance0/image_preparation_readyfalse/native_admission_readyfalse. GeneratedSMALLbaselineCI separate.

Root selected authenticated Actions Docker-save archive + actual configdigest/rootfsdiffIDs/closedinstalledfilemanifest + strict observed hostkernel/CPU/Docker/config profile; no registrypublicationrequired. Archive/config/OCIregistry digests differ. Installedidentity does not prove actualGLselection/GPUfreshness/cachehits/observerneutrality/hardwareequality. OuterImageVersion remainsfutureprovenance; OLDcompleteImageVersiongateunchanged/no recordfiltering/fallback. CurrentcanaryC30dcc5b/run43249493437 remainsaccepted, Aab0ef77/run43251145868 remainsauthenticterminalruntimeFAIL(20261111.370.1vs20261101.360.1),7aggregatesnull/4cases6comparisonsnotrun/noallocwitness;no retry/allowancereuse.

See docs/STAGE7_ENGINE_CLOCK_RUNTIME_CONTRACT.md, docs/superpowers/specs/2026-11-12-engine-clock-runtime-contract-design.md, docs/superpowers/plans/2026-11-12-engine-clock-runtime-contract.md and docs/evidence/STAGE7_ENGINE_CLOCK_RUNTIME_CONTRACT_{PROPOSAL,AUDIT}.json. Official runner/Docker/OCI references support design principles,not actual binary attestation. Real archive/config/lock/preparation/launch and measured resource feasibility unavailable. Builder/designreview04c91d1 foundI1 impossibleobject-classclaim;correctedtosyntax/fieldcomparison+lateractualauthentication. FinalwholebranchreviewandactualbaselineCI recordedinDraftPR;reviewHEAD distinctfromlaterstatusmetadataHEAD.

Task1 nowimplemented: purestdlib scripts/engine_clock_runtime_contract.py + tests/test_engine_clock_runtime_contract.py. Parsesinactiveproposal/newidentity fixtures and comparesstrictcore with atmost64fieldpaths/native_admissionfalse. Same-shapedopaquehashescanparse;objectclassprovenanceisnotauthenticatedbyTask1.17focusedtestsPASS;fullCPU/finalreview/baselineCIreceiptsrecordedinnewaudit/PR. No filesystemcollector/nativeimports/API/Docker. Legacy/partial/null/type/duplicate/unknown/NaN/host-profile mutations reject;valid same-shapedhashsubstitutionsonlybind/comparefields andcanneverauthorize native. Finalwholebranchreviewa2317468e3a3b4bf1a6e81a6c3d40c92e08331e3:Critical0/Important0/MinorM1statuswording;M1correctedinsubsequentdocs-onlyreceipt. Code/testhashesunchanged;reviewJSONSHA771e987e1f802f1ed8c48eaa2fed385f2e9b0beb4395d29fc6c386e2ba7030a8. Next: Task2boundedfileinventorycollector onfixturesonly; Task3realimagepreparation laterseparatelyreviewed,no nativeauthorization. Never reapplycompletedhelper/native study orreuse4unusedABBAcases. StrictFAIL/expandedNOT_RUN/geometry-optics-fullS/Stage7INCOMPLETE/mainofficial0/Cloudunpublished/Draftunmerged remain.

## Previous checkpoint (2026-11-12 — engine-clock canary accepted, ABBA runtime rejection terminal)

Branch diagnostic/engine-clock-boundaries /DraftPR40 stacked onPR39. New source70 runner/tests/workflow registered; old67/protected13/base43/all43oldworkflows/6oldrequest-acceptance files and histories fixed. Canary C30dcc5b4075dd2cfaf25b3e8d90e324386a278af/run43249493437/job131291074475/artifact13957438550 ZIP14608013B SHAe36df3c500c6a0f82a2a91f426d505ceb922f2cb47bd4a95e0d575a8455908c1 is root+fresh ACCEPTED_CANARY. One closed provider,6pairs12RAM12step24Texture readings48clock snapshots96clockgetter invocations; actual observer accessors144,not planned528. Raw12→actual lens canvases12 and6derivedI420 exact; no actual new graphfeed/model/ORT/extraGPUcalls. Startup/internal clock reads separate. All12 measured countvectors[0,1,1,1],Texture12..23 before=after; no GPUidentity/freshness/cause proof.

Exactlysingleparent activation Aab0ef77ab318a0683bdddb896e1e9db6b79e79e6/run43251145868/job131296956425/artifact13958034562 ZIP5421B SHA0492e32c50f6549c635a150e76637b5e498ad84be3f2e364257b6ba4396dc656 terminalFAILED_OR_INCOMPLETE at acceptance,5.471793702s. Acceptedcontext/source70 match; only ImageVersion differs C20261111.370.1 vsA20261101.360.1. Gate rejects before case-loop; launches[],all7aggregatesnull,comparisons[]. No provider witness/raw/case/clockOFF-ON data; absence alone is not zero allocation. Fourcases and6comparisons notrun. Fresh ACCEPTED_AUTHENTIC_FAILURE SHA1d11979bc4a9fdd8c58e378918cab85f4f80e12752395587b0a0b5f228bf39a9 authenticates failure,not scientificABBA success. No retry/unusedallowance reuse/gateweakening.

Each originalZIP downloaded/extractedonce; source70compactSHA6f8dcc2fc4aa7b1896a74d43ea4e030f89729b4b7851825cd0bbd444c6acab04. See docs/STAGE7_ENGINE_CLOCK_NATIVE.md and docs/evidence/STAGE7_ENGINE_CLOCK_{CANARY,CANARY_REVIEW,ABBA,ABBA_REVIEW,RUNTIME_REJECTION,AUDIT}.json. Local644tests7skip historical9bb9; fixture-only fix30dcc dual82modeCPU and actual sourceC644tests7skip passed. Source/activation basicCI8jobsPASS; initialbase-only2PASS, actualdiagnosticABBAFAILretained; finaldocs-onlyCI/reviewHEAD recordedinPR40. No localnative/Pandaengine/Xvfb/officialweights/Cloudpublication/mainmerge. Raw/controller/skillworkspace retained.

FinalbroadreviewPASS77dc86aa53cbb94ec0d840f222a395811aa4b139/no findings;reviewJSONSHA4d8ea2b8269146e2a3710d1539becd0f02bf2072e4fe356749b70997bb84a09d. Laterreviewreceipt/audit/status-onlyHEAD andactualfinalbaselineCI recordedinPR40;no native replay.

Next: provider-free design/engine-clock-runtime-contract branch to design immutable runtime/binary identity admission before a separately registered future experiment. Do NOT rerun consumed source/request/workflow, restoreoldcanary, reuse4unexecutedcases, loosenruntimegate or change defaults/ticks/barriers/shaders/converter. Existinghelperdesign is complete; do not reapply it. StrictFAIL/expandednotrun/geometry-optics-fullS/Stage7incomplete/mainofficial0/Cloudunpublished/Draftunmerged remain. Current evidence/review-only HEAD must never replace actual scientific sources C/A.

## Previous checkpoint (2026-11-12 — engine-clock boundary design and CPU contract)

Branch design/engine-clock-boundaries adds purestdlib observer/tests and inactive protocol design, stackedDraftonPR38. Currentnew native/provider/GPU/ORT/officialcalls0; no active scientificworkflow/request/admission, actualclocktrace/run/artifactnull. Producer65/protected13/baseline43/all43workflows/consumedrequests+acceptance unchanged. No oldstudy rerun/extraction/historycleanup/mainmerge/Cloudpublication.

Observer wraps Road/Wide perceive+RAM and TaskManager.step with one originalcall/objectidentity/args preserved; records per-camera beforeperceive/beforeRAM/afterRAM/afterperceive. ON reads actualtaskMgr.globalClock getFrameCount+getFrameTime separately; OFFadds0owner/getteraccess. Oneoriginalstep/RAM perperceive and72events/6pairs,ON48snapshots/96getters. Counts are not atomic/GPUframeidentity; finite signednegative/nonmonotonicdata accepted without fakeadvancementgate. Nested/orphan/wrongthread/order/budget/owner/getter/errors latchfailure and restoreown/inheritedattrs; partialprefixes/primaryexception preserved. Synthetic23targeted/full585tests pass,7optional skips;actualnativecompatibility untested. ExistingTexturewrappercomposition verifiedCPUonly. FreshreviewPASS/no findings ata759ca2;independent23CPUtests0.193s;reviewJSONSHA4c89507395c20236cbff330e78433f96eeed165d466d8224ec4c4ca9826bbd6b. Subsequentmetadata-onlyreviewrecordkeepscode/protocolsame;actualbaselineCIrecordedinDraftPR.

See docs/STAGE7_ENGINE_CLOCK_OBSERVER.md and docs/evidence/STAGE7_ENGINE_CLOCK_{PROTOCOL_DESIGN,OBSERVER_AUDIT}.json. Futureproposalonly:1ONcanary then accepted directchild OFF/ON/ON/OFF,commonTextureON botharms,clock144snapshots/288getters+Texture120readings/240getters,total528observergetters,5providers30pairs. Future70source=old65+observer/test2+newrunner/test/workflow3;newGitboundrequest/API/runtime/FD/source/raw/admissiongate notimplementedyet. Currenthelperisoutsideconsumedregistry. No actualframe/time/callback/GPUcause result.

Next: implement NEWrunner/test/pushworkflow/admission andsource/CPUreview beforeONEactualcanary;onlyauthenticroot+freshacceptancemayactivateproducer-frozendirectchildABBA. No reusedallowance/default/tick/barrier/shader/converterchanges. StrictFAIL/expandednotrun/geometry-optics-fullS/Stage7incomplete/mainofficial0/Cloudunpublished/Draftunmerged remain.

## Previous checkpoint (2026-11-12 — saved Texture RGB state sequence CPU analysis)

Branch analysis/texture-marker-state-sequences adds standalone CPU tool/tests/docs/figure, stacked Draft onPR37. Producer65/protected13/baseline43/all43workflows/consumed requests+acceptance unchanged. Existing canary43177564313/artifact13925041858 andABBA43178394897/artifact13925716196 originals were byte-verified against their existingZIP/extractions and fresh read-only API withoutdownload/re-extraction/rerun. New native/GPU/ORT/officialcalls0; baselineSMALLgraph separate.

Exact NP2.4.6/CV5.0.0.93 CPU analysis of60raw images/30pairs confirms full-RGB states3/3/2/2 for pose0Road/Wide,pose1Road/Wide. Sameordinal cross-case sparseunion has6pixels (pose0Road254,363/Wide544,352 plus priorpose1Road3/Wide1). Commonfirstcapture is retained: broad Road24898–24899/Wide3196–3197pixel change to later states, not hidden under sparse64cap. AcrossONprocesses same12..23pre/post markers map to differentraws at5rows in eachcanary-vs-ON comparison;withinONprocess11sameRGB/different-counter adjacentpairs. Countervalues are not image/GPU frame identities, and this does not prove stale readback or a unique cause.

Report docs/evidence/STAGE7_TEXTURE_STATE_SEQUENCES.json is42204B/SHAae4b1a570d18d47128384bee21947a25cb51db1fd6c109d3430d61d778e77a7a. Human docs/STAGE7_TEXTURE_STATE_SEQUENCES.md links PNG/SVG andAPI/source/verification audit. Local10file read-only source audit distinguishes customRAMoverride from upstreamscreenshot; nominal Roadtask/copy/restore thenWidetask/copy/restore is not actualengineframe/timeproof. Reference tonemap hastex/exposure/v_texcoord andnoexplicit clock/noise token, but actualCIbinary/upstreamtexture/UV/driver/MSAA/shadow/copy remainunproven. No package imports/nativeclockreads performed. Targeted18/full562tests pass,7optional skips; freshsource/evidencePASS ata8b42d8/no findings,exactindependentreplayreportSHAae4b1a570d18d47128384bee21947a25cb51db1fd6c109d3430d61d778e77a7a;reviewJSONSHA8dba9255b03c4b4b45763f7b083b82cae6a99fcaf645fdce5b11969e8a415e10. Finalmetadata-onlyupdatepreservescode/report;actualbaselineCI recordedinDraftPRbody.

Next: design a separatelyregistered CPU engine-clock/task-order observer around existing camera/task/copy boundaries if actualnative observation is needed. Do not retry either consumedphase/oldstudies, addunregisteredcalls/ticks/barriers/shaders/converter/defaults, or labelvirtualpose/captureordinal asphysicalframe. StrictFAIL/expandednotrun/geometry-optics-fullS/Stage7incomplete/mainofficial0/Cloudunpublished/Draftunmerged/historypreservation remain.

## Previous checkpoint (2026-11-12 — zero-model Texture canary and ABBA recorded)

Branch diagnostic/texture-generation-markers / DraftPR37 stacked on36. Canary source0a98918e746fe7df9d5502e21db91c3e5cd15396/run43177564313/job131045412519/artifact13925041858 (ZIP14605800B/SHA6a8c7a2e3495a5115938d17aee1da8c4e27f4e2ebc1b6350001e0f1090ee1994) was root+fresh accepted. Direct-child metadata-only activation4814794243ca61a96264ebe04f4fb1b82f0eeecf/run43178394897/job131048107858/artifact13925716196 (ZIP58403425B/SHAe6017f302e6879709bf089aaeca97fde9ca8828764b645c8e4bde473db6f16ce) succeeded. Same workflow415702769/attempt1/runtime/source65; old62/protected13/base43/42oldworkflows/consumed requests unchanged. Both original archives were extracted once; all33/129members matched original bytes. New docs HEAD is not either native source.

Total5fresh providers/30capturepairs/60observed RGB copies/72sequence readings(144accessor invocations), excluding startup;0official/ORT/extraGPU. Canary6pairs;ABBA OFF0/ON0/ON1/OFF1 each6pairs, allclosed/exit0/groupgone/reaped/clean. All raw-to-recorded-lens warps60/60 and derivedI42030/30 exact; no actual new graphfeed. All ON pre/post equal (road12,14,…22/wide13,15,…23). OFF has no marker getters. ABBA firstOFF differs from all3later cases at raw/canvascapture2Road1pixel/max39; firstpackedcapture4/14values/max9. ON0/ON1/OFF1 fully equal; OFF/OFF difference and fixed order do not identify marker effect or first-case cause. Source unit544tests/7optional skips + separateSMALLgraph and all8source/activation basicCIjobs pass. Canary fresh raw accepted; ABBA+posthoc fresh ACCEPTED_ABBA_DESCRIPTIVE/no findings SHA d19f8df7d49ef7d17dd73d08dcf9fe671f56dbccf7eb08abe3e723481cd272f8.

Bounded posthoc CPU comparison of newcanary5/6 to oldretentionstep2: oldA equals Road5+Wide6 and oldB Road6+Wide5, raw/canvas per-camera exact and composedI420/checksums48497357/48497389 exact. Actual new5/5 and6/6 pairs match neither oldjointinput. Cross-study timing/cache/ORT/model conditions differ; these CPU compositions are not simultaneous observed pairs, newgraphfeeds or causalphase proof. See docs/STAGE7_TEXTURE_GENERATION_MARKERS.md and docs/evidence/STAGE7_TEXTURE_MARKER_{CANARY,ABBA,CROSS_HISTORY,AUDIT}.json for IDs, claims, raw comparisons, limits and rulings.

Both one-shot phases are consumed; no rerun/extension/remaining-allowance reuse. Next work is CPU-only inspection of saved camera-specific states/source references. Any new native experiment needs separate design/source/canary/budgets. Do not add tick/barrier/shader/converter/default changes or claim GPU fence/freshness/binary equality/observer neutrality. StrictFAIL/expandednotrun/geometry-optics-fullS/Stage7incomplete/mainofficial0/Cloudunpublished/Draftunmerged remain. Preserve raw/controller/review histories.

## Previous checkpoint (2026-11-12 — saved raw pixel CPU interventions complete)

New branch analysis/first-divergence-pixel-neighborhoods adds only a standalone CPU tool/tests/docs; all62producer bytes/protected13/baseline43/42oldworkflows/consumed requests stay unchanged. Tool source1c9d08fbbe7c221129fe31d50c75389af8c2b65a,scriptSHA5e12227932d67a632aa65808d7be71e09826deec090ff09360c4cc6249a4af2e. Actual accepted study582cc59/run43149053427/artifact13912454399 was read only,NOT rerun/downloaded/re-extracted. Fresh API/source/ZIP/extracted bytes verified.

Actual CPU analysis used recorded NumPy2.4.6/OpenCV5.0.0.93 and actual lens intrinsics. Step1 negativecontrol1subset;step2 all16subsets of4rawpixel changes. Road(130,351)/(552,438)/(718,512) contribute1/1/3packedbytes andchecksum+4/+7/+10;Wide(431,315) contributes8bytes/+11. Roadonly5/+21,Wideonly8/+11;all4(mask15) uniquely reconstruct actual B packed13values/checksum+32(48497357→48497389). Joint equals sum of singleton signed deltas in THIS data; unit fixture verifies nonadditive adjacent pixels elsewhere. This is a CPU transform intervention,NOT model counterfactual or unique GPU cause.

Exact report docs/evidence/STAGE7_FIRST_DIVERGENCE_PIXEL_FORENSICS.json SHA c48507e5ec2f56c81960b3a1f38b805bb83fe4579aea0daf015f030f194f01ee; human report docs/STAGE7_FIRST_DIVERGENCE_PIXEL_FORENSICS.md and audit JSON contain allpoints/neighborhoods/packedindices/sourcereferences/limits. New forensic native/GPU/ORT/official calls0. Local targeted15/full501PASS; baseline generated SMALL graph separate. Independent whole-branch review PASS/no findings and exact report replaySHAc485... verified;reviewJSONSHA0e874472f0640bff4c146528535d11803f384913d2229e6b88e11c7566e594d1. PR36 https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/pull/36 is DRAFT/unmerged,stacked onPR35branch. Sourcecheckpointc48c57aa9c8742a5141fa428f7446d6ce1c62a8a basicpush43156644897/PR43156651197 all4jobsSUCCESS;unit501tests/7optional skips(1ORT+6Panda),separateSMALLgraph1PASS. Finaldocs-onlycheckpoint follows; read current fullHEAD with git rev-parse HEAD and gh pr checks36,never relabel native source582cc59. No scientific workflow selected.

Next: separately design/register an OFF/ON CPU Texture image-generation marker observer around the unchanged existing RAM copy, fixed retained pose/capture schedule, fresh camera-only ABBA controls, no extra GPU/read/render/task/ORT/model calls. Released Texture.get_image_modified source is a CPU UpdateSeq getter,NOT a completion fence. A new source/canary and exact budgets are required before execution. No old cache/sampler/HDR matrices, acceptedcamera/transport or either consumed model study may be replayed. Original strictFAIL/geometry-optics-fullS/Stage7incomplete/mainofficial0/Cloudunpublished unchanged. Preserve raw/controller histories and do not relabel scientific source582cc59 as the analysis/docs HEAD.

Reproduce CPU report using the existing original files (fresh --out only):
`/workspace/.cloud-tools/stage7/first-divergence-cpu-replay/bin/python -m scripts.first_divergence_pixel_forensics --root output/stage7-remote-evidence/run-43149053427/extracted/13912454399 --archive output/stage7-remote-evidence/run-43149053427/13912454399.zip --out output/stage7-pixel-forensics/NEW-report.json`

## Previous checkpoint (2026-11-12 — new first-divergence raw evidence accepted)

Draft PR35 is stacked on34;33/34/35 remain DRAFT/unmerged. Actual camera source65d2958ec80afa190af972d798929042f6bb8f27/run43148115766/artifact13912517168 is root+fresh accepted (0officialcalls). Its direct-child activation source582cc594d127e9cde5ff3525e50c143f60285f75/run43149053427/workflow415459577/job130953643905/attempt1 succeeded. API/source/runtime gate passed BEFORE pinned official download BEFORE study. Actual6fresh native children/24calls(4each)/468.141821069s completed; allclosures/exits/cleanup/log limits verified. Artifact13912454399 ZIP27428724B SHA370ef36862e3da5bf39064acc732ff1728b0a0a549b6fba77045ce7380a8c748,141members187115633B,original extracted ONCE. Root+fresh raw ACCEPTED_COMPLETE_DESCRIPTIVE;reviewJSONSHA669c7cfe27a644e8301815e4a9c35797b4ed32d12968c905cf147ed951c197e9.

Retained A/A first differs at step2 rawRoad3pixels/max93/rawWide1pixel/max6 with identical accepted pose/intrinsics/source-reconstructed pre-state3/fixedfeeds3. Canvas3/9pixels differ;packed13values/max7;actualinputsum48497357 vs48497389;raw4/plan/poststatefirst2,prestatefirst3. Within-stream reconstruction16/16warps,8/8derivedI420 and8/8actualNEW_IMG SHA;cross-process retainedA/A raw2/8,I4201/4,raw4/plan1/4 each. All9comparisons/88arrays/24idealstate transitions authenticated. No unique GPU cause, intercepted-all-feed, ORT counterfactual or observer-effect-absence claim.

See docs/STAGE7_POST_TRANSPORT_DIAGNOSTIC.md and docs/evidence/STAGE7_POST_TRANSPORT_DIAGNOSTIC.json for exact sources/IDs/runtime/pixels/decisions. Producer62/protected13/base43/old41workflows/consumedrequest fixed. Current source local targeted103/full486 PASS;source CI5jobs/canary and5jobs/modelSUCCESS. RuntimeUbuntu24/ImageVersion20261101.360.1 differs historicUbuntu26. Both one-shot studies are consumed; do not rerun/extend either or reuse leftover allowance. New phase official24/native7(including camera1);old081a callsnull0..4/providersunknown0..1 unchanged;mainofficial0/strictFAIL/original0of4/historiccandidate12of12/geometry-optics-fullS limits/Stage7incomplete/Cloudunpublished.

Next: CPU-only inspect saved step2 differing pixels/neighborhoods and source history. Then design a separately registered bounded raw sensor/render/readback/GPU-state diagnostic with observer controls and fresh source/canary budgets BEFORE any native/model run. Never change converter/renderer/defaults/6-16-10 or declare strictPASS without evidence. Original evidence directories are retained; do not redownload/reextract or overwrite. Current full HEAD is read with `git rev-parse HEAD`; final docs HEAD must not replace actual scientific source582cc59.

## Previous checkpoint (2026-11-12 — IPC repair and actual zero-model transport accepted)

Stacked draft [PR34](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/pull/34)
base is PR33's feature branch; neither is merged. Actual probe source
`910992742c8807ddc280f59b40261f7545b3e9c9`,
[run43137405830](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/actions/runs/43137405830),
workflow415375833/job130915941509/attempt1 succeeded, alongside4 basicCI jobs.
Artifact13907957454 is5889ZIPbytes/SHA256
`8eaacb58de5dd0b402441192d8aa6543813ca21f9b08a714c66406310838afa4`,
3members/13761uncompressedbytes:probe.json+normal/early_exit process.log.
Root and fresh independent API/raw/source acceptance are CLEAR; review JSONSHA
`7c14d244563ca3f3d23522287a10365516809fb6ee4b3e21a82bef5cc5d24bfb`.

Actual parent2959; normalwrapper3027/receiver3039/FD10/6769bytes+EOF+close/exit0;
earlywrapper3042/receiver3054/FD10/realexit73+realBrokenPipeError+retainedstderr,
no permit_sent. Both original groups gone/reaped/errors[], total3.053193506s.
Two wrapper/receiver pairs, server-start ceiling2, zero MetaDrive/ORT/official
model calls. The production launcher is used with fixed stdlib receiver and
probe-only -a omission; this is not a full native/model or image comparison.
Current-source CI485unit tests pass with7 optional skips (1 ONNX/ORT and 6 Panda CPU contracts); separate generated
SMALL ONNX test passes. Earlier local483full and later36fix tests retain their
own source SHA; do not relabel old tests or rerun the accepted probe.

Actual runnerUbuntu24/ImageVersion20261101.360.1/Xvfb2:21.1.12-1ubuntu1.9 differs
from failed-studyUbuntu26. Current IPC validity does not prove the unique old
cause, same-environment/model repair, physical fidelity or binary equality.
Old study remains consumed, callsnull0..4/providersunknown0..1. Source-a4 strict
FAIL, original0/4/corrected12/12 and geometry/optics/full-S limits are unchanged.
Main official calls0, Stage7 incomplete, PR33+34DRAFT, Cloudunpublished.

See [transport report](STAGE7_FIRST_DIVERGENCE_TRANSPORT.md) and
[machine evidence](evidence/STAGE7_FIRST_DIVERGENCE_TRANSPORT.json).
Next scientific work requires a NEW changed-source/canary/protocol registration,
with actual runner/Python/NumPy/OpenCV/Panda/ORT/image/source gates before weights.
Current producer closure61 differs from accepted camera70cf's58 paths, so old
camera acceptance cannot be relabeled for this source. Do not reuse/retry081a,
mark the original scientific gate PASS, merge to main, or add unregistered calls.
Prepare the concrete follow-up source/registration first; maintain one-use
admission and recorded budgets. No new scientific/model execution was authorized
by this zero-model probe. Pure evidence replay command:
`python -m scripts.first_divergence_transport_probe validate --root PATH`.

## Historical model-study checkpoint (2026-11-12 — incomplete launch)


The registered study source `081a4c61a68e5cb00a89f1c9998e66c657a16657` ran once:
[43128201225](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/actions/runs/43128201225),
job130885546863. Actual API/raw/source/runtime gate and SHA-pinned official
download succeeded; first A0 permit write failed with BrokenPipeError.
Basic CI4jobs succeeded; diagnostic1job failed. **Do not rerun/extend it.**

Artifact13904515781 is5057ZIPbytes/SHA256
`49b1b6994fc5fdd125245df71ea23cf337d63f1f231cd1501ce11535b43906c0`,
only study.json. ParentPID2877/launcherPID-PGID3004/cleanup exit−15;
child PID/UUID unknown. Model calls null with0..4bounds, native providers
unattested0..1; no trial/log/image/state/feed/output data. Root plus independent
163-check raw/API/source review accepts authentic failed evidence and rejects
successful-study validation. No24-call/6-native completion or first difference
can be asserted. Failure review JSON SHA256
`c20090d596c7022b55c84e5e56d6c1901c23b8b63e4bb6ac9d356a468ce821c5`.

The early logging gap is confirmed in producer source: sink is constructed only
after permit write. Matching released Ubuntu xvfb2:21.1.22-1ubuntu1.3 wrapper
clobbers/closesFD3. A CPU-only shell/Python reproduction failsFD3 and succeedsFD10;
actual CI pipeFD/original stderr are absent, so unique cause/exact zero calls
remain unproven. See [diagnostic report](STAGE7_FIRST_DIVERGENCE_DIAGNOSTIC.md)
and [machine evidence](evidence/STAGE7_FIRST_DIVERGENCE_FAILED_STUDY.json).

Next: isolated `fix/first-divergence-launch-transport` repair plus a CI-only
transport probe with **zero MetaDrive/policy/official-weight/model execution**.
Preserve private one-use capability, use a wrapper-safe descriptor, and capture
bounded diagnostics before permit writes. Production tests/reviews and actual
Xvfb IPC probe precede any future separately registered model protocol.
The existing model workflow's exact feature-branch filter excludes that branch.
Never silently reactivate the consumed request or alter scientific thresholds.

Accepted camera source70cf8adeeaf088097da18da50810230d04092bbb/run43125348683/
artifact13902402855 remains valid:12members/8PNGs/4warps/2I420/58sourcepaths,
2acceptedpairs/5captures/10sensorreads exclstartup/1nativePython/0models0ORT,
all5sourceCIjobsPASS. Pure replay requires recorded NumPy2.4.6/OpenCV5.0.0.93;
oldOpenCV4.11 warps differ, while savedcanvas I420 is exact across CPU controls.
That replay effect does not explain original same-runtime native failure.

PR33 remains DRAFT/unmerged, source-a4 strictFAIL still blocks merge,
main official calls remain0, and Stage7 is incomplete. No Cloud publication.

## Historical checkpoint (2026-11-11)


**Historical phase2 executed; strict native failure blocks integration.**
Actual source `a4f13887b70208470d7fb6edaf507281d8a4551f` completes **65 calls/
65 rows**: MD-V348,LS2 12,LS1 5, with six complete policy/world reports across
3 native benchmark commands. All65 trace/bridge records and3 API-bound ZIPs/
19 members revalidate. Fresh independent raw review agrees, SHA256
`bdb395f95ca3675ce5ff795af6542350c1700b0effdbc1aa0f9036b63f87a85e`.
Valid artifacts/bindings do **not** mean repeatability PASS.

Strict43103222937 FAILS/exit1 after both12-step episodes complete, preserving
all5 artifact files; its subsequent receipt-verification CI step is skipped.
Paired43103223193 and LS143103223022 succeed technically, but paired MD-V3 A/A
also records mismatch. Source basic43103223109/43103463642 pass4 jobs; total
source jobs6SUCCESS/1FAIL/0pending. Current-a4 Codex completes without findings/
open threads. Fresh whole18-file source review is CLEAR (22 targeted tests/no
skips,13 pins), SHA256
`df35f2dbdb195c4f721694f748bcb66d0b86035e9cd6e462610eef8496fce978`.

First differing Wide canvas/input sum/action/postpose is strictstep2 and
pairedA/Astep4, at equal preceding recorded integrator poses. Road first differs
atsteps3/5. Strict packed-input sums48403935/48403952 and paired48623340/48623323
prove different image bytes; ±17 is not a changed-pixel count. Both strict
same-pose experiments finish12 samples/0 failures, maximum attempts3/6 and
accepted changed pixels15/8 within unchanged6/16/10 limits. Cross-world equality
still fails. Raw964/tensor bytes, pixel coordinates, named states and GPU/task/
camera matrices are unavailable; a unique renderer/model microcause is unknown.

Full runs, identities, ZIP IDs/digests and chronology are in the
[source regression report](STAGE7_PUBLIC_ACTION_FRAME_REGRESSION.md).
Proof root: `output/stage7-public-action-frame/phase2-resume/`; source manifest
SHA2563d234923ab8ebc7a6f3aa12dc9e60f863c0b5162197ef37772c0e5459175d6d5.
There are no per-repeat OS/PID/UUID/session receipts. Only LS1 exports5 CSV rows;
repeat/pair use JSON traces. All weights remain ephemeral-CI-only.

**STOP:** PR33 stays DRAFT/open/unmerged; conditional main actual calls **0**.
No automatic model/native retry, threshold relaxation, candidate default,
converter/pixel/action change or Cloud publication/reconfiguration. A later
results-doc HEAD and green basic/Codex checks cannot wash away source-a4 FAIL.
Next work is a separately bounded/reviewed first-divergence capture design with
actual accepted buffers/feed identity, unobserved control and observer CPU-cost
accounting before any new run. Preserve completed cohorts/failures. Original
0/4FAIL, corrected expansion12/12, V3 geometry/physical-optics/full-S and Stage7
incomplete remain unchanged. Query later doc HEAD/checks separately; these
observed native results belong only to actual source-a4.

### Earlier recovery and pre-push checkpoints (historical; source65 now executed)

**Recovery at21:19Z:** existing canary43095045331 and source basic43094912450
now have actual successful final conclusions. Artifact13890257448 downloaded
successfully at720494 bytes and API SHA256
`bc01d9ea6e1ddc382f5b1866c3e82e13157082965e39b7021a7ea4dd0040306c`;
one fresh safe extraction has5 files. The reviewed external revalidator passes
all4 PNG CRC/decoded hashes, distinct two-pose Road/Wide canvases and unchanged
I420 plumbing `[2,6,128,256] uint8`; model calls0, errors0. Audit SHA256 is
`0d41d1f70e511211af9407b481dfabeeed7502a42dca5e60711cc99b03d45037`.
This is root raw-evidence acceptance, with fresh independent raw/phase2 review
CLEAR before push. It is pinhole/I420 plumbing,
not physical optics, original repeatability or model integration acceptance.
No raw964×604 PNGs, PID/UUID or runtime-session receipt is present.

Remote canary HEAD remains **b56226c1e824099f5335adf5559e2dc1ee238a06**;
the reader's declared/current source is199f3a89622aac8a1a3150b8582b37a2f855e60a.
Root proved their complete Git difference is docs-only, preserving actual
canary/runtime identities. Reader manifest SHA256 is
`296a7543cbc5d78ed3bc8bd8d914d86c69d44d8f1eff077421eba8121cd1cc46`.
Keep these different bindings; do not label the canary an exact199f3a8 run.
Current199f3a8 basic runs43098894145/43098887439 both passed (four jobs);
older c79dcdf queued runs are separate superseded doc checks, not native results.

**Phase2 prepared:** only the dependency prefixes in model-camera-repeat,
two-model-native and light-speed-native workflows copy the accepted optical
bootstrap exactly (SHA256432772a69fe7b888b80fe5842708653b85253ba4d036d939889f20fa8cbb2175).
Remaining steps, triggers, permissions, timeouts, parameters and strict/native
gates are byte/structure unchanged. Six CPU route fixtures,5 YAML/22 Bash/
11 Python-block checks,3 receipt fixtures and5 rejected mutations pass;
all13 diagnostic/ModelSpec pins are unchanged. Fresh independent canary/diff
review is CLEAR (reviewed five-file manifest SHA256
4864d4f7a12577aaae1efd01873a59be6064bbee8c7180cc37ce678520b28ad3).
One root push triggers only basic CI plus
3 native model jobs:3 benchmark commands,6 worlds/sessions, at most65 planned
model calls. Actual new model calls remain0 at this pre-push checkpoint.
No second optical, connectivity diagnostic, dormant or completed cohort replay.

If a later actual merge is accepted, the **full PR diff**, separately from the
phase2 source diff, automatically triggers4 native jobs (including the no-model
optical job), one metadata-only diagnostic and basic CI. Conditional main budget
is65 model calls/6 sessions/7 worlds/4 benchmark commands; it is unexecuted.
Do not change any trigger to hide those automatic checks. Any strict/native
failure keeps PR33 open. Current-HEAD Codex/applicable CI/raw acceptance/fresh
review are still required; service recovery does not waive them. No local
weights, Cloud publication/reconfiguration, renderer or converter change.
See the [phase2 checkpoint](superpowers/plans/2026-11-11-public-onnx-action-frame.md#recovered-canary-and-concrete-phase2-resume).

### Earlier blocked checkpoints (preserved; recovery above supersedes the wait)

Independent CPU work while GitHub integration is blocked: the
[same-canvas RGB conversion measurement](STAGE7_OFFLINE_I420_CONVERSION_AUDIT.md)
is root-accepted after fresh independent source review and byte-exact full replay.
All128 preserved V3 warped PNGs match their frozen encoded/decoded identities;
they contain42 unique RGB hashes. Existing OpenCV I420 versus isolated pinned
simulator NV12 arithmetic differs in23,227,322/25,165,824 logical plane values
(92.29708512624105%), MAE1.9289422035217285, max75. Unique-hash weighting gives
7,557,462/8,257,536 differences, MAE1.93740723625062. Nine CPU tests pass at
root and independently; replay analysis SHA256 is
`937a1986a88f92ffbd7c9af810cf38d476603aef63333be8a3ccf60df7e32026`.
Independent review SHA256 is
`d74065f0221d72a3990ebfef6738087e4662cf93033169750e075931690200b1`.
This adds **zero native/model/camera/GPU calls** and changes no converter,
pixels, ModelSpec or diagnostic source. It does not reproduce official full
SIM/production ISP/warp order or establish a preferred converter/tracking cause.
The report retains exact source/data/analysis hashes, all128 records and the
descriptive U44→119 maximum example. Completed historical cohorts are preserved.

Latest service-boundary investigation: at20:35Z metadata returned HTTP200,
while ZIP/job-log responses returned502 with GitHub request IDs and request
quota remaining. At20:37Z a separate inherited-proxy stdlib HTTP client with
redirect following disabled received502 **before any download URL was issued**;
no redirect was followed or alternate endpoint invented. ZIP request ID is
`3ECC:590FF:C02F55:25DB36A:6AF4D1EC`; job-log ID
`59C5:29BEC6:C83D09:275F971:6AF4D1EC`. Both return the same32-byte Server Error
body/hash already below. These are two further read-only ZIP attempts after the
two historical attempts, not new native experiments. Evidence is retained in
`ci-connectivity-resume/service-probe-20261111T203521Z/` and
`redirect-boundary-20261111T203700Z/`. The underlying service/path cause remains
unknown; no source/network/Cloud setting fix is inferred. At20:49Z existing
canary43095045331/basic43094912450 remain final-state pending, and c79dcdf doc
runs43096508693/43096503264 remain queued. No native/model/review retry occurred.

This independent result's root-owned commit updates only four docs
(new plan/report, this continuation and integration cross-reference), after
fresh review. Query that commit's actual HEAD/basic CI separately. No failed,
queued or unverified gate below is waived; PR #33 remains DRAFT/open/unmerged.

Latest executable source is `b56226c1e824099f5335adf5559e2dc1ee238a06`.
PR #33 remains **DRAFT/open/unmerged**. This resume added only one standalone
APT-metadata diagnostic and two docs; all38 existing workflows, application
code, nine diagnostic pins and four ModelSpecs stayed byte-identical to9a1c64c.
Independent review found a zero-exit/helper-warning false positive; actual
workflow RED then fix/GREEN and all11 fixtures passed, also independently.

**APT prerequisite restored and accepted:** [run43094912715](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/actions/runs/43094912715),
job130781135579, passed strict direct APT with exit0/no warnings and fetched4881kB.
Root and independent reviewer verified artifact13890461693,1238 ZIP bytes/two
safe members, SHA256
`67e38e39730c738ea40e5b7c80c2daeef27da3abde0d6bb0fee1b6dac3a8f5f2`.
Receipt/log match source/run; elapsed3.259253483s, model/native0/0. Image is
ubuntu26/20261101.186.1; all ten proxy/CA-presence pairs remain false and helper
absent. Thus proxy absence was not sufficient to cause the earlier failures;
their underlying cause is still unresolved. No Cloud/network setting changed.

**One subsequent no-model canary already dispatched:**
[run43095045331](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/actions/runs/43095045331)
at the same b56226c source, job130781567056. APT/install/assets/native command
and upload/post steps report success; API top-level run/job remain
`in_progress`/null at the2026-11-11T20:26Z observation. This is **not accepted
native integration**. Its listed artifact13890257448 is720494 bytes, expected
SHA256 `bc01d9ea6e1ddc382f5b1866c3e82e13157082965e39b7021a7ea4dd0040306c`.
Two read-only download attempts returned HTTP502 and32-byte error bodies,
SHA256 `66f94f66a4663eb2a43d552b17609a828166862b7c5dba75b425301de772f858`;
these are **not ZIPs or validated artifacts**. No extraction/image/I420 audit
occurred. Both job-log requests also returned502. Do not rerun the canary to
replace missing evidence. Model work remains0; phase2 has not been applied.

Basic PR run43094923732 passed both jobs. Push run43094912450 has one successful
job and synthetic-unit still top-level `in_progress`, despite every listed step
including Complete job reporting success. Final basic acceptance stays pending.
Current-source Codex request comment6806401717 failed with "We couldn't complete
this review" (summary6798423567 at20:25:30Z). Its state flags report findings/
unresolved=true, but GraphQL has0 actual unresolved threads and no substantive
code finding was returned. A failed review is a blocked gate, never a clean
review. The old9a1c64c clean review cannot be relabeled for b56226c or later docs.

**Resume from existing evidence, without another native/model dispatch:** query
these existing run/job states and retry only artifact transport after service
recovery. Verify API ZIP digest/size/safe members, all PNGs/I420 report and actual
canary success, then fresh review of the concrete phase2 diff before its bounded
65-call budget. Preserve failed HTTP bodies outside the canonical ZIP path.
Current-HEAD basic CI/Codex and fresh review remain required before merge.
The two-doc handoff after b56226c has its own queried HEAD/checks; it changes no
runtime/workflow bytes and does not relabel b56226c's canary or review. Exact
commands/evidence are in the [resume plan](superpowers/plans/2026-11-11-public-onnx-action-frame.md#actual-connectivity-restored-canary-evidence-still-blocked).
Stage7 is incomplete; original0/4, expansion12/12, geometry/optics/full-S limits
below are unchanged. No Cloud publication/reconfiguration or local weights.

## Earlier checkpoint (through9a1c64c; preserved historical evidence)

Latest results documentation: PR #32 merged as
`48e79a7ed5aedf6daa5a62ff68d2225af7955ef1`, from source
`8e847da753d2c50af8ec5b6cbdba40bce774ed3d`, after four successful checks,
current-HEAD Codex without findings/no unresolved threads and fresh independent
ten-document review. Final documentation diff SHA256 is
`08f2f4093aa78d2862b3efaf8ec3b8eaf50fd7df54a7a1e7c4f29ba3f47e2f09`;
post-merge unit run43032709728 passed. Current branch is
`fix/public-onnx-action-frame`, based on that merge. Latest verified public
source is `585bc12a67d98fa71550fe5c8a2d7a60dc2f15e3`; [PR #33](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/pull/33) is **OPEN/unmerged**.

Public code/CPU verification is complete:22 targeted tests,383 full tests
without skips (root42.540s), all nine diagnostic pins plus four ModelSpecs
unchanged. Two fresh whole15-file reviews cleared first source
`5e39ef8201a0eaa1e04668fd7d3ba7467fb7f49a`; the four-file two-phase canary
amendment also cleared review (diff SHA256
`0d00ca2981770a08085191e476cd8ff7bd19e2b498e4fb83cbf16da7dcaf93df`).
This is code/CPU acceptance, **not native integration acceptance**.

The first source5e39ef8 had four APT/DNS setup failures in runs43038230330,
43038230299,43038230881 and43038230538. Later source585bc12's separate
no-model canary [43043845849](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/actions/runs/43043845849)
also failed **APT update/exit100 before installation**, with Pip/assets/native
steps skipped and zero artifacts. Across these **five failed CI jobs**, new
public native benchmark invocations/model calls are **0/0**. The65-call model
budget was never executed. Retained failure ledger/log hashes are in the
[integration checkpoint](STAGE7_INTEGRATION_VERIFICATION.md#public-action-frame-bootstrap-remains-blocked).

Source585bc12's four basic checks passed in runs43043854636/43043845622;
its completed current-source Codex review has no findings/no open threads
([comment6798423567](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/pull/33#issuecomment-6798423567)). Its actual canary recorded
all ten proxy/CA-variable presence/nonempty booleans false and scoped-helper
availability false. Ubuntu azure/archive/security mirror name resolution
failed; the underlying cause remains unresolved. Proxy absence is an
observation, not proof of causation, and selected Cloud status is not evidence
about the remote CI runner.

**STOP:** no more model jobs, phase2 application or canary retry until the
actual external CI runner's Ubuntu APT connectivity is restored and verified.
PR #33 must remain open; no failed native gate is waived. No Cloud publication/
reconfiguration, DNS/mirror/hosts/CA/trust change or gate relaxation occurred
or is authorized. The next root-owned commit changes only these three docs,
with basic CI/Codex only; its actual HEAD must be queried after creation.
Do not relabel the failed585bc12 canary as that later documentation HEAD.

Corrected-expansion source: PR #31 merged as `cb1e7bfe698fe3bc3df9540eeb7dc2557e671300` from
source `48bf4309cabe9d2e6e8b2fef952b9fb6f945b28a` after17 checks, Codex without
findings/no open threads and clear fresh final evidence review. Official
[run43012480495](https://github.com/rownlvh8875-coder/big-model-closed-loop-benchmark/actions/runs/43012480495) independently passes12/12 corrected-world
repeatability cases:24 fresh processes,1472 actual inferences/completed rows,
736 exact pairs and zero unknown cases; all13 archives/74 members/2048184 ZIP
bytes are verified. camera028/native_ramps/longer160 each pass4/4. Main unit
run43027151371 passed. The completed results are preserved by PR #32 above.

Longer160 remains a bounded prefix: all eight processes visit2/3 route lanes
and have5.95397990659991–7.634517723985033m maximum lateral deviation. This is
not correct sustained tracking/full-S or a driving score. The [expansion guide](STAGE7_MDV3_WORLD_FRAME_EXPANSION.md)
contains all12 cases, exact timings, truth summaries and13 full archive hashes.
The [integration record](STAGE7_INTEGRATION_VERIFICATION.md#rgb-and-i420-source-contract-audit)
retains the source-only RGB/I420 distinctions, the historical five-site legacy
inventory now migrated by this CPU-verified branch, and candidate-paint V2's16 startup
failures (native0/RGB0). V3 is execution-complete:16 normal native processes,
128 reads; root's strict replay is exact and fresh full independent evidence
review is CLEAR/root-accepted. Original scene gates pass2/4/candidate1/4, with62 PASS/66 inconclusive
image gates; candidate S_RL focused negative control fails and ramps lack
focused candidates. No whole-cohort geometry PASS is established. Original
0/4 FAIL, default non-adoption, physical-optics limits and Stage7 incompleteness
remain unchanged. No accepted heavy cohort needs a manual repeat.

Resume order is fixed; no parameters need to be re-decided:

1. Query the latest PR #33/HEAD/status using the [read-only commands in the public plan](superpowers/plans/2026-11-11-public-onnx-action-frame.md#failed-canary-and-current-external-blocker).
   Keep it OPEN/unmerged while native integration is blocked;585bc12 is the
   verified failed-canary source, not a future documentation commit SHA.
2. Obtain verified restoration of the **actual external CI runner's Ubuntu APT
   route**. Do not infer it from selected Cloud connectivity or invent a proxy,
   endpoint, resolver, mirror or trust configuration. No native/model retry or
   phase2 edit precedes this external prerequisite.
3. Only after that restoration, run **one fresh no-model optical canary** on
   the then-current ref with the reviewed unchanged parameters. Verify actual
   run HEAD, successful native exit and raw artifacts against API SHA/bytes/
   safe paths, PNGs and I420 plumbing report. Missing/failed evidence keeps
   the blocker; it does not authorize an automatic retry.
4. Only after accepted canary evidence, freshly review the concrete phase2
   diff applying the same bootstrap to the three model workflows, then the
   bounded source regression of **at most65 planned model calls**. Preserve
   strict failures, default renderer and every existing gate. Conditional main
   work remains a separate unexecuted budget after accepted actual merge.
   Any native/strict failure keeps PR #33 open; no dormant/heavy matrix replay.
5. Preserve completed PR #31/PR #32/V3 data and V2 failures. Physical optics,
   renderer-wide semantics, full-S/sustained tracking, model ranking and
   Stage7 completion remain separate open work. No local official weights.

- PR #15 merged as `0c678facbf72c269c2453f472e64d8192b70d675` after verifying
  exact HEAD `f1dc88d476942de05f913cbc828a5fa5912e78a3`, nine checks,
  completed Codex review, no unresolved threads and both 32-process cohorts.
- PR #16 merged as `1d4a236cb85f4af3b94d6289b81aac89665f4c4e` after verifying
  exact HEAD `696008be2c9fa9a91ca5c928fb8f2462fc36f496`, nine checks,
  completed Codex review, resolved Xvfb finding and all new 32 raw receipts.
- PR #17 documentation merged as `a7726a3112ed48fda4d430ebfc5588032807e3fd`.
- PR #18 sampler diagnostics merged as `177103b1b5bc47586d3366d542299f7cf4f28675`
  after exact source HEAD `3adc288f244e001a22ce69ce73f0fa7d514ce98a` passed
  nine checks, current-SHA Codex review, independent review and full 32-process
  artifact revalidation. No default renderer change or repair promotion.
- PR #19 documentation merged as `ee3ded6e71b8b2cb8c5603c1c934c1eac20d1841`.
- PR #20 cache history merged as `465bf0c49a585fecb8ad313cac3b29e96736b8b6`
  from final source `e3df7d1a74c2d7d7e6e2ac1cc3c3421da7b65eb8` after all
  nine checks, current-SHA Codex review without findings, fresh independent
  review, **259 local tests** and complete 24-process artifact revalidation.
- The PR #18 source had **248 passed, no skips** and four final native sampler
  smoke processes. PR #20 adds a separate final-validator local six-process
  cache case; earlier capture validation and its five processes remain separate.
- PR #21 shadow-feedback isolation merged as
  `96069779c85a691a81d119f27cafe39160c70cfa` from final source
  `ce1015973fc35332cc5a217ea07adfa21e7bfdcc` after all **14 checks**,
  current-SHA Codex review without findings/no open threads, clear independent
  source/docs reviews, **281 local tests without skips**, and exact independent
  revalidation of the new 48-process feedback and old 32-process sampler cohorts.
- PR #22 completed-result documentation merged as
  `329b400f12999526157c5db24b27f70001ed57b4` from exact source
  `1a17b344be10bbfb62bb4077581a6ba40d7a1464` after four checks, Codex review
  without findings/no open threads and a fresh independent documentation review.
- PR #23 opaque ordering merged as `d1e209d61af5cfa7c482fe09712f85f7496958e6`
  from exact source `983732f8e4713686a669a16058e6a93da871a620` after nine checks,
  current-SHA Codex review without findings/no open threads and clear independent
  eight-file review. Run 42968294569 completed 5/5 jobs with all five artifact
  API SHA/size/safe-path checks and exact four-case/final regeneration.
- PR #24 completed opaque/depth documentation merged as
  `19db37e4e0e85af4377ce5b796e64a2c8934f34f` from exact source
  `55c17181dcc8b535ac3b07e0583dca1c4ce9a64c` after four successful checks,
  completed Codex review without findings/no open threads and a clear fresh
  independent four-document review. Main unit run **42978229606** passed.
- PR #25 experimental official-model renderer candidate merged as
  `e840022a73879164b4923f77dbb4aabaf1112131` from exact HEAD
  `0fbebed2358610a773d317ef8e857acf6ddf5c98` after nine checks, completed
  current-SHA Codex review without findings/no open threads and a clear
  independent raw-evidence review. **313 local tests passed without skips**.
- Candidate native module SHA256 is
  `5a9058102004e2f5eaa4c9dcab4c24d97a9d42702b7a9e7c248c4f576a30d22e`.
  Source candidate run **42979680883** completed 5/5 jobs, with all five API
  archive SHA/size/safe-path checks and exact four-case/final raw regeneration.
  Eight unique UUIDs/nonces and two distinct same-runner PIDs per case executed
  96 official model steps. Every required field matched in all 48 paired steps:
  **candidate 4/4 PASS**, historical unmodified original **0/4 PASS (FAIL)**.
- PR #26 completed results documentation merged as
  `1077144170346e23279a91c832ce414534f377fe` from exact source
  `0c8b86a501457b754ef3a90fd2535a566d75d54b`, after four successful checks,
  completed Codex review without findings/no open threads and a clear fresh
  independent four-document review. Both model cohorts and the cross-cohort
  comparison are fully recorded in `STAGE7_MDV3_RENDERER_CANDIDATE.md`.
- PR #27 merged as `bdcf91e4d3a98399503a0ba215b66920b0436c08`. Its frozen
  executable source is `e84369c9f7f461a59c8d506b8b9efb2312297c03`;
  source run **42987993022** completed all13 jobs. Root and fresh independent
  review verified all13 API archive sizes/SHAs/safe paths and exact raw case/
  final regeneration:24 fresh UUIDs/nonces,1472 actual inferences/completed
  rows,736 paired exact rows. camera028/native_ramps/longer160 each pass4/4
  **legacy-action repeatability only**, with no first mismatch/incomplete row.
  Source passed17 checks and Codex review without findings/no open threads.
  **329 local tests passed without skips**,16 also in the pure NumPy environment.
  Final documentation-only HEAD `46a77106e1bdceaa11e9001c32100250d1a82306`
  separately passed4 applicable checks, current-HEAD Codex without findings/
  no open threads and fresh three-doc review; main unit43003435159 passed.
- **Confirmed model-to-world boundary defect:** legacy model FRD positive
  curvature is rightward; unchanged virtual FLU yaw integration treats it as
  leftward. The missing fixed right-handed body rotation is diag(1,-1,-1),
  determinant+1; world curvature must negate model curvature, acceleration
  stays unchanged. Pinned parser/publisher/controller source and nine pure
  signed/zero/nonzero-heading cases confirm this; no controller/plant ran.
  Source/model outputs, all historical states/actions/poses and gates remain
  unchanged. Every legacy candidate pass is repeatability-only, not motion
  validity, tracking or model quality. All four160-step cases visit only the
  first route lane (active index0), with39.0089–41.1555m maximum virtual lateral
  deviation. Eight seconds/nominal64m does not prove full S traversal.
- The separately versioned opt-in model-FRD→world-FLU action adapter is
  implemented around the unchanged audited policy, preserving raw outputs,
  I420 and states. Generic consumers are a separate remaining boundary.
  A new complete-only original2seeds×2S×12×2 corrected source gate has now
  passed4/4 in run43005087003 after five-archive/raw independent acceptance.
  It has8 fresh processes/96 actual inferences/completed rows and48 exact
  pairs, no mismatch/incomplete. First-observation32 offline comparisons
  preserve initial controls/input/raw/parent/state without new inference.
  All8 native statuses0; actual ORT1.31.1CPU/basic/noninjected. The reviewed plan is
  `superpowers/plans/2026-11-11-mdv3-world-frame.md`.
  Detailed legacy results,13 archive hashes, coordinate proof and CPU costs:
  `STAGE7_MDV3_CANDIDATE_EXPANSION.md`. Original-renderer0/4 remains FAIL.
  Query actual HEAD/PR/Actions before merge or further pushes; do not rerun the
  completed heavy legacy expansion simply for documentation.
- Automatic merged-main model replication **42981493726** completed 5/5 jobs
  and also passes candidate 4/4. All five API archive SHA/size/safe-path checks
  and exact raw case/final regeneration passed; fresh independent read-only
  main-evidence review is clear. Unit main **42981493834** passed.
  Both cohorts have 16 unique UUIDs/nonces and 192 actual model steps without
  identity reuse, with two distinct same-runner PIDs per case. A read-only
  cross-cohort comparison also matches all four processes per case across all
  required fields and initial/configuration receipts (six pair combinations
  per case,288 row checks reusing192 model steps). Hardware identities were
  not retained; no hardware-equivalence claim follows. Main-evidence
  review and revised prospective expansion-plan review are clear. Do not
  launch another manual repeat. Results-documentation PR #26 has now merged;
  that legacy expansion later completed in PR #27/run42987993022; do not
  rerun it. Corrected expansion has its own separate prerequisites below.
- PR #28 historical integration documentation merged as
  `e0e220688e8d3c0254d04f8fc28dca02e1824796`, from exact source
  `09b799fda7d894a9ab6340435bd6b80f3b31d44d`, after four successful checks,
  completed current-HEAD Codex without findings/no unresolved threads and
  fresh seven-document scientific/source-link review. The202-file historical
  audit/findings remain immutable. No native/model cohort was repeated.
- PR #29 opt-in model-to-world bridge merged as
  `a5ef72ed3f492857eadd4b1198dbba381312aa80`, from exact source
  `df0f8803f6611e384d3752350fbffe007d16e7bd` after nine successful checks,
  completed current-HEAD Codex without findings/no unresolved threads, clear
  independent code/evidence reviews and fresh eight-file scientific/workflow/
  doc review. Source full342/342 tests passed without skips in18.169s;
  13 new contracts also pass independently and in NumPy-only aggregation.
  Adapter SHA275f5359a975d9e152f61df74cd57803e1322e1f9618784f0993e780516ec092;
  runner SHAcd57c4d407e96459921ca61c78eb81ef55851cd4fafa92ca917bbc7f494a3e38.
  Existing legacy producers/readers/core/specs/workflows remain byte-identical.
- Automatic merged-main corrected run **43006858419** completed5/5 jobs. Root
  and fresh independent review verified all5 API archive SHA/size/safe paths
  and exact raw case/final4/4: another8 processes/96 actual inferences/rows,
  48 exact paired rows. Main unit **43006858385** passed. Both corrected
  cohorts/allTEN archives are independently accepted; do not substitute one
  cohort for the other or manually repeat completed work. Source cases span only0.6s/nominal4.8m,
  maximum virtual lateral errors.086774934–.090706450m and zero intrusion.
  Those unscored observations do not establish full-S/quality/real optics.
  Read-only two-cohort all-pairs comparison covers16 distinct UUIDs/nonces,
  24 pair combinations/288 exact row checks reusing192 actual steps; original
  repeat metadata is unchanged. Fresh independent cross-cohort review is clear.
  All16 identities are disjoint from40 prior legacy model-process identities;
  no hardware identity/equivalence was measured.
  Completed results documentation PR #30 merged as
  `5e42eff117218725e5e211ac63a98eb761789be6`, from exact docs source
  `f1327940faac9f3c1e6c5b09b33eca8c71416a8e`, after four successful checks,
  completed current-HEAD Codex without findings/no open threads and fresh
  nine-doc review. Main unit43010693730 passed. Both baseline cohorts and
  results-doc merge prerequisites are fulfilled; no manual repeat is needed.
- The corrected expansion source checkpoint had361 passing local tests without
  skips,19 dedicated contracts and clear pure NumPy/full/failed reaggregation.
  PR #31 and run43012480495 are now integrated and independently accepted as
  recorded above. Nine dependency pins and legacy sources stay byte-identical.
  Protocol: `superpowers/plans/2026-11-11-mdv3-world-frame-expansion.md`;
  result: `STAGE7_MDV3_WORLD_FRAME_EXPANSION.md`. No automatic heavy main repeat.
- The new source passed **298 local tests without skips**. Two real production
  `both_unsorted` OFF processes passed native/bin/nonce controls and matched
  every source/warp/I420 field **10/10**, with fresh shared cache cold→populated.
  Evidence: `output/opaque-order-source-smoke/`. This validates the separate
  before-provider implementation path; no four-case or official gate is implied.
- The new 32-process source cohort is now fully revalidated: 32 unique UUIDs/
  nonces, eight same-runner PIDs per case and preserved CPU bin setup/capture/
  restore metadata. Both unsorted conditions match all image fields 40/40
  across four cases; original/Both state-sorted I420 matches 38/40 and 36/40.
  This is a policy effect in the balanced static matrix, not unique causality,
  renderer equivalence or the official model gate. Details: `STAGE7_OPAQUE_ORDER.md`.
- Automatic merged-main opaque run **42969968780** completed 5/5 jobs with
  all five API archive SHA/size/safe-path checks and exact raw case/final
  regeneration: 32 UUIDs/nonces, eight same-runner PIDs per case. Original
  state-sorted I420 is 37/40, Both state-sorted 36/40; both unsorted arms again
  match every field 40/40, complete 4/4. Unit run **42969968794** passed.
  The native module SHA remains unchanged from tested source 983732f.
- Local terminal-depth V2 is now complete: eight valid native processes,
  unique PIDs/UUIDs/nonces, statuses zero and one truthful extraction per
  custom receipt. All eight 8,388,608-byte atlas files are exact matches with
  5,347 nonclear texels; raw/binary/clock/state/cache revalidation and exact
  comparison passed. This bounded one-scene result is separate from the OFF
  matrices and does not promote renderer equivalence or an official gate.

The user authorized continued development and gated PR merges. Do not publish
or reconfigure the cloud environment. API access now works with supplied
GitHub authentication; never inspect/print credentials. Use the existing
isolated checkout, not a new worktree.

## Evidence already acquired and independently revalidated

Full details, first-difference RGB values, per-arm rates, artifact IDs, ZIP
SHA256 digests, limitations and source references are in
`STAGE7_RGB_SCHEDULER_FINDINGS.md`. Method: `STAGE7_CAPTURE_SCHEDULE_ISOLATION.md`.
New sampler defect, 32-process results, all archive digests and runtime limits:
`STAGE7_SHADOW_SAMPLER_ISOLATION.md`.

- Sampler run 42942700897: all five jobs/archives verified, 32 UUIDs, eight
  same-runner PIDs per case; all case/final summaries exactly regenerated.
  Original OFF source Road/Wide 27/40 each, I420 22/40; linear OFF source
  38/40 and 40/40, I420 38/40, only 3/4 complete static cases. The failure is
  seed 20261109 left-right: Road/I420 first step 2; I420 differs at 2 and 7.
  Both terminal-observer ON arms matched 40/40 primary frames, but the observer
  runs after all primary frames, so cannot establish a repair to earlier frames.
  Fixed arm order and process/cache history remain confounds.
- Sixty-four controlled inherited-state GPU observations validated actual atlas
  binding and nonshadow sampler: 32 original with depth comparison enabled,
  32 linear with comparison disabled. This violates/fixes the GL sampler type
  consistency rule, but does not prove unique drift causality or shadow accuracy.
  Original-versus-linear images/I420 all differ: semantics changed. No default
  switch is justified. Local linear OFF/ON source Wide also matched only 6/10.
- Shared-source regressions 42942287909 (16 processes/4 jobs), 42942287958
  (32/5), 42942287899 (32/5): every archive digest checked and all summaries
  exactly regenerated. Relevant capture/workflow/validator inputs equal at
  tested source 850172b and final source 3adc288. Default path has no sampler
  diagnostic receipt. Superseded 42942288117 is cancelled, with four ZIPs and
  seven validated partial original-OFF receipts; it is not a passed matrix.
- PR #18 merged-main cohorts are complete and independently revalidated:
  sampler **42944861575** (32 processes), capture order **42944861604** (32),
  PSSM **42944861717** (32), raw clock **42944861577** (16). All 19 archive
  SHA/size/safe-path checks passed; every case/final summary reproduced exactly.
  Sampler original OFF source Road/Wide 31/40 and 32/40, warped 31/40 and
  35/40, I420 26/40; other three arms every field 40/40. Capture original
  I420 21/40; other arms 40/40. PSSM original sequential I420 25/40; other
  arms 40/40. Four raw-clock summaries exactly reproduced. Full ledgers and
  limits are in `STAGE7_SHADOW_SAMPLER_ISOLATION.md`; source unit run
  **42944861578** passed. These repetitions do not erase earlier failures.
- PR #20 merge push main cache cohort **42951160118** completed 5/5 jobs and
  was independently revalidated from all five archives/snapshots and 24 native
  receipts. Shared/isolated/disabled I420 matched 19/40, 34/40 and 29/40;
  source unit run **42951159987** passed. Do not repeat this completed cohort.
- PR #21 source cohorts are complete: feedback **42957706605** (48 native
  processes, 128 GPU rows) and sampler **42957706445** (32, 64). All ten API
  archive SHA/size/safe-path checks and every case/final summary reproduced
  exactly. Full results and ledger: `STAGE7_SHADOW_FEEDBACK.md`.
- The merge automatically started separate main-source `9606977` cohorts:
  feedback **42961355528** completed 5/5 jobs; all five API archive SHA/size/
  safe-path checks and exact case/final recomputations passed, with 48 UUIDs,
  12 same-runner PIDs per case and 128 GPU rows. OFF I420 baseline/linear/
  guard/both matched 36/40, 36/40, 35/40, 32/40; complete cases 3/4, 2/4,
  3/4, 2/4. Sampler
  **42961355395** completed 5/5 jobs and all five API archive SHA/size/safe-path
  checks and four-case/final recomputations exactly passed: 32 UUIDs, eight
  same-runner PIDs per case, 64 GPU rows. Original OFF source Road/Wide 27/40
  and 30/40, warped 27/40 and 35/40, I420 23/40 (17/32 post-warmup), zero
  complete cases; other three arms every field 40/40, 32/32 post-warmup and
  4/4 static cases. Full five-archive ledger: `STAGE7_SHADOW_FEEDBACK.md`.
  Unit run **42961355303** passed. Both automatic cohorts are complete;
  preserve their negative results rather than manually repeating them.

- Original source-pixel run 42924910245: four native jobs + aggregate,
  eight instrumented MD-V3 processes, 12 ONNX steps each, 96 retained source
  RGB images re-decompressed/SHA-checked; uploaded summary exactly reproduced.
- PSSM scheduling runs 42927840424 and 42930483265: 32 processes each,
  all ten ZIPs verified and both full aggregates exactly reproduced.
- Camera-order/tick isolation run 42934781823: 32 distinct UUIDs, eight
  distinct same-runner PIDs per case; all five ZIPs and aggregate verified.
  Original Road-first I420 27/40; Wide-first, paired-one and paired-two 40/40
  each. Two ticks can match, so fewer ticks are not a necessary explanation.
- Shared-capture regressions 42933830938, 42933831001, 42933831083 succeeded;
  the relevant workflow/capture/validator inputs are identical at the final
  source HEAD. Four raw pixel-clock summaries and the 32-process PSSM summary
  were regenerated exactly; render-causality ZIP verified. Its six worlds
  share one Python process, unlike the independent-process matrices.
- Automatic merged-main order/tick run 42936911857 also completed and was
  revalidated from all 32 receipts and five archive digests: original I420
  22/40, each experimental mode 40/40. This is an independent CI repetition,
  not proof of an original moving-model repair.
- Historical callback runs 42819410983 and 42822587924: all sixteen archive
  SHA/size checks and comparison regenerations succeeded; 96 profiled ticks
  in each experiment put PSSM before Chase. CPU order is not GPU draw proof.
- Superseded matrix 42933831409 was cancelled after the Xvfb workflow fix;
  never count it as a passed experiment. Status 5 requires a fresh valid
  native receipt; stale/missing/invalid output and native failures still fail.

Local capture modes sometimes disagreed despite their CI counterparts
matching. A local hash-seed pilot (unset vs 0, ABBA, two independent repeats
per treatment, seed 20261109 left-right) matched 10/10 in both groups; it
provided no discriminating repair evidence. The external CPU-load pilot also matched 10/10 in two independent loaded
processes, despite median pair wall time increasing from about 4.3–4.5s to
9.2–9.7s. It did not reproduce disagreement in this one case. Workers were
stopped; preserve this limited negative result, not a universal timing claim.
Those earlier timing pilots established no repair. The later official-model
candidate 4/4 is recorded separately below; historical original 0/4 remains.

## Completed cache-history experiment and next hypothesis

The earlier four-process ABBA pilot (seed 20261109 left-right) matched shared
I420 8/10, isolated 10/10. Its shared source Road/Wide matched 8/10 and 6/10;
cache population was recorded outside native lifetimes under
`output/cache-order-pilot/`. It motivated the completed balanced experiment;
a directory inventory is not proof of a cache hit or unique cause.

PR #20's independent CI run **42948547486** completed **5/5 jobs**. All five
archive API hashes/sizes and safe paths, all retained cache snapshot rehashes,
four case summaries and the aggregate were verified: **24 unique native UUIDs
and six distinct same-runner PIDs per case**. Original sampler, Road-first,
PSSM/Chase, two task ticks and uninstrumented primary capture were preserved.

| Cache arm | Source Road/Wide /40 | Warped Road/Wide /40 | I420 /40 | Complete static cases /4 |
| --- | --- | --- | --- | --- |
| shared | 23/23 | 23/29 | 19 | 0 |
| isolated | 34/38 | 34/40 | 34 | 3 |
| disabled | 37/35 | 37/35 | 32 | 2 |

Isolated still fails 20261110 left-right: I420 4/10, first step 2, differences
2, 5, 6, 7, 9, 10. Disabled-first coincides with right-left and disabled-last
with left-right, so scene/order confounding prevents a causal order claim.
No cache arm is a strict 4/4 repair. Full per-case/order and cross-condition
rates, archive SHA/byte ledgers, logs and causal limits are in
[STAGE7_SHADER_CACHE_HISTORY.md](STAGE7_SHADER_CACHE_HISTORY.md). Evidence:
`output/stage7-remote-evidence/run-42948547486/{recomputed,totals,verified_archives}.json`
and `revalidation.log`. Cancelled **42947832747** and **42948096573** retain
all eight verified partial ZIPs, not full 24-process cohorts.

The final-format local six-process case also passed the final validator with
all existing summary fields exact. Shared/isolated/disabled I420: **8/10,
10/10, 8/10**; shared differs at 2 and 7, disabled at 4 and 8. Retained result:
`output/cache-matrix-local/seed-20261109/s_curve_left_right/final_validator_recomputed.json`.
It is distinct from the earlier four-process pilot and the CI cohort.

A new terminal-only local probe records four original shadow post-region
bindings: depth attachment `GL_TEXTURE` object 1 at level 0 and active atlas
texture 1 with `use_pssm=1`; both shadow camera initial states were empty.
Retained evidence: `output/stage7-remote-evidence/shadow-feedback-terminal-probe.json`.
This supports a potential read/write feedback binding hypothesis, not a
per-primitive trace, actual atlas-fetch proof or unique renderer cause.
The [feedback plan](superpowers/plans/2026-11-11-shadow-feedback-isolation.md)
is implemented and its 48-native-process source cohort is complete. Each of
four conditions used two OFF repeats plus one terminal-only ON process per
case. All four case/final summaries exactly revalidated; 48 UUIDs, 12
same-runner PIDs per case, and 128 terminal GPU rows were verified.

| Feedback condition | Source Road/Wide /40 | Warped Road/Wide /40 | I420 /40 | Complete static cases /4 |
| --- | --- | --- | --- | --- |
| baseline | 36/39 | 36/40 | 36 | 3 |
| linear | 37/37 | 37/38 | 36 | 2 |
| shadow_guard | 37/36 | 37/40 | 37 | 3 |
| both | 35/34 | 35/37 | 33 | 2 |

No condition repaired strict 4/4 equality. Every first-running condition fails
its case; two second-position conditions also fail. Latin-square assignment
balances which condition starts first but fixed seed/scene orders, process/cache
history and OFF0 → OFF1 → ON0 sequencing still confound causal interpretation.
Terminal controlled-state bindings validate 32 rows in each of four intended
classes, with all 128 pre/post GL errors zero. Actual RGB samples/buffers are
8/1 and shadow 0/0; query-only sums span 1.657115–1.993208 ms per ON process.
These are not per-primitive fetch traces or total-overhead measurements.
Full rates, firsts, cross-condition image changes and all ten source-cohort
archive digests/byte sizes: [STAGE7_SHADOW_FEEDBACK.md](STAGE7_SHADOW_FEEDBACK.md).
The separate old-sampler regression matches original OFF I420 27/40 and
source Road/Wide 30/40 and 31/40, warped 30/40 and 35/40; other arms all 40/40.
Its 32 processes and 64 binding rows preserve compatibility, not a repair claim.

The automatic main feedback repetition **42961355528** independently reproduces
failure of every condition to match strict 4/4:

| Main feedback condition | Source Road/Wide /40 | Warped Road/Wide /40 | I420 /40 | I420 post-warmup /32 | Complete static cases /4 |
| --- | --- | --- | --- | --- | --- |
| baseline | 36/38 | 36/40 | 36 | 28 | 3 |
| linear | 37/37 | 37/38 | 36 | 29 | 2 |
| shadow_guard | 35/36 | 35/40 | 35 | 28 | 3 |
| both | 32/37 | 32/40 | 32 | 25 | 2 |

The six failed same-condition OFF comparisons are below; every other case/
condition has no source/warp/I420 difference across all ten frames.

| Seed | Scene | Main feedback condition | I420 /10 | First I420 | I420 different steps |
| --- | --- | --- | --- | --- | --- |
| 20261109 | left_right | baseline | 6 | 5 | 5, 7, 8, 10 |
| 20261109 | left_right | linear | 8 | 2 | 2, 7 |
| 20261109 | right_left | linear | 8 | 5 | 5, 6 |
| 20261110 | left_right | shadow_guard | 5 | 2 | 2, 3, 6, 7, 8 |
| 20261110 | left_right | both | 7 | 2 | 2, 6, 8 |
| 20261110 | right_left | both | 5 | 3 | 3, 5, 7, 9, 10 |

The cyclic orders and first-/second-position failure pattern recur, without
isolating a unique order/cache cause. Main OFF0/ON0 totals equal same-condition
OFF totals but remain temporal/process observations; baseline-to-linear/both
cross-condition matches are 0/40 for every field, and baseline-to-guard matches
source 32/29, warp 32/35, I420 28/40. Full per-case source/warp firsts,
comparisons and all five archive SHA/byte sizes are in the feedback guide.
Main feedback's 128 GPU rows again validate 32 rows per class, zero pre/post
GL errors, actual RGB samples/buffers 8/1 and shadow 0/0. Its summed query
duration range is 1.684994–4.932800 ms per ON process, separate from the
source cohort's 1.657115–1.993208 ms; neither is full instrumentation overhead.

Earlier combined OFF local smoke with a populated cache matched all fields
10/10; the supported local ON state setup showed RGB 4/1 and shadow 0/0.
A later **fresh-shared-cache `both` OFF** pair failed: source Road/Wide 7/10
and 8/10, warped 7/10 and 10/10, I420 7/10, first I420 step 4, differences
4, 6, 8. Retained: `output/shadow-feedback-local/fresh-mesa-both/comparison.json`.
Its generic schedule comparator's original-control flag must not label the
experimental `feedback_both` treatment as original renderer output.

A separate local two-process `both` plus edited-terrain explicit-gradient
prototype also failed: source Road/Wide 6/10 and 8/10, warped 6/10 and 10/10,
I420 6/10, first step 2, differences 2, 4, 5, 8. Retained:
`output/terrain-gradient-pilot-v2/{run-0,run-1,comparison}.json`.
It preserves the vertex shader and explicitly edits the fragment shader;
it is outside the current feedback schema, has no observer/official weights,
and uses shared fresh cache cold → populated without a randomized unmodified
control. The earlier v1 anchor assertion failed before native capture/JSON;
log: `output/terrain-gradient-pilot/run-0.log`. These negative prototypes do
not establish a unique gradient cause. The next source-review hypothesis is
per-camera `ShaderTerrainMesh` view-data lifetime/LOD; no validated effect or
repair is recorded yet.

The preregistered local llvmpipe worker ABBA pilot is complete:
`default_0 → zero_0 → zero_1 → default_1`, `LP_NUM_THREADS` unset versus `0`,
one fresh shared cache per arm (cold → populated), four unchanged original
Road-first processes for 20261109 / left-right, no observer/shader/model.
All four launcher statuses were zero, with four distinct native UUIDs/PIDs.
Default source Road/Wide matched **8/10 and 6/10**, requested-zero **8/10 and
8/10**; both warped Road/Wide matched **8/10 and 10/10**, I420 **8/10**, first
difference **2**, differences **2, 7**. Whole-process wall times in ABBA order:
**65.803, 112.260, 111.605, 61.028 s**, not pure worker overhead. Retained:
`output/llvmpipe-worker-pilot/{plan,execution_receipts,comparisons}.json`, native
receipts/logs and before/after cache SHA manifests. Mesa documents zero as
disabling threading and pinned source reads the setting, but there is no actual
worker trace. Requested zero is not a complete fix; this single-case fixed
order/cache comparison does not establish necessary parallelism or unique
causality. A new CI matrix is not needed to falsify this complete-fix candidate.

Workspace-only apitrace v2 ABBA capture is complete: `off_0 → on_0 → on_1 →
off_1`, four valid native JSON, zero raw statuses and four unique UUIDs/PIDs.
OFF source Road/Wide matches 8/10 and 8/10, warped 8/10 and 10/10, I420 8/10
(post-warmup 7/8), first 2, differences 2 and 7. ON source matches 7/10 and
2/10, warped 7/10 and 10/10, I420 7/10 (post-warmup 5/8), first 7,
differences 7, 9, 10. Whole-process ABBA wall times are 81.540, 72.697,
81.861, 77.912 s, not pure overhead. All four JSON/logs, cache/native SHA
receipts, comparisons and both complete traces remain in
`output/apitrace-draw-pilot-v2/`; full trace sizes/SHA256 are in the feedback
guide. The earlier attempt retains valid OFF0 but failed ON0 `ERROR`/partial
trace under `output/apitrace-draw-pilot/`, not a full valid matrix.
V2 initializes Python's default SIGINT handler before runpy of the original
module in **all** arms. Capture/rendering source remains unchanged; the tracing
tool hides program-binary formats, changing driver capability as well as timing.
Bounded read-only trace forensics is complete, with reports under
`output/apitrace-draw-pilot-v2/analysis-agent/`. Full call counts are
106555/106580; each trace has 2901 geometry draws and 192 buffer passes.
Eight shader-source submissions and 322 ordered CPU texture uploads match
full arguments/blob SHA. The first non-timestamp difference, call 9027,
program 1's 100-matrix `p3d_TransformTable`, changes 828 floats in actually
used slots 0–68, affecting startup draws 9029/9375/9738. Slots 69–99 are equal
and Panda identity-fills unused slots; it is not differing padding.
Only startup passes 19–21 differ in unordered geometry/uniform inputs; every
primary/control pass matches analyzed geometry/explicit-uniform/constant-vertex
input multisets. Geometry order differs in 53 passes; 2898 matched draws
have identical active sampler/CPU texture inputs. First primary order change:
pass 67 / FBO 3, ON0 skybox call 35777 → terrain call 35823, ON1 terrain
call 35802 → skybox call 35828;
following Wide reads 37381/37387 align with its first source-frame mismatch.
Order also changes on equal frames, so necessity/sufficiency is unproven.
Six tracked skybox GL_MULTISAMPLE differences occur only on main FBO 7, none
on HDR FBOs 3/5; full GL state/GPU atlas contents were not reconstructed. Existing
original-path hazards and trace capability/timing changes prevent unique-cause
or GL-repair claims. Pinned Panda render-state/bin comparators use attribute,
vertex-format, munged-data and transform pointer ordering; this is source
behavior, not a demonstrated image-drift cause.

The local **Both plus opaque-bin modifier** v3 pilot is complete at
`output/opaque-bin-pilot-v3/`: `state_sorted_0 → unsorted_0 → unsorted_1 →
state_sorted_1`, four unique native UUIDs/PIDs, all raw statuses zero, raw JSON
SHA/request-nonce receipts and unchanged strict wire validation. It used one
fresh shared Mesa cache per arm (cold → populated), seed 20261109 / left-right,
observer OFF/no GL query/profiler, no shader changes or extra ticks.

| Local bin treatment on Both | Source Road/Wide /10 | Warped Road/Wide /10 | I420 /10 | First I420; different steps |
| --- | --- | --- | --- | --- |
| state-sorted, type 2 | 9/5 | 9/10 | 9 | 9; 9 |
| unsorted, type 1 | 10/10 | 10/10 | 10 | none |

Typed bin reads are 2 → 2 versus 2 → 1 before primary captures. Whole-process
ABBA wall times are 82.702, 78.100, 71.165, 68.015 s, not pure sorting cost.
Within each state-sorted process post-warmup Road/Wide/I420 has 2/2/2 unique
hashes, versus 1/1/1 for each unsorted process; those within-process counts
are separate from two-process repeatability. Same-index treated-frame
membership in either state-sorted repeat is 16/20 for Road/warped Road/I420,
20/20 for Wide/warped Wide. Membership is not equivalence proof, tolerance
or an alternate gate. Fixed ABBA/cache history and one case still confound
causality; local unsorted 10/10 is not a repaired official 4/4 gate.

V1's in-memory pose-tuple validation failed before writing, losing native JSON;
log/cache/failure metadata remain under `output/opaque-bin-pilot/`. V2 saved
valid observed JSON, but retained wrapper status 1 from the in-memory tuple
check; data/failure metadata remain under `output/opaque-bin-pilot-v2/`.
Neither is included in v3's four successful processes. V3 writes and reloads
JSON before unchanged strict validation; no native criterion was relaxed.

The [opaque-order isolation plan](superpowers/plans/2026-11-11-opaque-order-isolation.md)
is now implemented and its source cohort **42968294569** is complete. Four
conditions cross original feedback_baseline / feedback_both with opaque type
2 / 1, using two independent OFF repeats per case and cyclic Latin order:
**32 native processes, 32 unique UUIDs/nonces and eight PIDs per case**. All
five archives and every case/final summary exactly revalidated.

| Opaque condition | Source Road/Wide /40 | Warped Road/Wide /40 | I420 /40 | Post-warmup I420 /32 | Complete static cases /4 |
| --- | --- | --- | --- | --- | --- |
| original_state_sorted | 38/38 | 38/40 | 38 | 30 | 3 |
| original_unsorted | 40/40 | 40/40 | 40 | 32 | 4 |
| both_state_sorted | 36/36 | 36/40 | 36 | 29 | 3 |
| both_unsorted | 40/40 | 40/40 | 40 | 32 | 4 |

Only the two state-sorted cases below fail; all other condition/case image
fields match 10/10. Full tables, execution orders, raw evidence paths and the
complete five-archive SHA/byte ledger are in
[STAGE7_OPAQUE_ORDER.md](STAGE7_OPAQUE_ORDER.md).

| Seed | Scene | Opaque condition | I420 /10 | First source Road/Wide | First I420 | I420 different steps |
| --- | --- | --- | --- | --- | --- | --- |
| 20261109 | left_right | original_state_sorted | 8 | 5/4 | 5 | 5, 7 |
| 20261110 | left_right | both_state_sorted | 6 | 2/4 | 2 | 2, 7, 8, 9 |

Cross-sorting image equality is original source 62/66 of 80, warp 62/76,
I420 58/80; Both source 62/58, warp 62/66, I420 48/80. Thus policy changes
observed repeatability in this balanced matrix without proving byte/rendering
equivalence or a unique microcause. The CPU bin receipts preserve original
index 2/name opaque/sort 20/active true, requested type 2 or 1 through capture
and restoration to 2. This OFF matrix has no GPU queries or actual per-draw trace;
previous GL renderer/sample/sampler observations are not new cohort evidence.
Actual setup logs record Python 3.11.18, MetaDrive 0.4.3, Panda3D 1.10.13,
NumPy 2.4.6 and OpenCV 5.0.0.93; `runtime-log-evidence.json` retains those package observations,
not a queried GL renderer.

The separate automatic main repetition **42969968780** is now complete and
exactly revalidated from all 32 raw receipts and five verified archives.

| Automatic main opaque condition | Source Road/Wide /40 | Warped Road/Wide /40 | I420 /40 | Post-warmup I420 /32 | Complete static cases /4 |
| --- | --- | --- | --- | --- | --- |
| original_state_sorted | 37/37 | 37/40 | 37 | 30 | 3 |
| original_unsorted | 40/40 | 40/40 | 40 | 32 | 4 |
| both_state_sorted | 36/36 | 36/40 | 36 | 29 | 3 |
| both_unsorted | 40/40 | 40/40 | 40 | 32 | 4 |

| Seed | Scene | Automatic main condition | I420 /10 | First source Road/Wide | First I420 | I420 different steps |
| --- | --- | --- | --- | --- | --- | --- |
| 20261109 | left_right | original_state_sorted | 7 | 2/4 | 2 | 2, 9, 10 |
| 20261110 | left_right | both_state_sorted | 6 | 2/4 | 2 | 2, 7, 8, 9 |

All other main condition/case image fields match 10/10. Main cross-sorting
matches original source 59/63 of 80, warp 59/76, I420 55/80; Both source
62/58, warp 62/66, I420 48/80. The five-archive SHA/byte ledger and full
case tables are in the ordering guide. This reproduces static unsorted 4/4,
not renderer equivalence or the original moving-model gate. Requested CPU bin
and restoration controls pass; the new cohort adds no GL renderer/sample/
sampler observations or draw trace. No manual repetition is needed.

The supported module sets the bin before provider creation, independently
from the earlier pilot's after-provider hook. Rendering-semantic validation
and the official moving model gate remain open. A separate external operations
helper's first eight-process protocol stopped as **failed/partial** at entry 5,
`both_unsorted` repeat 1, status 2 before capture: the reused feedback native
trial rejects `probe=True`/repeat 1. Four valid native depth-read captures are
retained, not a complete eight-process cohort or semantic-equivalence result.
The fifth raw ERROR has zero extractions; its log/ledger are retained at
`output/terminal-atlas-semantics/`. The old helper remains immutable at SHA
`131857958a2ab1a551dbec7da9481c9d274d1da822bfb7c416d9a2a38d805801`.
Do not restart it or hide the valid partial observations and failed entry.

V2 at `output/terminal-atlas-semantics-v2/` is complete and independently
revalidated: **8/8 valid native processes, all statuses zero, eight unique
PIDs/UUIDs/nonces**, exact raw comparison and final cache rehashes. Frozen
helper SHA is
`08f9a1da50b4dec790720bfcda0789dd074b2f09bed38f4dd58b845e304a7033`;
exact-helper review and nine CPU tests preceded native execution. The custom
public-raw-API protocol truthfully records one extraction per process, outside
the supported OFF schema. Terminal ON is after primary frames; saved GL state
is restored, recorded GL errors are zero and frame counts before/after read
and after provider return all remain 32.

All eight 2048×1024 float32 atlases are **8,388,608 bytes**, **2,097,152 finite
[0,1] texels**, **5,347 nonclear**, min **0.3487148582935333**, max **1.0**, with
common SHA
`e2fad785dc9037146323996699cb8c2a23e517bb99acce5557ee5957fe234881`.
Within-condition, guard and sorting comparisons all have zero changed depth
texels/max Delta 0, byte-exact. Primary within-condition I420 is linear sorted
8/10, linear unsorted 10/10, Both sorted 7/10, Both unsorted 10/10. Linear→Both
I420 is 7/10 and 8/10 for sorted repeats, 10/10 and 10/10 for unsorted; every
source/warp field also matches 10/10 in both unsorted guard comparisons.
Full five-field tables are in the ordering guide. This supports terminal depth
preservation and no observed guard byte change in the unsorted pairs in one
static 20261109 / left-right scene, not global shadow accuracy/photometric
or renderer equivalence. ON/readback/order/cache/process effects remain limits.
Direct glGetTexImage-only time is 0.920867–1.796358 ms, excluding other queries,
setup/IO/whole terminal cost. The local probe observes Mesa 25.0.7-2+deb13u1,
llvmpipe LLVM 19.1.7 / GL 4.5 compatibility, actual threading model `/` with empty
cull/draw names; those are not OFF CI matrix GPU observations.

## First official-model candidate source gate: 4/4 PASS

The [candidate plan](superpowers/plans/2026-11-11-mdv3-renderer-candidate.md)
is implemented and its first source cohort is complete. It uses the original
`NativeWorldCamera` and public `run_target_lane_episode`, preserving original
ego RGB visibility, original task/capture/kinematic behavior and official model
identity. It applies the opt-in Both-plus-unsorted treatment; the static trial
that hides visual ego is not used for the model episode. Runtime is actual
CPU ONNX Runtime 1.31.1 with CPUExecutionProvider/ORT_ENABLE_BASIC (level 1).
No extra inference, GPU query, texture extraction or RGB observer was added.

| Seed | Scene | Source Road/Wide /12 | Warped Road/Wide /12 | I420 /12 | Action/state/pose-time matches /12 | First difference | Candidate gate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 20261109 | left_right | 12/12 | 12/12 | 12 | 12 each | none | PASS |
| 20261109 | right_left | 12/12 | 12/12 | 12 | 12 each | none | PASS |
| 20261110 | left_right | 12/12 | 12/12 | 12 | 12 each | none | PASS |
| 20261110 | right_left | 12/12 | 12/12 | 12 | 12 each | none | PASS |

Across 48 paired steps, every source/warped RGB and actual I420 feed hash,
all four raw action values/bytes, parent action conversion, aggregate and all
three typed named-state receipts, capture-entry pose and post-action virtual
pose/time match exactly. No first mismatch or tolerance occurs. Every trial
has twelve distinct source/warp/I420, action and aggregate-state hashes;
named image/feature states have twelve, while desire remains the expected
constant zero state. Initial/reset/schema and two-tick clock controls validate.

Additional named-state audit wall time is **5.533088–13.862155 ms** per step,
total **0.662456844 s** across 96 model steps. This stored extra audit block
includes state/action receipt work after the parent step; it is not full
inference/instrumentation overhead. Whole delegated capture spans
**4.091141–9.297873 s**, not pure overhead. All four case summaries and final
aggregate exactly reproduce from the eight raw JSONs, ledgers and five verified
ZIPs. The [candidate guide](STAGE7_MDV3_RENDERER_CANDIDATE.md) records full
48/48 fields, state schema, archive SHA/byte ledger and limits. Evidence:
`output/stage7-remote-evidence/run-42979680883/` and
`output/stage7-remote-evidence/artifacts-42979680883.json`.

This official-model **candidate** 4/4 is separate from historical original
0/4 FAIL and does not adopt defaults, prove renderer/optical equivalence,
identify a unique microcause, rank driving or complete Stage 7. Earlier
unmodified, sampler/cache/feedback failures and partial protocols remain
preserved. Automatic main replication 42981493726 is now complete and also
passes candidate 4/4; its fresh independent evidence review is clear.

The main repetition executes another eight native processes / 96 actual model
steps, with all 48 required within-cohort paired comparisons and all three
named states exact. Every main source/warp/I420 sequence and named image/
feature state has twelve distinct hashes; desire remains the expected zero
state. ORT remains CPU 1.31.1/BASIC level 1 and no GPU query/extraction/observer is added.
Main extra named-state audit wall time is 6.495361–16.398507 ms, sum 0.733913688 s;
whole capture 5.182054–9.343551 s is not pure overhead. The guide records its
own five-archive SHA/byte ledger and raw evidence at
`output/stage7-remote-evidence/run-42981493726/`. Together the source and main
cohorts have 16 unique UUIDs/nonces, 192 model steps and no identity reuse;
these exact comparisons are within each cohort's repeat pairs.
Per-camera terrain view-data lifetime/LOD remains a separate unproven
source-review hypothesis. The [feedback guide](STAGE7_SHADOW_FEEDBACK.md)
records the worker pilot's full rates, evidence paths and causal limits.

## What remains unresolved

**Historical unmodified original MD-V3 remains 0/4 PASS (FAIL); the explicitly
labeled experimental candidate source cohort now passes 4/4.** These are
separate records. Candidate success does not prove full renderer equivalence,
photometric/sensor optics, a unique GPU microcause or driving performance,
and it does not promote a renderer default or complete Stage 7. The candidate
preserves original model-camera/public-loop behavior and audited recurrence;
its rendering interventions and CPU audits remain explicitly labeled.
The earlier raw-linear/cache/feedback failures remain part of the evidence.

First Wide source changes at step 2 in both left-right pixel cases are outside
all admitted model-warp support; actual warped RGB and I420 first differ at
step 6. Later edge pixels require more care: the conservative footprint is
not an exact sampling mask, and the measured historical lens matrix was not
retained. Do not overclaim that every earlier source difference is cropped.

## Resume without repeating completed experiments

```bash
cd /workspace/big-model-closed-loop-benchmark
source /workspace/.cloud-tools/onboarding/activate.sh
git status --short
git log -5 --oneline
gh pr list --state all --limit 8
gh run list --branch main --limit 12
```

Main cache run 42951160118 is already complete and independently revalidated
(24 native processes, exact summaries/snapshots). Shared/isolated/disabled
I420 matched 19/40, 34/40 and 29/40 respectively; no complete repair. Query
current branch HEAD/PR before starting work. Automatic feedback 42961355528
and sampler 42961355395 are already complete and independently revalidated;
feedback OFF I420 is 36/36/35/32 of 40, sampler original OFF 23/40 and other
arms 40/40. Unit run 42961355303 passed.
Do not manually repeat complete sampler/cache/feedback matrices merely to
rediscover recorded results. Preserve cancelled/failed evidence.

The feedback and ordering source cohorts, the bounded terminal-depth protocol
and the first official candidate source gate are complete. Do not replay them
merely to rediscover their recorded results. Automatic candidate replication
**42981493726** is complete and exactly revalidated, with clear fresh
independent review; unit main **42981493834** passed. The
[prospective expansion plan](superpowers/plans/2026-11-11-mdv3-candidate-expansion.md)
has clear independent review of its revised protocol. Results-documentation
PR #26 is merged. Legacy expansion run42987993022 is also complete and
independently revalidated (24 processes,1472 inferences,736 exact pairs; each
group4/4 legacy-action repeatability only). PR #27 has merged after its
result-documentation checks/current-HEAD review; do not launch that cohort
again. The corrected source gate is also independently accepted4/4 and PR #29
is merged. The separate main run43006858419 and cross-cohort raw comparison
are independently accepted. Results documentation PR #30 is also merged.
Corrected expansion PR #31/run43012480495 is independently accepted and merged;
its separate completed result is linked above. Preserve every
failure/partial result and exact legacy labels; no historical gate/default changes.

The trace/depth comparisons remain bounded input/one-scene evidence. Preserve
raw files and distinguish traced correlations or terminal depth preservation
from universal untraced causal/photometric behavior. Keep the original
NativeWorldCamera/public episode path for model diagnostics; do not substitute
the visual-ego-hiding static trial or relax state/action/image/pose/time gates.
Continue source review of per-camera terrain view-data lifetime/LOD while
preserving original PSSM/Chase and Road-first controls
and two independent OFF processes per condition. Terminal ON bindings do not
establish retroactive repairs or executed primitive fetches. Keep edited-shader
prototypes separate from original-control and supported feedback receipts.
Do not promote cache disabling, linear sampling, a shadow-input guard or a
terrain edit without causal and rendering-semantics validation. Record a
reproducible CI vs local/runtime explanation:
actual graphics-engine/output configuration, driver, package versions,
framebuffer properties and timing at noninterfering boundaries. Declared
multi_thread_render=true/Cull alone is insufficient: one local runtime probe
reported an engine threading model `/` with empty cull/draw names. Do not
adopt thread, clock, order, warmup or GPU barrier changes from declarations
or one matching sample. Any new readback/profiler/GPU probe needs an OFF
control, independent processes and explicit overhead/interference reporting.

Use SHA-pinned official assets and only ephemeral-CI official MD-V3 weights.
Keep raw data in CI artifacts/ignored `output/`, not Git. To revalidate a
cohort: list its artifact API metadata, download ZIPs, compare SHA256 and
sizes, inspect member paths, combine the four `seed-*/scene` subtrees, then
run the experiment's aggregate script and require exact equality with the
uploaded final summary. Current tools:

```bash
python -m scripts.compare_native_capture_schedule --mode aggregate \
  --root output/verified-capture-root --out output/capture-recomputed.json
python -m scripts.compare_native_pssm_cross_process --mode aggregate \
  --root output/verified-pssm-root --out output/pssm-recomputed.json
python -m scripts.compare_native_shadow_sampler --mode aggregate \
  --root output/verified-sampler-root --out output/sampler-recomputed.json
python -m scripts.native_shader_cache_matrix --mode aggregate \
  --root output/verified-cache-root --out output/cache-recomputed.json
python -m scripts.native_shadow_feedback_matrix --mode aggregate \
  --root output/verified-feedback-root --out output/feedback-recomputed.json
python -m scripts.aggregate_native_mdv3_rgb_pixel_matrix \
  --root output/verified-original-pixels --out output/pixels-recomputed.json
```

The source and main candidate strict gates each pass4/4 for their registered
twelve-step cases, and the completed legacy expansion passes4/4 per group.
These use the confirmed incorrect unconverted action-frame binding. PR #27
is merged. Historical integration PR #28 and corrected source PR #29 are also
merged. Source43005087003 and main43006858419 independently pass4/4 and
completed-results PR #30 has merged. Corrected expansion PR #31 is also merged
with accepted12/12 evidence. Inspect actual HEAD/PR/Actions and retained
execution ledgers before new work; no legacy or corrected cohort rerun is needed.
Keep all source/warp/I420, raw action, aggregate/named recurrence and virtual
pose/time comparisons exact. Historical original 0/4 remains unchanged;
default promotion, global geometry/optical fidelity, driving ranking and
Stage 7 completion require separate evidence.


## Integrated geometry audit checkpoint

`STAGE7_INTEGRATION_VERIFICATION.md` reconciles historical virtual intrinsics,
straight/curved paint alignment, native lane-truth arithmetic, the two legacy
short-model cohorts, completed legacy expansion and the confirmed action-basis
boundary defect. Seven historical ZIPs (22,532,317 bytes),52 paint PNGs plus8
optical PNGs and8 native truth summaries were independently revalidated against
frozen sources; the reviewed202-file manifest/findings remain unchanged.
Pixel diagnostics regenerate exact discrete counts/control verdicts. The maximum
difference when recomputing floating-point reprojection residuals is
1.7763568394002505e-15px; this is numerical recomputation roundoff, not the
actual world-to-paint residual, whole-JSON byte identity or a model-gate tolerance. The final curved focused gate was
changed after0/4 and3/4 failed trials, so it is a post hoc diagnostic, not an
unchanged preregistered holdout. Sparse lane-truth.15s is3×assigned.05s arithmetic,
not actual model time. Candidate-specific paint alignment, real optics, default
renderer equivalence, correct sustained tracking/full-S and Stage7 completion
remain open. This doc-only reconciliation introduces no native/model rerun.

Final same-pass I5 refinement: available host disk>=1073741824bytes is measured and recorded before component input transport, with failure facts retained. Qualified code `843fb749abe5c672d65d534fac150c90ec1ac3d3` follows initial fix `9aaca76095e611f6ec1bf73700bb1f6a2e33254c`;89focused/815full CPUtests PASS/7optional skips (full74.276s). Preliminary3ee2954 CI4jobs passed/814unit+1SMALL per event/artifacts0, but is historical; exact final source CI is recorded separately in Draft PR50. No target execution or second independent review occurred.
