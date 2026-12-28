import { useRef, useState } from 'react';
import { SiteFooter } from '../../components/SiteFooter';
import { SiteHeader } from '../../components/SiteHeader';
import { LocalAIClient } from './client';
import type { AIGroundedAnswer, LocalAIHealth, SSEEvent } from './types';

function formatActivityLabel(item: SSEEvent): string {
  const tool = typeof item.data.tool === 'string' ? item.data.tool : '';
  const step = typeof item.data.step === 'string' ? item.data.step : '';
  if (item.event === 'tool_started') {
    return `Started ${tool || step || 'tool'}${step && tool ? ` (${step})` : ''}`;
  }
  if (item.event === 'tool_completed') {
    const hits =
      typeof item.data.hits === 'number' ? ` · ${item.data.hits} hit(s)` : '';
    const satisfies =
      typeof item.data.satisfies === 'boolean'
        ? ` · satisfies=${String(item.data.satisfies)}`
        : '';
    return `Completed ${tool || step || 'tool'}${hits}${satisfies}`;
  }
  if (item.event === 'evidence_evaluated') {
    const count =
      typeof item.data.count === 'number' ? item.data.count : 0;
    return `Evaluated evidence · ${count} chunk(s)`;
  }
  if (item.event === 'approval_required') return 'Awaiting human approval';
  if (item.event === 'investigation_started') return 'Investigation started';
  if (item.event === 'investigation_completed') return 'Investigation completed';
  if (item.event === 'investigation_cancelled') return 'Investigation cancelled';
  if (item.event === 'investigation_failed') {
    const err = typeof item.data.error === 'string' ? item.data.error : 'error';
    return `Investigation failed (${err})`;
  }
  return item.event;
}

