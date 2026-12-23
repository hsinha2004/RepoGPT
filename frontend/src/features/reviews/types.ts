export interface FindingEvidence {
  source_id: string;
  path: string;
  start_line: number;
  end_line: number;
}

export interface ReviewFinding {
  id: string;
  path: string;
  start_line: number;
  end_line: number;
  side: "LEFT" | "RIGHT";
  category:
    | "bug"
    | "security"
    | "performance"
    | "error_handling"
    | "concurrency"
    | "api_contract"
    | "testing"
    | "maintainability"
    | "documentation";
  severity: "critical" | "high" | "medium" | "low" | "info";
  title: string;
  explanation: string;
  suggestion?: string | null;
  suggested_code?: string | null;
  evidence: FindingEvidence[];
  confidence: number;
  origin: "llm" | "static";
  status: "pending" | "accepted" | "rejected" | "edited";
  user_note?: string | null;
}

export interface ReviewStats {
  files_changed: number;
  lines_added: number;
  lines_deleted: number;
  findings_count: number;
  accepted_count: number;
  rejected_count: number;
}

export interface ReviewSource {
  type: "github" | "upload" | "webhook"; // webhook: a pull request too, started by GitHub
  pr_number?: number;
  pr_url?: string;
  base_sha?: string;
  head_sha?: string;
  patch_filename?: string;
}

export interface ReviewDoc {
  id: string;
  repo_id: string;
  user_id: string;
  source: ReviewSource;
  status: "pending" | "running" | "completed" | "failed";
  risk_level: "low" | "medium" | "high" | "critical";
  stats: ReviewStats;
  summary: string;
  file_walkthrough: Array<{
    path: string;
    added_lines: number;
    deleted_lines: number;
    findings_count: number;
    error?: string | null;
  }>;
  findings: ReviewFinding[];
  general_comments: Array<{
    path: string;
    title: string;
    comment: string;
  }>;
  published_to_github: boolean;
  github_review_id?: string | null;
  github_review_url?: string | null;
  error?: string | null;
  commit_status_error?: string | null;
  indexed_commit_mismatch: boolean;
  created_at: string;
  updated_at: string;
}
