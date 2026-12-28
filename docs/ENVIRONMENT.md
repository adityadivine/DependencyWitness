# Environment verification

Date: 2026-12-28

Executed in the available development container, not the maintainer's machine.

| Check | Observed result |
| --- | --- |
| git --version | 2.47.3 |
| node --version | v22.16.0 |
| npm --version | 10.9.2 |
| python --version | 3.13.5 |
| command -v uv | Available |
| command -v pnpm | Not found |
| command -v docker | Not found |
| command -v podman | Not found |
| curl -IL --max-time 8 https://registry.npmjs.org/express | Exit error 6: could not resolve host |

## Consequences
M00 environment inventory is recorded. Live npm HTTP and browser CORS validation remain blocked in this environment; DNS failure is not evidence that the registry itself is unavailable. No dependency installation or build was attempted. Container execution must remain disabled until a supported isolation runtime passes preflight.

## Next verification
Run registry and GitHub historical manifest probes in a network-enabled environment. Verify pnpm installation, uv version, supported runtime versions and clean dependency installation during M01. Final licensing review remains outstanding. M00 is not complete.
