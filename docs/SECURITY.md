# Threat model

M00 design; controls require implementation and tests before release.

| Threat | Required control |
| --- | --- |
| Malicious manifests and logs | Treat as data; schema validation, bounded parsing, escaped rendering |
| Credential exposure | Memory-only optional browser token, redact logs and exports |
| Arbitrary network destinations | Fixed API hosts, validated repository identifiers, bounded redirects |
| Resource exhaustion | Request, byte, time, storage and concurrency limits; cancellation |
| Unsafe imports | Reject unsupported schema versions, oversized files and invalid references |
| Untrusted repository execution | Never execute in hosted frontend or CI; local opt-in isolation only |
| Container escape and credential theft | Nonroot, no privileged mode, no host socket or credentials, restricted mounts and network |
| Misleading compatibility claims | Preserve baseline and candidate evidence; distinguish declared and verified findings |

Local experiments default to one concurrent run, two CPUs, 2 GB RAM and five minutes per command. Disable lifecycle scripts initially; require explicit approval to enable. If isolation cannot be established, refuse execution. Clean up workspaces and containers on completion or cancellation.

## Required verification
Test malformed and oversized imports, path traversal, HTML injection, token redaction, timeout/cancellation, network restrictions, baseline failure and cleanup. Do not run arbitrary external repository code in CI.

## Residual risks
Containers are not a perfect security boundary. Historical environments may be unavailable. Public data can contain sensitive material; avoid unnecessary collection. Report limitations explicitly.
