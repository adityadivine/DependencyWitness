import { expect, test, vi, afterEach } from 'vitest';
import { parseRepository, manifestPath, GitHubHistoryClient } from './github';
afterEach(() => vi.unstubAllGlobals());
test('validates repository and manifest inputs', () => {
  expect(parseRepository('https://github.com/expressjs/express')).toEqual({
    owner: 'expressjs',
    name: 'express',
  });
  expect(() => parseRepository('https://evil.example/a/b')).toThrow();
  expect(() => manifestPath('../package.json')).toThrow();
  expect(manifestPath('apps/web/package.json')).toBe('apps/web/package.json');
});
test('retrieves manifest at an exact commit', async () => {
  const sha = 'a'.repeat(40),
    committedAt = '2026-01-01T00:00:00Z';
  const raw = JSON.stringify({ dependencies: { express: '^4.18.0' } });
  const mock = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify([{ sha, commit: { committer: { date: committedAt } } }]),
      ),
    )
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          type: 'file',
          encoding: 'base64',
          size: raw.length,
          content: btoa(raw),
        }),
      ),
    );
  vi.stubGlobal('fetch', mock);
  const repo = parseRepository('owner/repo'),
    signal = new AbortController().signal;
  const client = new GitHubHistoryClient();
  const { commits } = await client.listManifestCommits(
    repo,
    'package.json',
    signal,
  );
  const snapshot = await client.fetchManifest(
    repo,
    'package.json',
    commits[0]!,
    signal,
  );
  expect(snapshot.declarations['dependencies:express']).toBe('^4.18.0');
  expect(snapshot.sourceUrl).toContain('?ref=' + sha);
});

test('uses a pinned history anchor and reconstructs the next page on the GitHub API host', async () => {
  const sha = 'b'.repeat(40);
  const mock = vi
    .fn()
    .mockResolvedValueOnce(new Response(JSON.stringify([{ sha }])))
    .mockResolvedValueOnce(
      new Response('[]', {
        headers: { link: '<https://example.invalid/>; rel="next"' },
      }),
    )
    .mockResolvedValueOnce(new Response('[]'));
  vi.stubGlobal('fetch', mock);
  const client = new GitHubHistoryClient();
  const repo = parseRepository('owner/repo');
  const signal = new AbortController().signal;
  const anchor = await client.resolveHead(repo, signal);
  expect(
    (await client.listManifestCommits(repo, 'package.json', signal, 1, anchor))
      .next,
  ).toBe(true);
  expect(
    (await client.listManifestCommits(repo, 'package.json', signal, 2, anchor))
      .next,
  ).toBe(false);
  const next = new URL(String(mock.mock.calls[2]?.[0]));
  expect(next.hostname).toBe('api.github.com');
  expect(next.searchParams.get('page')).toBe('2');
  expect(next.searchParams.get('sha')).toBe(sha);
});

test('honors rate-limit cooldown across batches and resumes afterward', async () => {
  const now = vi.spyOn(Date, 'now').mockReturnValue(100_000);
  try {
    const mock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(null, { status: 429, headers: { 'retry-after': '30' } }),
      )
      .mockResolvedValueOnce(new Response('[]'));
    vi.stubGlobal('fetch', mock);
    const client = new GitHubHistoryClient();
    const repo = parseRepository('owner/repo');
    const signal = new AbortController().signal;
    await expect(
      client.listManifestCommits(repo, 'package.json', signal),
    ).rejects.toThrow('rate limit');
    client.startBatch();
    await expect(
      client.listManifestCommits(repo, 'package.json', signal),
    ).rejects.toThrow('rate limit');
    expect(mock).toHaveBeenCalledTimes(1);
    now.mockReturnValue(131_000);
    await expect(
      client.listManifestCommits(repo, 'package.json', signal),
    ).resolves.toEqual({ commits: [], next: false });
  } finally {
    now.mockRestore();
  }
});

test('bounds streams without a content length', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValue(new Response(new Uint8Array(2 * 1024 * 1024 + 1))),
  );
  const client = new GitHubHistoryClient();
  await expect(
    client.listManifestCommits(
      parseRepository('owner/repo'),
      'package.json',
      new AbortController().signal,
    ),
  ).rejects.toThrow('exceeds 2 MiB');
});

test('stops at the batch request cap before making another request', async () => {
  const mock = vi.fn(async () => new Response('[]'));
  vi.stubGlobal('fetch', mock);
  const client = new GitHubHistoryClient();
  const repo = parseRepository('owner/repo');
  const signal = new AbortController().signal;
  for (let index = 0; index < 40; index++) {
    await client.listManifestCommits(repo, 'package.json', signal);
  }
  await expect(
    client.listManifestCommits(repo, 'package.json', signal),
  ).rejects.toThrow('request budget');
  expect(mock).toHaveBeenCalledTimes(40);
});

test('reports missing manifests and rejects malformed declarations', async () => {
  const raw = JSON.stringify({ dependencies: { express: null } });
  const mock = vi
    .fn()
    .mockResolvedValueOnce(new Response(null, { status: 404 }))
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          type: 'file',
          encoding: 'base64',
          size: raw.length,
          content: btoa(raw),
        }),
      ),
    );
  vi.stubGlobal('fetch', mock);
  const client = new GitHubHistoryClient();
  const repo = parseRepository('owner/repo');
  const signal = new AbortController().signal;
  const commit = { sha: 'a'.repeat(40), committedAt: '2026-01-01T00:00:00Z' };
  await expect(
    client.fetchManifest(repo, 'package.json', commit, signal),
  ).rejects.toMatchObject({ status: 404 });
  await expect(
    client.fetchManifest(repo, 'package.json', commit, signal),
  ).rejects.toThrow('Malformed manifest');
});
