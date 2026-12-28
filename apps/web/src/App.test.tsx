import { expect, test } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { App } from './App';

test('identifies the foundation preview honestly', () => {
  const html = renderToStaticMarkup(<App />);
  expect(html).toContain('DependencyWitness');
  expect(html).toContain('not implemented yet');
});
