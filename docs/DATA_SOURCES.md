# Data source and licensing policy

Source policy for the browser investigation. Individual repository and package licenses govern third-party content.

| Source | Intended use | Policy |
| --- | --- | --- |
| npm registry | Package release metadata | Retrieve only needed fields; verify registry terms and package-specific licenses |
| GitHub REST | Public repository metadata and historical manifests | Respect API terms and quotas; public visibility does not grant redistribution rights |
| Local Git | Historical evidence | Preserve source identity; avoid redistributing entire repositories |
| OSV | Optional vulnerability enrichment | Verify dataset terms and attribution before enabling |
| deps.dev | Optional metadata | Verify current API terms and attribution; avoid retiring graph endpoints |

Store factual metadata, hashes and minimal necessary excerpts; retain source links and attribution. Do not copy competitor implementations. DependencyWitness uses MIT for its own code. Third-party data retains its applicable terms.

## Acceptance checklist
Verify terms at primary URLs and record date, pinned revision where applicable, license identifier and redistribution constraints. Verify GitHub Pages eligibility and quotas. No external dataset is required for core functionality beyond public npm and GitHub metadata. No paid service is authorized.

References for verification: https://docs.github.com/en/site-policy/github-terms/github-terms-of-service ; https://docs.npmjs.com/policies/terms ; https://github.com/google/osv.dev ; https://deps.dev/ .


## M03 source terms review

GitHub's terms distinguish public viewing and in-service forking from rights granted by an individual repository license. Its API terms also govern integrations and prohibit excessively frequent use. The browser retrieves public manifests directly for the investigation, displays selected declarations with source attribution, and keeps the investigation in memory. The application bundles no third-party manifests or datasets. [GitHub content terms](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service#d-user-generated-content) · [GitHub API terms](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service#h-api-terms)

npm publishes platform terms and points to applicable licenses for content. Release dates and version metadata are retrieved on demand with source links. Review the applicable source terms and repository or package license before distributing copied content in future example or export features. [npm terms and licenses](https://docs.npmjs.com/policies/terms/)
