export interface Repository {
  owner: string;
  name: string;
}
export interface ManifestCommit {
  sha: string;
  committedAt: string;
}
export interface ManifestSnapshot extends ManifestCommit {
  repository: string;
  path: string;
  sourceUrl: string;
  retrievedAt: string;
  contentHash: string;
  declarations: Record<string, string>;
}

export const categories = [
  'dependencies',
  'devDependencies',
  'peerDependencies',
  'optionalDependencies',
];
export const historyPageSize = 10;
export const historyPageLimit = 3;
export const repositoryLimit = 5;
export const requestLimit = 40;
const manifestBytes = 1024 * 1024;
const responseBytes = 2 * manifestBytes;
const shaPattern = /^[a-f0-9]{40}$/;

export function parseRepository(input: string): Repository {
  const match =
    /^(?:https:\/\/github\.com\/)?([A-Za-z0-9-]{1,39})\/([A-Za-z0-9_.-]{1,100})\/?$/.exec(
      input.trim(),
    );
  if (!match || ['.', '..'].includes(match[2]!))
    throw new Error('Enter a public GitHub owner/repository.');
  return { owner: match[1]!, name: match[2]! };
}

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value))
    throw new Error('Expected a JSON object.');
  return value as Record<string, unknown>;
}

function base(repo: Repository): string {
  const valid = parseRepository(repo.owner + '/' + repo.name);
  return 'https://api.github.com/repos/' + valid.owner + '/' + valid.name;
}

export function manifestPath(path: string): string {
  const parts = path.split('/');
  if (
    path.length > 512 ||
    parts.at(-1) !== 'package.json' ||
    parts.some(
      (part) =>
        !part ||
        part === '.' ||
        part === '..' ||
        !/^[A-Za-z0-9_.@-]+$/.test(part),
    )
  ) {
    throw new Error('Invalid manifest path.');
  }
  return parts.map(encodeURIComponent).join('/');
}

export class GitHubRequestError extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message);
  }
}

async function readJson(response: Response): Promise<unknown> {
  const reader = response.body?.getReader();
  if (!reader) throw new Error('Empty GitHub response.');
  let bytes = 0;
  const chunks: Uint8Array[] = [];
  try {
    if (Number(response.headers.get('content-length')) > responseBytes)
      throw new Error('GitHub response exceeds 2 MiB.');
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      bytes += value.byteLength;
      if (bytes > responseBytes)
        throw new Error('GitHub response exceeds 2 MiB.');
      chunks.push(value);
    }
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
  const decoder = new TextDecoder('utf-8', { fatal: true });
  return JSON.parse(
    chunks.map((chunk) => decoder.decode(chunk, { stream: true })).join('') +
      decoder.decode(),
  );
}

export class GitHubHistoryClient {
  used = 0;
  remaining: number | null = null;
  private retryAt = 0;

  startBatch() {
    this.used = 0;
  }

  private async request(url: string, signal: AbortSignal) {
    signal.throwIfAborted();
    if (this.retryAt > Date.now()) {
      throw new GitHubRequestError(
        'GitHub rate limit reached. Try again after ' +
          new Date(this.retryAt).toISOString() +
          '.',
      );
    }
    if (this.used >= requestLimit)
      throw new GitHubRequestError(
        'History request budget reached. Continue to retrieve more snapshots.',
      );
    this.used++;
    const requestSignal = AbortSignal.any([
      signal,
      AbortSignal.timeout(12_000),
    ]);
    const response = await fetch(url, {
      signal: requestSignal,
      credentials: 'omit',
      cache: 'no-store',
      redirect: 'error',
      headers: { Accept: 'application/vnd.github+json' },
    }).catch(() => {
      throw new GitHubRequestError(
        'GitHub request timed out or could not connect.',
      );
    });
    const remaining = response.headers.get('x-ratelimit-remaining');
    this.remaining =
      remaining !== null && /^\d+$/.test(remaining) ? Number(remaining) : null;
    const retryAfter = response.headers.get('retry-after');
    const reset = Number(response.headers.get('x-ratelimit-reset')) * 1000;
    const retryTime =
      retryAfter && /^\d+$/.test(retryAfter)
        ? Date.now() + Number(retryAfter) * 1000
        : Date.parse(retryAfter ?? '');
    const secondaryLimit =
      response.status === 403 && this.remaining !== 0 && retryAfter === null
        ? await readJson(response)
            .then((data) => /rate limit/i.test(String(object(data).message)))
            .catch(() => false)
        : false;
    const throttled =
      secondaryLimit ||
      response.status === 429 ||
      (response.status === 403 &&
        (this.remaining === 0 || retryAfter !== null));
    if (throttled || this.remaining === 0) {
      this.retryAt = Math.max(
        Date.now() + 1000,
        retryTime || 0,
        this.remaining === 0 ? reset : 0,
      );
      if (this.retryAt <= Date.now() + 1000) this.retryAt = Date.now() + 60_000;
    }
    if (!response.ok) {
      await response.body?.cancel().catch(() => undefined);
      if (throttled)
        throw new GitHubRequestError(
          'GitHub rate limit reached. Try again after ' +
            new Date(this.retryAt).toISOString() +
            '.',
        );
      throw new GitHubRequestError(
        'GitHub request failed (HTTP ' + response.status + ').',
        response.status,
      );
    }
    return {
      data: await readJson(response),
      next: /;\s*rel="next"/.test(response.headers.get('link') ?? ''),
    };
  }

