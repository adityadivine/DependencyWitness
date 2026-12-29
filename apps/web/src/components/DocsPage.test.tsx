import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, test } from 'vitest';
import { DocsPage } from './DocsPage';

test('DocsPage renders guides for every major DependencyWitness feature', () => {
  const html = renderToStaticMarkup(createElement(DocsPage));
  expect(html).toContain('Documentation');
  expect(html).toContain('Package explorer');
  expect(html).toContain('Historical repository analysis');
  expect(html).toContain('Declared compatibility matrix');
  expect(html).toContain('Saved investigations');
  expect(html).toContain('Migration analysis');
  expect(html).toContain('Local Python engine');
  expect(html).toContain('AI investigation assistant');
  expect(html).toContain('Privacy, theme');
  expect(html).toContain('aria-current="page"');
  expect(html).toContain('uv sync --extra ai');
});