export function AIAssistant() {
  const [engineUrl, setEngineUrl] = useState('http://127.0.0.1:8765');
  const [sessionToken, setSessionToken] = useState('');
  const [health, setHealth] = useState<LocalAIHealth | null>(null);
  const [connectionError, setConnectionError] = useState('');
  const [checking, setChecking] = useState(false);

  const [indexId, setIndexId] = useState('');
  const [model, setModel] = useState('');
  const [cutoff, setCutoff] = useState('');
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [answer, setAnswer] = useState<AIGroundedAnswer | null>(null);
  const [activity, setActivity] = useState<SSEEvent[]>([]);
  const requestRef = useRef<AbortController | null>(null);

  async function checkConnection() {
    setChecking(true);
    setConnectionError('');
    setHealth(null);
    try {
      const client = new LocalAIClient(engineUrl, sessionToken || null);
      const status = await client.health();
      setHealth(status);
    } catch (err) {
      setConnectionError(
        err instanceof Error
          ? err.message
          : 'Could not reach the local AI engine.',
      );
    } finally {
      setChecking(false);
    }
  }

  async function askQuestion(event: React.FormEvent) {
    event.preventDefault();
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    setLoading(true);
    setError('');
    setAnswer(null);
    setActivity([]);
    try {
      const client = new LocalAIClient(engineUrl, sessionToken || null);
      const result = await client.chat(
        {
          index_id: indexId.trim(),
          question: question.trim(),
          model: model.trim(),
          ...(cutoff.trim() ? { cutoff_timestamp: cutoff.trim() } : {}),
        },
        controller.signal,
      );
      if (requestRef.current === controller) setAnswer(result);
    } catch (err) {
      if (requestRef.current === controller) {
        setError(
          controller.signal.aborted
            ? 'Request cancelled.'
            : err instanceof Error
              ? err.message
              : 'AI query failed.',
        );
      }
    } finally {
      if (requestRef.current === controller) setLoading(false);
    }
  }

  async function runStreamedInvestigation() {
    if (!indexId.trim() || !model.trim() || !question.trim()) {
      setError('Index ID, model, and question are required.');
      return;
    }
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    setLoading(true);
    setError('');
    setAnswer(null);
    setActivity([]);
    try {
      const client = new LocalAIClient(engineUrl, sessionToken || null);
      await client.streamInvestigation(
        {
          index_id: indexId.trim(),
          question: question.trim(),
          model: model.trim(),
          ...(cutoff.trim() ? { cutoff_timestamp: cutoff.trim() } : {}),
        },
        (frame) => {
          if (requestRef.current !== controller) return;
          if (frame.event === 'result') {
            const rawAnswer = frame.data.answer;
            if (rawAnswer && typeof rawAnswer === 'object') {
              setAnswer(rawAnswer as AIGroundedAnswer);
            }
          } else {
            setActivity((prev) => [...prev, frame]);
          }
        },
        controller.signal,
      );
    } catch (err) {
      if (requestRef.current === controller) {
        setError(
          controller.signal.aborted
            ? 'Investigation cancelled.'
            : err instanceof Error
              ? err.message
              : 'Streamed investigation failed.',
        );
      }
    } finally {
      if (requestRef.current === controller) setLoading(false);
    }
  }

  return (
    <>
      <SiteHeader active="ai" />
      <main className="shell">
        <div className="intro">
          <h1>AI investigation assistant</h1>
          <p>
            Optional loopback-only RAG assistant grounded in indexed local
            investigations. All deterministic DependencyWitness features work
            without AI.
          </p>
        </div>

        <section className="panel" aria-label="Local AI engine connection">
          <h2 style={{ marginTop: 0 }}>Local engine connection</h2>
          <p className="source">
            Session tokens are held in memory only and never persisted to
            browser storage. Start the local service with:
          </p>
          <code className="cli-cmd" style={{ marginBottom: 14 }}>
            cd engine &amp;&amp; uv sync --extra ai &amp;&amp; uv run
            dependencywitness ai serve
          </code>
          <div className="controls-row">
            <label>
              Loopback URL
              <input
                value={engineUrl}
                onChange={(e) => setEngineUrl(e.target.value)}
                placeholder="http://127.0.0.1:8765"
              />
            </label>
            <label>
              Session token (memory-only)
              <input
                type="password"
                value={sessionToken}
                onChange={(e) => setSessionToken(e.target.value)}
                placeholder="Paste ephemeral bearer token"
                autoComplete="off"
              />
            </label>
            <button
              type="button"
              className="btn-secondary"
              disabled={checking}
              onClick={() => {
                void checkConnection();
              }}
            >
              {checking ? 'Checking…' : 'Check connection'}
            </button>
          </div>
          <p role="status">
            {health
              ? `Connected · FTS5: ${health.fts5_available ? 'available' : 'unavailable'} · Ollama: ${health.ollama_available ? 'reachable' : 'unavailable'}`
              : ''}
          </p>
          {connectionError && <p role="alert">{connectionError}</p>}
        </section>

        <section className="panel" aria-label="Ask grounded question">
          <h2 style={{ marginTop: 0 }}>Grounded question</h2>
          <form onSubmit={(e) => void askQuestion(e)}>
            <div className="controls-row">
              <label>
                Index ID
                <input
                  value={indexId}
                  onChange={(e) => setIndexId(e.target.value)}
                  placeholder="Investigation index ID"
                  required
                />
              </label>
              <label>
                Ollama model
                <input
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  placeholder="e.g. qwen2.5-coder:3b"
                  required
                />
              </label>
              <label>
                Historical cutoff (optional)
                <input
                  value={cutoff}
                  onChange={(e) => setCutoff(e.target.value)}
                  placeholder="2023-12-31T23:59:59Z"
                />
              </label>
            </div>
            <label htmlFor="ai-question">Question</label>
            <div className="search">
              <input
                id="ai-question"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Which findings are inconclusive and why?"
                required
              />
              {loading && (
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => requestRef.current?.abort()}
                >
                  Cancel
                </button>
              )}
              <button
                type="button"
                className="btn-secondary"
                disabled={loading}
                onClick={() => {
                  void runStreamedInvestigation();
                }}
              >
                {loading ? 'Streaming…' : 'Run investigation'}
              </button>
              <button type="submit" disabled={loading}>
                {loading ? 'Querying…' : 'Ask assistant'}
              </button>
            </div>
          </form>
          <p role="status">{loading ? 'Waiting for local AI engine…' : ''}</p>
          {error && <p role="alert">{error}</p>}

          {activity.length > 0 && (
            <section
              className="matrix-evidence"
              aria-label="Investigation tool activity"
            >
              <h3>Tool activity</h3>
              <ol>
                {activity.map((item, idx) => (
                  <li key={`${item.event}-${idx}`}>
                    {formatActivityLabel(item)}
                  </li>
                ))}
              </ol>
            </section>
          )}

          {answer && (
            <article className="matrix-evidence" aria-label="Grounded AI answer">
              <h3>
                Response{' '}
                <span className="wb-badge">{answer.epistemic_label}</span>
              </h3>
              <p>{answer.answer}</p>
              <p className="source">
                Model: <code>{answer.model}</code> · Evidence sufficient:{' '}
                {answer.evidence_sufficient ? 'yes' : 'no'}
              </p>
              {answer.invalid_citations.length > 0 && (
                <p role="alert">
                  Removed {answer.invalid_citations.length} unverified
                  citation(s): {answer.invalid_citations.join(', ')}
                </p>
              )}
              <h4>Validated citations ({answer.citations.length})</h4>
              {answer.citations.length === 0 ? (
                <p>No validated citations linked to this response.</p>
              ) : (
                <ul>
                  {answer.citations.map((cit) => (
                    <li key={cit.chunk_id}>
                      <code>{cit.chunk_id}</code>
                      {cit.file_path && <> · {cit.file_path}</>}
                      {cit.commit_sha && (
                        <> · {cit.commit_sha.slice(0, 8)}</>
                      )}
                      {cit.excerpt && (
                        <p className="source">{cit.excerpt}</p>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              {answer.limitations.length > 0 && (
                <>
                  <h4>Limitations</h4>
                  <ul>
                    {answer.limitations.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </>
              )}
            </article>
          )}
        </section>

        <SiteFooter />
      </main>
    </>
  );
}
