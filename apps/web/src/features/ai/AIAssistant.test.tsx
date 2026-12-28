import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, test } from 'vitest';
import { AIAssistant } from './AIAssistant';

test('AIAssistant renders loopback connection controls, memory-only token notice and setup instructions', () => {
  const html = renderToStaticMarkup(createElement(AIAssistant));
  expect(html).toContain('AI investigation assistant');
  expect(html).toContain('memory only');
  expect(html).toContain('uv sync --extra ai');
  expect(html).toContain('Check connection');
  expect(html).toContain('Run investigation');
  expect(html).toContain('Ask assistant');
  expect(html).toContain('role="status"');
});
