# RepoGPT — REST API & Server-Sent Events Reference

This document provides a narrative reference for the RepoGPT REST API (`/api/v1`) and Server-Sent Events (SSE) streaming protocols per §7 and §12 of the system specification.

---

## 1. OpenAPI Specification & Interactive Documentation

RepoGPT automatically publishes its complete, strongly-typed OpenAPI 3.1 specification:
- **Interactive Swagger UI**: `http://localhost:8000/api/docs` (off in production)
- **OpenAPI Schema (JSON)**: `http://localhost:8000/api/openapi.json`
- **TypeScript Type Definitions**: Synchronized directly into `frontend/src/api/schema.d.ts`

---

## 2. Authentication & Security Baseline (§7.4, §11)

### 2.1 Token Architecture
- **Access token**: a JSON Web Token, valid for 15 minutes, signed with HMAC-SHA256. Sent in the header `Authorization: Bearer <token>`. The website keeps it in memory only.
- **Refresh token**: a random value, valid for 7 days, in an `HttpOnly`, `SameSite=Lax` cookie (`Secure` with `COOKIE_SECURE=true`) that is sent only to `/api/v1/auth`. Every use replaces it. When an old one is used again, the whole sign-in ends. One exception: for 10 seconds after a change the old token still works if its replacement was not used, because a page that is reloaded at that moment never receives the new cookie.
- **CSRF protection**: `POST /api/v1/auth/refresh` is the only request that relies on a cookie. It needs the header `X-CSRF-Token` with the value of the cookie `rg_csrf`.
- **API token** (`rgpt_...`): made in **Settings > Security** for Claude Code, Cursor and scripts, and sent like an access token. It allows `GET` requests and search, never changes, and never administration.

### 2.2 Anti-Enumeration Behavior (§7.5, §11.7)
To completely prevent user-enumeration and repository-probing attacks:
- Requests lacking authentication credentials receive `401 Unauthorized`.
- Requests from authenticated users attempting to access non-existent or unauthorized resources receive identical `404 Not Found` responses.

---

## 3. Server-Sent Events (SSE) Protocol (§9.4, §12.4)

RepoGPT utilizes SSE for real-time ingestion progress and streaming LLM token generation. Caddy is configured with `flush_interval -1` to disable proxy buffering.

### 3.1 Job progress (`GET /api/v1/jobs/{job_id}/events`)

Every event is called `progress`. The stream ends when `status` is `succeeded`, `failed` or `cancelled`.

```
event: progress
data: {"job_id": "...", "repo_id": "...", "status": "running", "stage": "parsing", "progress": 45, "message": "...", "counters": {}, "warnings": []}
```

### 3.2 Chat (`POST /api/v1/conversations/{conversation_id}/messages`)

Body: `content` (the question), and optionally `strategy` (`auto`, `keyword`, `vector`, `hybrid`, `hybrid_rerank`), `paths` (files or folders the answer must come from) and `regenerate_of` (id of an answer to write again).

| Event | Data |
|---|---|
| `meta` | `conversation_id`, `user_message_id`, `message_id` (of the answer) |
| `status` | `stage` and `detail`: what is happening now, also warnings such as a search that is down |
| `route` | How the question was understood, and the search method |
| `sources` | The code snippets the answer is based on, each with its `source_id` (`S1`, `S2`, …) |
| `token` | `text`: the next piece of the answer |
| `citations` | The checked citations and the final `text` of the answer |
| `confidence` | `score`, `label` and the factors |
| `done` | Token use, times, and whether the answer came from the cache |
| `error` | `code` and `message`; nothing follows |

---

## 4. All Endpoints

Errors always have the form `{"error": {"code", "message", "details", "request_id"}}`.

### Accounts and sign-in
| Method | Path | What it does |
|---|---|---|
| `POST` | `/api/v1/auth/register` | Register account |
| `POST` | `/api/v1/auth/login` | User login |
| `POST` | `/api/v1/auth/forgot-password` | Email a password reset link |
| `POST` | `/api/v1/auth/reset-password` | Set a new password by email link |
| `POST` | `/api/v1/auth/refresh` | Rotate refresh token |
| `POST` | `/api/v1/auth/logout` | Log out current session |
| `POST` | `/api/v1/auth/logout-all` | Log out of all devices |
| `GET` | `/api/v1/auth/me` | Get current user profile |
| `GET` | `/api/v1/users/me` | Get your profile |
| `DELETE` | `/api/v1/users/me` | Delete user account and all owned assets |
| `PATCH` | `/api/v1/users/me` | Update user profile |
| `POST` | `/api/v1/users/me/password` | Change user password |
| `PUT` | `/api/v1/users/me/github-token` | Set personal access token |
| `DELETE` | `/api/v1/users/me/github-token` | Delete personal access token |
| `POST` | `/api/v1/users/me/github-token/test` | Test personal access token validity |
| `POST` | `/api/v1/users/me/api-token` | Create an API token |
| `DELETE` | `/api/v1/users/me/api-token` | Remove the API token |
| `GET` | `/api/v1/users/me/usage` | Get quotas and usage |