  async resolveHead(repo: Repository, signal: AbortSignal): Promise<string> {
    const { data } = await this.request(
      base(repo) + '/commits?per_page=1',
      signal,
    );
    if (!Array.isArray(data) || data.length !== 1)
      throw new Error('Could not resolve repository history.');
    const sha = object(data[0]).sha;
    if (typeof sha !== 'string' || !shaPattern.test(sha))
      throw new Error('Invalid repository head.');
    return sha;
  }

  async listManifestCommits(
    repo: Repository,
    path: string,
    signal: AbortSignal,
    page = 1,
    anchor?: string,
  ) {
    if (!Number.isInteger(page) || page < 1 || page > historyPageLimit)
      throw new Error('Invalid history page.');
    if (anchor && !shaPattern.test(anchor))
      throw new Error('Invalid history anchor.');
    const params = new URLSearchParams({
      path: decodeURIComponent(manifestPath(path)),
      per_page: String(historyPageSize),
      page: String(page),
    });
    if (anchor) params.set('sha', anchor);
    const { data, next } = await this.request(
      base(repo) + '/commits?' + params,
      signal,
    );
    if (!Array.isArray(data) || data.length > historyPageSize)
      throw new Error('Invalid commit history.');
    const commits = data.map((value): ManifestCommit => {
      const item = object(value);
      const committer = object(object(item.commit).committer);
      if (
        typeof item.sha !== 'string' ||
        !shaPattern.test(item.sha) ||
        typeof committer.date !== 'string' ||
        !Number.isFinite(Date.parse(committer.date))
      ) {
        throw new Error('Invalid commit metadata.');
      }
      return { sha: item.sha, committedAt: committer.date };
    });
    return { commits, next };
  }

  async fetchManifest(
    repo: Repository,
    path: string,
    commit: ManifestCommit,
    signal: AbortSignal,
  ): Promise<ManifestSnapshot> {
    if (!shaPattern.test(commit.sha))
      throw new Error('Expected exact commit SHA.');
    const sourceUrl =
      base(repo) + '/contents/' + manifestPath(path) + '?ref=' + commit.sha;
    const { data: payload } = await this.request(sourceUrl, signal);
    const data = object(payload);
    if (
      data.type !== 'file' ||
      data.encoding !== 'base64' ||
      typeof data.content !== 'string' ||
      typeof data.size !== 'number' ||
      !Number.isSafeInteger(data.size) ||
      data.size < 0 ||
      data.size > manifestBytes ||
      data.content.length > 1_500_000
    ) {
      throw new Error('Unsupported or oversized manifest.');
    }
    const bytes = Uint8Array.from(
      atob(data.content.replace(/\s/g, '')),
      (char) => char.charCodeAt(0),
    );
    if (bytes.length !== data.size) throw new Error('Manifest size mismatch.');
    const declarations: Record<string, string> = Object.create(null);
    try {
      const manifest = object(
        JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes)),
      );
      for (const category of categories) {
        if (!Object.hasOwn(manifest, category)) continue;
        for (const [name, range] of Object.entries(
          object(manifest[category]),
        )) {
          if (typeof range !== 'string')
            throw new Error('Invalid dependency range.');
          declarations[category + ':' + name] = range;
        }
      }
    } catch {
      throw new Error('Malformed manifest or dependency declarations.');
    }
    const digest = await crypto.subtle.digest('SHA-256', bytes);
    const contentHash = Array.from(new Uint8Array(digest), (byte) =>
      byte.toString(16).padStart(2, '0'),
    ).join('');
    return {
      ...commit,
      repository: repo.owner + '/' + repo.name,
      path,
      sourceUrl,
      retrievedAt: new Date().toISOString(),
      contentHash,
      declarations,
    };
  }
}
