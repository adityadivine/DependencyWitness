import { expect, test } from 'vitest';
import {
  LocalAIClient,
  parseSSEFrames,
  validateLocalEngineUrl,
} from './client';

test('enforces loopback-only local engine URLs without credentials', () => {
  expect(validateLocalEngineUrl('http://127.0.0.1:8765/')).toBe(
    'http://127.0.0.1:8765',
  );
  expect(validateLocalEngineUrl('http://localhost:8765')).toBe(
    'http://localhost:8765',
  );
  expect(() => validateLocalEngineUrl('https://remote.example.com')).toThrow(
    'loopback',
  );
  expect(() =>
    validateLocalEngineUrl('http://user:pass@127.0.0.1:8765'),
  ).toThrow('credentials');
});

test('parses valid SSE frames and ignores malformed ones safely', () => {
  const raw =
    'event: tool_started\ndata: {"step":"search"}\n\n' +
    'event: bad\ndata: {not-json\n\n' +
    'event: response_delta\ndata: {"text":"ok"}\n\n';
  expect(parseSSEFrames(raw)).toEqual([
    { event: 'tool_started', data: { step: 'search' } },
    { event: 'response_delta', data: { text: 'ok' } },
  ]);
});

test('LocalAIClient constructs with loopback URL and accepts memory-only token', () => {
  const client = new LocalAIClient('http://127.0.0.1:8765', 'ephemeral');
  client.setSessionToken(null);
  expect(client.baseUrl).toBe('http://127.0.0.1:8765');
});