### Repositories
| Method | Path | What it does |
|---|---|---|
| `POST` | `/api/v1/repos` | Add repository from GitHub |
| `GET` | `/api/v1/repos` | List accessible repositories |
| `POST` | `/api/v1/repos/upload` | Upload ZIP repository |
| `GET` | `/api/v1/repos/{repo_id}` | Get repository details |
| `PATCH` | `/api/v1/repos/{repo_id}` | Update repository settings |
| `DELETE` | `/api/v1/repos/{repo_id}` | Delete repository and all indexed artifacts |
| `GET` | `/api/v1/repos/{repo_id}/files` | List repository files |
| `GET` | `/api/v1/repos/{repo_id}/files/{file_path}` | Get repository file content and symbols |
| `GET` | `/api/v1/repos/{repo_id}/symbols` | List or search repository symbols |
| `GET` | `/api/v1/repos/{repo_id}/skipped-files` | List skipped or filtered files |
| `GET` | `/api/v1/repos/{repo_id}/members` | List repository members |
| `POST` | `/api/v1/repos/{repo_id}/members` | Add repository member |
| `DELETE` | `/api/v1/repos/{repo_id}/members/{target_user_id}` | Remove repository member |
| `POST` | `/api/v1/repos/{repo_id}/sync` | Incrementally sync repository to latest commit |
| `POST` | `/api/v1/repos/{repo_id}/reimport` | Import a repository again from the start |
| `POST` | `/api/v1/repos/{repo_id}/search` | Search repository code and documentation |
| `GET` | `/api/v1/repos/{repo_id}/overview` | Get repository onboarding overview |
| `POST` | `/api/v1/repos/{repo_id}/overview/regenerate` | Regenerate repository onboarding overview |
| `GET` | `/api/v1/repos/{repo_id}/graph` | Get repository dependency graph |
| `GET` | `/api/v1/repos/{repo_id}/stats` | Get repository statistics |
| `GET` | `/api/v1/repos/{repo_id}/security-check` | Plain-English pre-deploy security check |
| `GET` | `/api/v1/repos/{repo_id}/impact` | What breaks if this file changes |
| `GET` | `/api/v1/repos/{repo_id}/changes` | What the last sync changed |
| `GET` | `/api/v1/repos/{repo_id}/package-check` | Result of the last package check |
| `POST` | `/api/v1/repos/{repo_id}/package-check` | Look up known security holes in the used packages |

### Chat
| Method | Path | What it does |
|---|---|---|
| `GET` | `/api/v1/repos/{repo_id}/conversations` | List conversations for repository |
| `POST` | `/api/v1/repos/{repo_id}/conversations` | Create a new conversation |
| `GET` | `/api/v1/conversations/{conversation_id}` | Get conversation detail with message history |
| `PATCH` | `/api/v1/conversations/{conversation_id}` | Rename conversation |
| `DELETE` | `/api/v1/conversations/{conversation_id}` | Delete conversation |
| `GET` | `/api/v1/conversations/{conversation_id}/export` | Export conversation to Markdown |
| `POST` | `/api/v1/conversations/{conversation_id}/share` | Create a read-only link to the conversation |
| `DELETE` | `/api/v1/conversations/{conversation_id}/share` | Turn the read-only link off |
| `GET` | `/api/v1/shared/{share_token}` | Read a shared conversation (no login) |
| `POST` | `/api/v1/conversations/{conversation_id}/messages` | Send message and stream response via SSE |
| `POST` | `/api/v1/messages/{message_id}/feedback` | Submit user feedback on assistant message |

### Reviews
| Method | Path | What it does |
|---|---|---|
| `POST` | `/api/v1/repos/{repo_id}/reviews` | Start a code review from a PR URL or diff upload |
| `GET` | `/api/v1/repos/{repo_id}/reviews` | List reviews for repository |
| `GET` | `/api/v1/reviews/{review_id}` | Get code review details and findings |
| `PATCH` | `/api/v1/reviews/{review_id}/findings/{finding_id}` | Accept, reject, or edit review finding |
| `POST` | `/api/v1/reviews/{review_id}/findings/bulk` | Accept or reject several findings at once |
| `POST` | `/api/v1/reviews/{review_id}/publish` | Publish accepted review comments to GitHub |
| `GET` | `/api/v1/reviews/{review_id}/export` | Export review report as Markdown or JSON |

### Jobs
| Method | Path | What it does |
|---|---|---|
| `GET` | `/api/v1/jobs/{job_id}` | Get job status |
| `POST` | `/api/v1/jobs/{job_id}/cancel` | Cancel job |
| `GET` | `/api/v1/jobs/{job_id}/events` | Stream job progress events via SSE |

### Administration
| Method | Path | What it does |
|---|---|---|
| `GET` | `/api/v1/admin/users` | List Users |
| `PATCH` | `/api/v1/admin/users/{user_id}` | Update User |
| `POST` | `/api/v1/admin/users/{user_id}/reset-password` | Reset User Password |
| `GET` | `/api/v1/admin/jobs` | List Jobs |
| `POST` | `/api/v1/admin/jobs/{job_id}/retry` | Retry Job |
| `GET` | `/api/v1/admin/stats` | Get System Stats |
| `GET` | `/api/v1/admin/audit-logs` | List Audit Logs |

### GitHub webhook and health
| Method | Path | What it does |
|---|---|---|
| `GET` | `/api/v1/health/live` | Liveness probe |
| `GET` | `/api/v1/health/ready` | Readiness probe |
| `POST` | `/api/v1/webhooks/github` | GitHub webhook |

### Evaluation
Evaluation has no HTTP API: run it from the command line with `make eval`, `make eval-report` and `make eval-reviews` (see [evaluation.md](evaluation.md)).
