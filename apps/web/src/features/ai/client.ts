import type { AIGroundedAnswer, LocalAIHealth, SSEEvent } from './types';

const LOOPBACK_HOSTS = new Set(['127.0.0.1', 'localhost', '::1', '[::1]']);

export function validateLocalEngineUrl(baseUrl: string): string {
  const parsed = new URL(baseUrl.trim());
  if (!['http:', 'https:'].includes(parsed.protocol)) {
    throw new Error('Local AI engine URL must use http or https.');
  }
  if (parsed.username || parsed.password) {
    throw new Error('Local AI engine URL must not include credentials.');
  }
  if (!LOOPBACK_HOSTS.has(parsed.hostname.toLowerCase())) {
    throw new Error('Local AI engine URL must point to loopback only.');
  }
  return baseUrl.trim().replace(/\/+$/, '');
}

export function parseSSEFrames(raw: string): SSEEvent[] {
  const events: SSEEvent[] = [];
  for (const block of raw.split(/\r?\n\r?\n/)) {
    const lines = block.split(/\r?\n/);
    let event = 'message';
    const dataLines: string[] = [];
    for (const line of lines) {
      if (line.startsWith('event:')) event = line.slice(6).trim();
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
    }
    if (!dataLines.length) continue;
    try {
      const parsed: unknown = JSON.parse(dataLines.join('\n'));
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
        events.push({ event, data: parsed as Record<string, unknown> });
      }
    } catch {
      // Ignore malformed SSE frames safely.
    }
  }
  return events;
}

/**
 * Optional client for the loopback-only DependencyWitness local AI API.
 * Session tokens stay in memory only and are never persisted to storage.
 */
export class LocalAIClient {
  readonly baseUrl: string;
  private token: string | null;

  constructor(baseUrl = 'http://127.0.0.1:8765', token: string | null = null) {
    this.baseUrl = validateLocalEngineUrl(baseUrl);
    this.token = token;
  }

  setSessionToken(token: string | null): void {
    this.token = token;
  }

  private headers(): Record<string, string> {
    const result: Record<string, string> = {
      'Content-Type': 'application/json',
    };
    if (this.token) result.Authorization = `Bearer ${this.token}`;
    return result;
  }

  async health(signal?: AbortSignal): Promise<LocalAIHealth> {
    const response = await fetch(`${this.baseUrl}/api/v1/health`, {
      method: 'GET',
      signal,
    });
    if (!response.ok) {
      throw new Error(`Local AI engine unavailable (${response.status}).`);
    }
    return (await response.json()) as LocalAIHealth;
  }

  async chat(
    payload: {
      index_id: string;
      question: string;
      model: string;
      cutoff_timestamp?: string;
      conversation_id?: string;
    },
    signal?: AbortSignal,
  ): Promise<AIGroundedAnswer> {
    const response = await fetch(`${this.baseUrl}/api/v1/chat`, {
      method: 'POST',
      headers: this.headers(),
      body: JSON.stringify(payload),
      signal,
    });
    if (!response.ok) {
      throw new Error(`Local AI chat failed (${response.status}).`);
    }
    return (await response.json()) as AIGroundedAnswer;
  }
}
