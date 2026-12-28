# Implementation tasks

Status: proposed. Each task requires recorded verification before completion.

| ID | Deliverable | Acceptance |
| --- | --- | --- |
| M01-T01 | pnpm workspace and Vite React TypeScript app | Clean install and production build |
| M01-T02 | uv Python project and Typer CLI | CLI help and pytest pass |
| M01-T03 | Versioned JSON Schema contracts and fixtures | Both runtimes accept valid fixtures and reject invalid ones |
| M01-T04 | Formatting, lint, type checks and CI | All checks pass on PR |
| M01-T05 | Apache 2.0 license, contribution and architecture docs | License text and commands reviewed |
| M02-T01 | npm registry adapter | Scoped names, malformed responses, cancellation and errors tested |
| M02-T02 | Release explorer | Real release dates, semver sorting and prerelease filtering |
| M02-T03 | Cache and freshness | Offline replay and explicit stale indicators |
| M03-T01 | GitHub adapter | Validated repository IDs, pagination and request budgets |
| M03-T02 | Historical manifests | Exact SHA, path, hash and timestamp preserved |
| M03-T03 | Declaration events | Add/remove/range/category changes tested with fixtures |
| M04-T01 | npm range evaluation | npm semver fixtures including unsupported ranges |
| M04-T02 | Matrix UI | Keyboard access, filtering, sticky headers and evidence panel |
| M04-T03 | CSV export | Escaped cells and provenance retained |
| M05-T01 | Investigation persistence | IndexedDB CRUD and migration tests |
| M05-T02 | Import/export | Version validation, size limits and round-trip tests |
| M05-T03 | Timeline, reports and examples | Clearly labeled examples, no fabricated live data |
| M05-T04 | Static deployment | Hash routes and repository base path work |
| M06-T01 | Local Git analysis | Bounded history and deterministic fixture repositories |
| M06-T02 | CLI artifacts | Schema-valid output imports into browser |
| M07-T01 | Isolation preflight | Unsafe environment refuses execution |
| M07-T02 | Baseline and candidate | Separate workspaces, explicit approval, recorded commands and limits |
| M07-T03 | Classification and cleanup | Failed baseline inconclusive; cancellation removes resources |
| M08-T01 | Migration and impact metrics | Every finding links to evidence; uncertainty explicit |
| M08-T02 | Relationship graph | Bounded graph and accessible alternative |
| M09-T01 | Security and accessibility audit | Threat-model tests and keyboard workflows pass |
| M09-T02 | Release readiness | Reproducible builds, documented limits and release checklist |
| M10-T01 | Optional local retrieval | Core works without model; citations and untrusted text boundaries |
| M10-T02 | Optional local inference | No mandatory paid API; unsupported claims rejected |

## Cross-cutting gates
No third-party execution in hosted CI. No credentials in exports. No unsupported compatibility claims. Every PR records commands actually executed, outcomes and unresolved risks. No direct pushes to main.

## M00 remaining
Live API and CORS probes, local toolchain inventory, pinned license review and source verification. Do not mark M00 complete until these are resolved or explicitly accepted as deferred by the maintainer.
