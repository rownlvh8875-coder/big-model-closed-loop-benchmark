# 브랜치 이력 보관 · 2026-12-09

공통 관리 브랜치는 `main`입니다. `branches.tsv`에 정리 대상 브랜치의 원래 이름, 전체 커밋 SHA, 보관 사유를 기록했습니다. `pull-requests.tsv`는 정리 직전 확인한 PR의 기록입니다.

- `integrated`는 원래 커밋이 v1.0.0의 `main` 이력에 들어간 브랜치입니다.
- `historical-request-or-approval`은 이미 종료한 과거 실험을 위해 생성한 일회성 실행 요청·승인 브랜치입니다.
- `published-evidence`는 결과 문서와 JSON이 통합본에 동일한 바이트로 들어간 브랜치입니다. 원래 기록과 당시 실행 요청은 이 태그에서 찾을 수 있습니다.

이 보관 태그에서 모든 원본 커밋에 도달할 수 있습니다. 내용을 조회하려면 `git fetch origin tag archive/merged-branches-20261209`를 실행하고 `git show archive/merged-branches-20261209:branches.tsv`에서 커밋 SHA를 찾으세요. `git switch --detach <SHA>`로 해당 상태를 로컬에서 확인할 수 있습니다.

기존 실행 기록을 재현할 때는 각 증거에 적힌 커밋과 실행 ID를 사용합니다. 과거 일회성 요청을 원격 브랜치에 다시 올리면 실행 트리거에 영향을 줄 수 있습니다.
