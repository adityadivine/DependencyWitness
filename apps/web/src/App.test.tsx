import { expect, test } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { App } from './App';

test('renders the explorer landing state cleanly', () => {
  const html = renderToStaticMarkup(<App />);
  expect(html).toContain('DependencyWitness');
  expect(html).toContain('Explore package history');
  expect(html).toContain('evaluate declared compatibility');
});
