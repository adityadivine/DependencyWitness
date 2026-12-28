# Delivery plan

Status: Initial planning draft. M00 must pass before implementation.

## Architecture
Independent static React/TypeScript/Vite web application and Python CLI engine. Exchange versioned JSON Schema investigation artifacts; no required server. Use pnpm and uv. IndexedDB for browser persistence, SQLite for local engine. Use npm-compatible semver semantics.

## Milestones
| ID | Scope | Acceptance gate |
| --- | --- | --- |
| M00 | Research and planning | Verified comparison, source feasibility, security boundaries, approved plan |
| M01 | Monorepo foundation | Reproducible installs, lint, typecheck, tests, contract validation and CI |
| M02 | Package explorer | Real npm metadata, sorted releases, cache and error states |
| M03 | Repository history | Bounded commit snapshots and manifest change evidence |
| M04 | Compatibility matrix | Declared findings, evidence panel, filtering and CSV |
| M05 | Browser MVP | Investigation persistence, import/export, timeline, reports and static build |
| M06 | Local engine | Independent CLI, deterministic Git fixtures and contract-compatible output |
| M07 | Experiments | Explicit approval, isolated baseline and candidate, resource limits and provenance |
| M08 | Advanced analysis | Evidence-backed migration metrics and impact graph |
| M09 | Production readiness | Accessibility, security, performance and release checks |
| M10 | Optional local AI | Evidence-grounded retrieval without required paid inference |

## Initial tasks
M00-T01: inspect repository and environment.
M00-T02: complete related work and licensing review.
M00-T03: validate API access, quotas and representative history.
M00-T04: finalize architecture, task-level acceptance criteria and threat model.
M00-T05: review documentation and approve M01.

## Constraints
No hosted execution of third-party code. No required paid API, database, hosting or inference. No fabricated data. Preserve source timestamps, exact commit identifiers, evidence hashes and limitations. A semver match does not prove runtime compatibility. Failed baselines are inconclusive.

Default investigation bounds: five repositories, twenty releases and thirty snapshots per repository. Local experiments default to one concurrent run, two CPUs, 2 GB memory and five minutes per command. Validate these defaults during implementation.

## Risks
API limits, incomplete historical data, non-semver declarations, unavailable historical environments, malicious repositories and incomplete test coverage. Surface uncertainty rather than inventing results.

## Conditional M00 acceptance
Maintainer accepted M00 conditionally on 2026-12-28. The mandatory deferred gates in docs/M00_ACCEPTANCE.md supersede the original M00 gate for this decision only. M01 remains NOT_STARTED.
