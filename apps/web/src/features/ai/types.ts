export interface AICitation {
  chunk_id: string;
  evidence_id?: string | null;
  repository_id?: string | null;
  commit_sha?: string | null;
  file_path?: string | null;
  line_start?: number | null;
  line_end?: number | null;
  package_version?: string | null;
  source_url?: string | null;
  excerpt: string;
}

export interface AIGroundedAnswer {
  conversation_id: string;
  question: string;
  answer: string;
  citations: AICitation[];
  invalid_citations: string[];
  limitations: string[];
  evidence_sufficient: boolean;
  model: string;
  epistemic_label: string;
}

export interface LocalAIHealth {
  status: string;
  ollama_available: boolean;
  fts5_available: boolean;
}

export interface SSEEvent {
  event: string;
  data: Record<string, unknown>;
}
