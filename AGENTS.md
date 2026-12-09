# Repository instructions

## Publish work on GitHub

- Publish completed project changes and new benchmark, investigation, or validation findings to this repository. Commit the changes and publish a GitHub pull request. Report the PR and commit-pinned evidence links in the handoff so a reviewer in another session can open them without access to a Codex workspace.
- Put substantial findings under a new `docs/evidence/<topic>-<date>/` directory. Include a short report, structured results (CSV or JSON), the tested revision and inputs, commands for reproducibility, and SHA-256 for new evidence files. Record failed or incomplete runs when they affect the conclusion and identify which checks ran. Where a missing input prevents independent reproduction, record its identity, reason, and scope. Index significant additions in the root README.
- Keep published evidence and official scores intact. Publish corrections as new evidence linked to the prior result. Record experiment scope, condition and model IDs, confirmed process and inference counts, and whether the work is an official run, an exploratory run, an offline calculation, a camera-only check, or a test plan.
- This repository is public. Include public-safe evidence and remove credentials, signed URLs, personal information, and private machine details. Exclude private assets and unapproved model weights. Use safe summaries and hashes for withheld inputs.
- Read the active task's run and publication constraints before acting. This publication policy grants no authority to run, retry, deploy, or merge experimental changes. Reuse an existing relevant PR when appropriate and avoid duplicate publication for the same evidence.
