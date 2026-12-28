# Dependency license audit

Project license: MIT. The project is not yet approved for redistribution of all bundled dependencies. CI generates npm and installed Python license inventories from locked installations. Review each license, unknown metadata, notices and redistribution obligations before acceptance. Inventory metadata is not itself legal clearance. Python inventory covers the CI environment, not all platform-specific resolutions. Competitor licenses must be verified against pinned upstream revisions; no competitor code is imported.

## Review of run 52298798465

Both jobs passed. Python inventory includes rfc3987 (GPLv3+), fqdn (MPL-2.0), isoduration (UNKNOWN field, ISC classifier), and several classifier-only entries. These originate in optional format validation dependencies; evaluate narrower explicit format dependencies without weakening schema validation. npm groups include MIT, Apache-2.0, BlueOak-1.0.0, Python-2.0, CC-BY-4.0, ISC and BSD variants. Review attribution and notices, including CC-BY data, before redistribution. No legal incompatibility determination is asserted. Audit remains open.

Maintainer selected MIT on 2026-12-28. Third-party obligations remain unchanged.

Maintainer explicitly approved deferral on 2026-12-28. Complete outstanding review in M09 before public distribution/release. Do not treat this as clearance.

## Resolution update (2026-12-28)

- **Removed `jsonschema[format]` from `engine/pyproject.toml`**: `investigation-v1.json` uses only `date-time` and `uri` format keywords. Replaced with stdlib `_FORMAT_CHECKER` checks in `engine/src/dependencywitness/contracts.py` (with regression tests), eliminating GPLv3+ `rfc3987`, MPL-2.0 `fqdn`, and `isoduration` from the core Python engine dependency graph.
- **Added `THIRD_PARTY_NOTICES.md`** summarizing core JS/TS, Python, and optional AI dependency license notices.
- Remaining: if redistributing bundled artifacts containing `CC-BY-4.0` npm metadata or optional `--extra ai` / local model weights, review upstream attribution notices before release. This note is engineering documentation, not formal legal counsel.
