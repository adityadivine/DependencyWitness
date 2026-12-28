import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, test } from 'vitest';
import { AnalysisPanel } from './AnalysisPanel';
import { App } from './App';
import { RelationshipGraph } from './RelationshipGraph';
import type { Investigation } from './investigations';

const sample: Investigation = {
  schemaVersion: '1.0.0',
  id: 'a11y-sample',
  createdAt: '2026-01-01T00:00:00Z',
  package: { ecosystem: 'npm', name: 'example-pkg' },
  evidence: [
    {
      id: 'ev-reg',
      sourceUrl: 'https://example.invalid/reg',
      retrievedAt: '2026-01-01T00:00:00Z',
    },
    {
      id: 'ev-snap',
      sourceUrl: 'https://example.invalid/snap',
      retrievedAt: '2026-01-01T00:00:00Z',
      commitSha: 'a'.repeat(40),
      path: 'package.json',
    },
  ],
  repositories: [
    {
      id: 'org/app',
      owner: 'org',
      name: 'app',
      url: 'https://example.invalid/org/app',
    },
  ],
  releases: [
    {
      version: '1.0.0',
      publishedAt: '2025-12-01T00:00:00Z',
      evidenceId: 'ev-reg',
    },
  ],
  snapshots: [
    {
      id: 'snap-1',
      repositoryId: 'org/app',
      commitSha: 'a'.repeat(40),
      committedAt: '2025-12-10T00:00:00Z',
      manifestPath: 'package.json',
      evidenceId: 'ev-snap',
      declarations: [
        { name: 'example-pkg', range: '^1.0.0', category: 'dependencies' },
      ],
    },
  ],
  findings: [
    {
      id: 'finding-1',
      repository: 'org/app',
      release: '1.0.0',
      status: 'declared_compatible',
      method: 'manifest_range',
      snapshotId: 'snap-1',
      evidenceIds: ['ev-reg', 'ev-snap'],
      limitations: ['Declared range only.'],
    },
  ],
};

test('App provides landmark, labeled search input and status live region', () => {
  const html = renderToStaticMarkup(createElement(App));
  expect(html).toContain('<main');
  expect(html).toContain('<header');
  expect(html).toContain('for="package"');
  expect(html).toContain('id="package"');
  expect(html).toContain('role="status"');
});

test('RelationshipGraph exposes SVG semantics, keyboard focus and table alternative', () => {
  const html = renderToStaticMarkup(
    createElement(RelationshipGraph, { data: sample }),
  );
  expect(html).toContain('role="group"');
  expect(html).toContain('<title>');
  expect(html).toContain('<desc>');
  expect(html).toContain('tabindex="0"');
  expect(html).toContain('role="button"');
  expect(html).toContain('role="region"');
  expect(html).toContain('scope="col"');
  expect(html).toContain('Accessible graph table');
  expect(html).toContain('<table');
});

test('AnalysisPanel renders labeled region and explicit limitation text', () => {
  const html = renderToStaticMarkup(
    createElement(AnalysisPanel, { data: sample }),
  );
  expect(html).toContain('aria-label="Migration and impact analysis"');
  expect(html).toContain('Uncertainty and limitations');
  expect(html).toContain('Declared compatibility reflects semver range satisfaction only');
  expect(html).toContain('No verified isolated runtime experiment findings');
});

function parseVars(block: string): Record<string, string> {
  const vars: Record<string, string> = {};
  for (const match of block.matchAll(/(--[a-z0-9-]+)\s*:\s*([^;]+);/gi)) {
    const key = match[1];
    const val = match[2];
    if (key && val) vars[key] = val.trim();
  }
  return vars;
}

function relativeLuminance(hex: string): number {
  const clean = hex.replace('#', '');
  const full =
    clean.length === 3
      ? clean
          .split('')
          .map((c) => c + c)
          .join('')
      : clean;
  const r = parseInt(full.slice(0, 2), 16) / 255;
  const g = parseInt(full.slice(2, 4), 16) / 255;
  const b = parseInt(full.slice(4, 6), 16) / 255;
  const lin = (c: number) =>
    c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}

function contrastRatio(fg: string, bg: string): number {
  const l1 = relativeLuminance(fg);
  const l2 = relativeLuminance(bg);
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}

test('Light and dark theme tokens satisfy WCAG AA 4.5:1 text contrast', async () => {
  const fsModule = 'node:fs';
  const { readFileSync } = (await import(/* @vite-ignore */ fsModule)) as {
    readFileSync: (path: URL, encoding: string) => string;
  };
  const appCss = readFileSync(new URL('./app.css', import.meta.url), 'utf8');
  const rootMatch = appCss.match(/:root\s*\{([\s\S]*?)\}/);
  const darkMatch = appCss.match(/\[data-theme='dark'\]\s*\{([\s\S]*?)\}/);
  expect(rootMatch).not.toBeNull();
  expect(darkMatch).not.toBeNull();

  const light = parseVars(rootMatch?.[1] ?? '');
  const dark = { ...light, ...parseVars(darkMatch?.[1] ?? '') };

  const pairs: Array<[string, string]> = [
    ['--ink-primary', '--bg-canvas'],
    ['--ink-primary', '--bg-surface'],
    ['--ink-secondary', '--bg-canvas'],
    ['--ink-secondary', '--bg-surface'],
    ['--ink-muted', '--bg-surface'],
    ['--btn-primary-ink', '--btn-primary-bg'],
    ['--btn-primary-ink', '--btn-primary-bg-hover'],
    ['--btn-secondary-ink', '--btn-secondary-bg'],
    ['--btn-secondary-ink', '--btn-secondary-bg-hover'],
    ['--link', '--bg-surface'],
    ['--ok-ink', '--ok-bg'],
    ['--err-ink', '--err-bg'],
    ['--warn-ink', '--warn-bg'],
    ['--info-ink', '--info-bg'],
  ];

  for (const [themeName, vars] of [
    ['light', light],
    ['dark', dark],
  ] as const) {
    for (const [fgVar, bgVar] of pairs) {
      const fg = vars[fgVar] ?? '';
      const bg = vars[bgVar] ?? '';
      expect(fg, `${themeName} missing ${fgVar}`).toMatch(/^#[0-9a-f]{3,6}$/i);
      expect(bg, `${themeName} missing ${bgVar}`).toMatch(/^#[0-9a-f]{3,6}$/i);
      const ratio = contrastRatio(fg, bg);
      expect(
        ratio,
        `${themeName} ${fgVar} (${fg}) on ${bgVar} (${bg}) contrast ${ratio.toFixed(2)} < 4.5`,
      ).toBeGreaterThanOrEqual(4.5);
    }
  }
});
