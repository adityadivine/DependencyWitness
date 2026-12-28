# Research and feasibility

Date: 2026-12-28
Status: Preliminary; originality review incomplete.

## Search methodology
Initial public literature search: npm reverse dependency compatibility testing, historical breaking changes, ecosystem CI, semantic versioning and dependency tooling. Search results and abstracts were reviewed; implementations were not executed.

## Related work
| Source | Overlap | Proposed distinction |
| --- | --- | --- |
| [Using Others' Tests to Identify Breaking Updates (2020)](https://rebels.cs.uwaterloo.ca/confpaper/2020/10/04/using-others-tests-to-identify-breaking-updates.html) | Downstream test execution and historical breakage | Interactive evidence-led investigations |
| [I Depended on You and You Broke Me (2023)](https://doi.org/10.1145/3576037) | Historical npm breakage and recovery | User-selected repositories and reusable investigation artifacts |
| [A Large Scale Analysis of Semantic Versioning in NPM](https://arxiv.org/abs/2304.00394) | Historical dependency resolution | Explicit separation of declared and experimentally verified findings |
| [Towards Better Comprehension of Breaking Changes](https://arxiv.org/abs/2408.14431) | Breaking change taxonomy and documentation | Commit-level evidence and investigation workflow |
| [Dependabot](https://docs.github.com/en/code-security/reference/supply-chain-security/supported-ecosystems-and-repositories) | Dependency maintenance | Historical investigation rather than automated update PRs |

These overlaps are substantial. No claim of first-of-its-kind functionality is justified.

## Feasibility hypotheses
Public npm metadata and GitHub commit history may support bounded browser investigations. Verify CORS, pagination, quotas, metadata completeness, licensing and retention before implementation. Local execution is optional and requires isolation. No paid service is required by design, but free quotas and deployment eligibility need verification.

## Outstanding research
Inspect revdeps, Vite ecosystem-ci, Crater, revdepcheck, deps.dev, Libraries.io, OSV, npm registry documentation, GitHub API limits and Pages terms. Verify primary repositories and licenses; test browser access and representative historical manifests. Record reproducible queries, source URLs and observations. Do not claim novelty until this review is complete.
