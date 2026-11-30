/**
 * Plain-language names for the technical ideas the UI shows, so the same thing is always
 * called the same thing. The technical term stays available as a secondary label for
 * people who know it (and for the project report).
 */

export type StrategyId = "auto" | "keyword" | "vector" | "hybrid" | "hybrid_rerank";

export const STRATEGIES: Record<StrategyId, { label: string; technical: string; help: string }> = {
  auto: {
    label: "Automatic",
    technical: "Auto (router)",
    help: "RepoGPT looks at your question and picks the best search method for it.",
  },
  keyword: {
    label: "Exact words",
    technical: "Keyword (BM25)",
    help: "Finds code that contains the same words as your question.",
  },
  vector: {
    label: "Similar meaning",
    technical: "Vector",
    help: "Finds code that means the same thing, even if it uses different words.",
  },
  hybrid: {
    label: "Words + meaning",
    technical: "Hybrid (RRF)",
    help: "Combines exact-word and similar-meaning results into one list.",
  },
  hybrid_rerank: {
    label: "Words + meaning, double-checked",
    technical: "Hybrid + rerank",
    help: "Combines both methods, then a second model re-orders the top results. Most accurate, a little slower.",
  },
};

export const strategyLabel = (id: string) => STRATEGIES[id as StrategyId]?.label ?? id;

/** What kind of question the user asked (the router's "intent"). */
export const QUESTION_TYPES: Record<string, string> = {
  locate: "Where is something",
  explain: "Explain code",
  flow: "How something flows",
  architecture: "Big picture",
  dependency: "What uses what",
  config: "Setup and settings",
  general: "General programming",
  out_of_scope: "Not about this code",
};

export const questionTypeLabel = (intent: string) => QUESTION_TYPES[intent] ?? intent;

/** Steps that make up one search or answer, as reported in timing breakdowns. */
export const STEP_LABELS: Record<string, string> = {
  contextualize: "Reading the conversation",
  route: "Understanding the question",
  retrieve: "Searching the code",
  graph_expand: "Following imports",
  rerank: "Double-checking results",
  context: "Preparing the code for the AI",
  generate: "Writing the answer",
  verify: "Checking citations",
  first_token: "Time to first word",
  total: "Total",
};

export const stepLabel = (key: string) => STEP_LABELS[key.replace(/_ms$/, "")] ?? key;
