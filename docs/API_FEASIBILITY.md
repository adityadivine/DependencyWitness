# API feasibility and retrieval strategy

Reviewed 2026-12-28. Documentation review only; live browser probes remain pending.

## Verified constraints
GitHub REST documentation specifies 60 unauthenticated requests per hour per originating IP and normally 5,000 authenticated requests per hour. Secondary limits also apply. Sources:
- https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
- https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api

## Request budget
For five repositories and 30 snapshots each, a naive one-request-per-manifest strategy requires 150 manifest requests, excluding discovery and history pagination. Therefore the configured investigation limits are ceilings, not a promise of completion in one session.

## Proposed implementation
1. Retrieve repository metadata and bounded path-specific commit history on demand.
2. Deduplicate by repository, exact commit SHA and manifest path. Cache immutable snapshots in IndexedDB; mutable metadata has explicit freshness timestamps.
3. Estimate requests before starting. Use sequential retrieval by default, cancellation, resumable checkpoints and bounded retries.
4. Respect Retry-After and rate-limit reset headers; distinguish authorization errors from throttling. Never retry indefinitely.
5. Optional user-supplied credentials remain in memory only; never include credentials in exports, logs or URLs.
6. Preserve partial results with explicit missing-evidence states. Local CLI may retrieve history via Git instead of issuing one API request per snapshot.

## Acceptance probes (not yet executed)
- Browser CORS and exposed headers for npm registry and GitHub endpoints.
- Scoped npm package metadata, publication dates and prereleases.
- Public repository commit history filtered by manifest path; retrieve manifest at exact SHA.
- Missing, renamed, oversized and malformed manifests.
- Rate-limit response handling and offline cache replay.

## Related work update
Vite's contributor documentation describes external-package integration testing with its ecosystem tooling: https://github.com/vitejs/vite/blob/main/CONTRIBUTING.md . This confirms overlap with downstream compatibility testing. DependencyWitness must not claim novelty in that technique. Historical evidence workflow remains a proposed differentiation, not verified originality.

## Status
M00 remains IN_PROGRESS. No live API probes, licensing audit or runtime tests have been completed in this research increment.

## M02 live probe, 2026-12-28

GitHub Actions run 52300288545 passed: express HTTP 200, 290 releases, 43 prereleases; @types/node HTTP 200, 2398 releases, 10 prereleases; both Access-Control-Allow-Origin: *. Missing package HTTP 404. Node fetch with explicit Origin verifies headers, not browser enforcement. Rate limiting is tested with mocks, not induced against the live service.

## M03 live GitHub probe

The Playwright browser probe on implementation commit 0863fe4 passed in GitHub Actions run [52305168981](https://github.com/adityadivine/DependencyWitness/actions/runs/52305168981). Chromium accessed the REST API from the preview origin, read Link and rate-limit headers, and retrieved exact-SHA manifest evidence from Express and PillarJS Router. The probe continued to an older page at mobile width and preserved earlier evidence. Deterministic fetch fixtures verified rate-limit cooldown, recovery, request caps, malformed declarations, missing manifests and oversized response handling. The live probe did not induce throttling.
