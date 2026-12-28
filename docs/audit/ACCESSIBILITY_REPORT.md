# Accessibility Report

Date: 2026-12-28

## Completed & Verified
- Subagent audit across `App.tsx`, `RepositoryHistory.tsx`, `CompatibilityMatrix.tsx`, `InvestigationLibrary.tsx`, `AnalysisPanel.tsx`, `RelationshipGraph.tsx`, and `app.css` (merged in PR #21).
- Heading hierarchy: no skipped levels (`h1 → h2 → h3 → h4`).
- Color contrast: all audited text-vs-background pairs passed WCAG AA (5.1:1–14.3:1 in light mode).
- Fixed interactive SVG container role (`role="img"` → `role="group"`).
- Added `role="region"`, `tabIndex={0}`, and `scope="col"` on scrollable tables.
- Added `:focus-visible` outlines for `select`, `summary`, `textarea`, and `.table`.
- Fixed button hover-contrast specificity bug via `:where(button:hover:not(:disabled))`.
- Replaced prohibited `aria-label` on bare `<span>` with `.sr-only` text.
- Kept `role="status"` live regions mounted when idle.
- Added `prefers-reduced-motion` global rule and instantaneous `.theme-switching` class to avoid rapid-toggle flicker.
- Automated tests: `apps/web/src/accessibility.test.ts` (3 tests passing).

## Remaining
- Manual audio walkthrough using NVDA / Windows Narrator / VoiceOver has not yet been performed.
- Formal automated contrast audit of dark-mode computed styles inside a real browser (axe/Lighthouse) is recommended before a public v1.0 announcement.
