export interface CitationUI {
  source_id: string;
  path: string;
  start_line: number;
  end_line: number;
  symbol?: string | null;
}

export interface SourceUI {
  id: string;
  repo_id?: string;
  path: string;
  start_line: number;
  end_line: number;
  symbol?: string | null;
  language?: string;
  chunk_type?: string;
  snippet: string;
  scores?: {
    rrf?: number;
    rerank?: number | null;
  };
}

export interface ConfidenceUI {
  score: number;
  label: "High" | "Medium" | "Low" | "N/A";
  factors: {
    r: number;
    c: number;
    k: number;
    g?: number | null;
  };
  insufficient?: boolean;
}

export interface RouteUI {
  intent: string;
  strategy: string;
  weights: { bm25: number; vector: number };
  enrich: { symbol_lookup: boolean; graph_expand: boolean };
  identifiers: string[];
  search_queries: string[];
  reason: string;
}

export interface MessageUI {
  id: string;
  conversation_id: string;
  user_id: string;
  role: "user" | "assistant";
  content: string;
  status: "streaming" | "complete" | "stopped" | "error";
  paths?: string[];
  route?: RouteUI | null;
  sources?: SourceUI[];
  citations?: CitationUI[];
  confidence?: ConfidenceUI | null;
  usage?: { prompt_tokens?: number; completion_tokens?: number; cost_usd?: number | null } | null;
  latency_ms?: Record<string, number>;
  trace?: { warnings?: string[] } & Record<string, unknown>;
  cached?: boolean;
  feedback?: { rating: "up" | "down"; comment?: string | null; expected_files?: string[]; at: string } | null;
  created_at: string;
}

export interface ConversationUI {
  id: string;
  repo_id: string;
  user_id: string;
  title: string;
  extra_repo_ids?: string[];
  share_token?: string | null;
  message_count: number;
  created_at: string;
  updated_at: string;
}

/** The answer being written right now. It belongs to one conversation, not to the page. */
export interface LiveAnswer {
  convId: string;
  question: string;
  paths: string[];
  regenerateOf?: string;
  // Known once the server has stored both messages.
  messageId?: string;
  userMessageId?: string;
  status: string;
  content: string;
  sources: SourceUI[];
  route: RouteUI | null;
  citations: CitationUI[];
  confidence: ConfidenceUI | null;
  timings: Record<string, number>;
}
