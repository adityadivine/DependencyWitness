# Related work review

Reviewed 2026-12-28. Query: npm reverse dependency testing revdeps ecosystem ci historical breaking changes npm research tools deps.dev OSV GitHub. Public documentation and search excerpts reviewed; no competitor execution.

| Tool | Observed overlap | Decision |
| --- | --- | --- |
| [revdeps](https://github.com/hamarshehmhmd/revdeps) | Baseline/candidate downstream tests, failure classification, JSON reports | Do not claim novelty for experiments; AGPL-3.0-or-later reported by README; do not copy implementation |
| [git-pkgs](https://github.com/git-pkgs/git-pkgs) | Historical dependency changes, commit evidence, time travel | Historical tracking alone is not novel |
| [GitHub dependency review](https://docs.github.com/en/rest/dependency-graph/dependency-review) | Dependency differences between commits | Evaluate as optional source; not a required dependency |
| [deps.dev](https://github.com/google/deps.dev) | Package metadata and dependency relationships | Optional enrichment only; generated data CC BY 4.0, API terms apply |
| [Using Others' Tests to Identify Breaking Updates](https://rebels.cs.uwaterloo.ca/papers/msr2020_mujahid.pdf) | Empirical downstream testing | Cite methodology precedent |

## Data source change
The [deps.dev announcement](https://blog.deps.dev/) dated December 4, 2026 states new resolved graphs ceased December 14, 2026 and existing graphs remain in the API until May 20, 2027. Direct requirements remain available. Do not build core graph or discovery features on these retiring endpoints.

## Positioning
The proposed product combines selected downstream repository histories, release-aligned declared compatibility, separately verified local experiments and portable evidence artifacts in a browser investigation workflow. This is a product hypothesis, not a proven novelty claim.

## Remaining work
Inspect Crater, revdepcheck, ecosystem-ci and ecosyste.ms, and compare actual workflows. Correct any unverified bibliography entries in the preliminary research before review. Live API probes remain pending.

## Pinned upstream license verification

Verified license files at these exact revisions on 2026-12-28:

- [revdeps](https://github.com/hamarshehmhmd/revdeps/blob/d14465bcb7ea788b159db7f73f360ab1558ad0e9/LICENSE): GNU AGPL version 3; later-version option not independently verified.
- [git-pkgs](https://github.com/git-pkgs/git-pkgs/blob/631d45d31c879f90c1cf518375298abc9d365a87/LICENSE): MIT.
- [deps.dev](https://github.com/google/deps.dev/blob/d305aa4f6a175b8ff74afb63b2fe4c23b1ad8e96/LICENSE): Apache-2.0 for source code; separate data terms apply.

No upstream code copied.

## M03 primary-source comparison

| Project | Workflow overlap | DependencyWitness scope |
| --- | --- | --- |
| [Crater](https://github.com/rust-lang/crater#readme) | Builds and tests Rust crates under two toolchains, isolates runs in containers and reports regressions | The browser retrieves npm declarations at historical commits. Controlled experiments belong to the local engine. |
| [revdepcheck](https://github.com/r-lib/revdepcheck#readme) | Checks each R reverse dependency against both the CRAN release and a development version, then reports differences | Treat baseline comparison as established practice when implementing local experiments. |
| [Vite ecosystem CI](https://github.com/vitejs/vite-ecosystem-ci) | Maintains a curated ecosystem test suite for assessing changes in Vite | Repository history is selected by the investigator and derived from manifest changes. |
| [ecosyste.ms](https://ecosyste.ms/) | Indexes repositories, packages and commit activity, and offers archive, dependency and diff tooling | Retrieve evidence directly from GitHub and npm for the selected investigation. |

The historical tracking overlap with git-pkgs and the experiment overlap with revdeps, Crater, revdepcheck and Vite ecosystem CI preclude novelty claims for those individual capabilities. The comparisons describe documented workflows. No upstream implementation was incorporated.
