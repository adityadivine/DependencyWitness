# Release readiness checklist (M09)

Date: 2026-12-28
Scope: DependencyWitness static web app (`apps/web`), canonical contracts (`packages/contracts`), and independent Python CLI engine (`engine`).

## Reproducible build and verification

1. **Web workspace (locked)**
   ```sh
   pnpm install --frozen-lockfile
   pnpm check
   ```
   Verifies ESLint, TypeScript (`tsc --noEmit`), Vitest unit/contract/security/accessibility suites, and Vite production build (`apps/web/dist`).

2. **Python engine (locked)**
   ```sh
   cd engine
   uv sync --locked
   uv run ruff check src tests
   uv run pytest
   ```
   Verifies Ruff lint, Draft 2020-12 schema/reference contracts, bounded Git history reading, SQLite persistence, and M07 isolation/experiment unit tests.

3. **CI workflows**
   - `engine`, `web`, and `browser` checks must all pass on the release commit.
   - Static preview must load cleanly under the repository subpath (`/DependencyWitness/`) with hash routing (`#/` and `#/investigations`).
   - Hosted CI must never execute arbitrary third-party repository code.

## Security checklist

- [x] Investigation imports validated against `packages/contracts/schemas/investigation-v1.json` (version `1.0.0`, AJV strict mode + Draft 2020-12 Python validator).
- [x] Import/export size bounded to 2 MiB; oversized and malformed JSON rejected explicitly.
- [x] Credential-bearing, `javascript:`, `data:`, and untrusted query-string source URLs rejected.
- [x] CSV exports escape spreadsheet formula prefixes (`=`, `+`, `-`, `@`).
- [x] Web source files contain no `dangerouslySetInnerHTML`, `eval(`, or `new Function`.
- [x] Local runtime experiments require explicit `planDigest` approval and fail-closed `strict-v1` container isolation preflight (verified live on Docker Desktop 29.10.2 with `node:22-alpine`).
- [x] No host execution fallback; no paid APIs, mandatory servers, or persisted browser tokens.

## Accessibility checklist

- [x] Main landmark, header, labeled inputs, and `role="status"` live regions present.
- [x] Keyboard-focusable controls with visible `:focus-visible` outlines.
- [x] Relationship graph provides `role="img"`, `<title>`, `<desc>`, keyboard-selectable nodes (`tabIndex={0}`), and an equivalent accessible HTML table.
- [x] Mobile layout wraps long identifiers and evidence hashes without horizontal clipping.
- [ ] Manual screen-reader walkthrough (NVDA / VoiceOver) prior to v1.0 announcement.

## Licensing and third-party obligations (`D00-01`)

- Project license: **MIT** (`LICENSE`).
- Before publishing bundled binaries, wheels, or container images, complete legal notice review in [LICENSE_AUDIT.md](LICENSE_AUDIT.md), specifically:
  - Python optional format-validation transitive dependencies: `rfc3987` (GPLv3+), `fqdn` (MPL-2.0), `isoduration` (ISC classifier / UNKNOWN field).
  - npm transitive metadata licenses including `CC-BY-4.0` attribution notices.
- Inventory metadata is **not** legal clearance; no third-party competitor code is imported.

## Known limitations and residual risks

- Browser GitHub history retrieval uses anonymous sequential requests and is subject to shared IP rate limits.
- Declared compatibility reflects npm semver range satisfaction only, not runtime compatibility.
- Local runtime experiments require a user-installed `docker` or `podman` runtime passing `strict-v1` preflight; container isolation reduces risk but is not a perfect security boundary.
- Relationship graph is capped at `80` nodes / `160` edges with explicit truncation notices.
- Public GitHub Pages deployment has not yet been enabled; enable only after maintainer approval.
