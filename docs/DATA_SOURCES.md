# Data source and licensing policy

M00 preliminary review. Exact license verification remains pending.

| Source | Intended use | Policy |
| --- | --- | --- |
| npm registry | Package release metadata | Retrieve only needed fields; verify registry terms and package-specific licenses |
| GitHub REST | Public repository metadata and historical manifests | Respect API terms and quotas; public visibility does not grant redistribution rights |
| Local Git | Historical evidence | Preserve source identity; avoid redistributing entire repositories |
| OSV | Optional vulnerability enrichment | Verify dataset terms and attribution before enabling |
| deps.dev | Optional metadata | Verify current API terms and attribution; avoid retiring graph endpoints |

Store factual metadata, hashes and minimal necessary excerpts; retain source links and attribution. Do not copy competitor implementations. Apache 2.0 is the intended project license, not a blanket license for third-party data.

## Acceptance checklist
Verify terms at primary URLs and record date, pinned revision where applicable, license identifier and redistribution constraints. Verify GitHub Pages eligibility and quotas. No external dataset is required for core functionality beyond public npm and GitHub metadata. No paid service is authorized.

References for verification: https://docs.github.com/en/site-policy/github-terms/github-terms-of-service ; https://docs.npmjs.com/policies/terms ; https://github.com/google/osv.dev ; https://deps.dev/ .
