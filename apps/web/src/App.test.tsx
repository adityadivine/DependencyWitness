import { expect, test } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { App } from './App';

test('renders the explorer and identifies unsupported analysis', () => {
  const html = renderToStaticMarkup(<App />);
  expect(html).toContain('DependencyWitness');
  expect(html).toContain('Explore package history');
  expect(html).toContain('not implemented yet');
});
