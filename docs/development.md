# RepoGPT — Developer & Contributor Guide

This guide describes how to set up the local development environment, run test suites and quality gates, add new tree-sitter language extractors, and integrate custom LLM/embedding providers.

---

## 1. Prerequisites

- **Python**: 3.12 or newer
- **Node.js**: 22 or newer (with npm)
- **Package Manager**: `uv` for Python (`pip install uv`)
- **Docker & Docker Compose**: v2.20+ (optional for native local execution, required for containerized dev)

---

## 2. Quickstart Setup

### Automated Setup via Makefile
```bash
make setup
```
This generates cryptographically secure secrets in `.env` using `scripts/generate_secrets.py` and installs git pre-commit hooks.

### Environment Configuration
Edit `.env` to configure your preferred LLM provider:
```bash
# Offline zero-key mode (works out of the box for tests and local development)
LLM_PROVIDER=fake
EMBEDDING_PROVIDER=fake
RERANKER_PROVIDER=fake

# Or real LLM provider (Gemini, Anthropic, OpenAI, Groq, Ollama)
LLM_PROVIDER=gemini
LLM_API_KEY=your_gemini_api_key
```

### Running with Docker Compose
```bash
make dev
```
Starts backend API (`http://localhost:8000`), Celery worker, MongoDB (`localhost:27017`), Redis (`localhost:6379`), ChromaDB (`localhost:8001`), and Vite frontend with hot reload (`http://localhost:5173`).

### Seeding Initial Data
```bash
make seed
```
Creates the administrator account (`ADMIN_EMAIL` and `ADMIN_PASSWORD` from `.env`) if there is none, and imports the TaskFlow sample repository for it.

---

## 3. Running Locally Without Docker

### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Or .\.venv\Scripts\Activate.ps1 on Windows
uv pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm ci
npm run dev
```

---

## 4. Quality Gates & Test Commands

Every pull request must pass the automated quality gates:

```bash
# Run all backend unit & integration tests
make test-backend

# Run frontend unit tests
make test-frontend

# Run linting (Ruff for Python, ESLint for TypeScript)
make lint

# Run type checking (strict Mypy for backend, tsc for frontend)
make typecheck

# Code formatting
make fmt

# End-to-end Playwright tests
make e2e
```

---

## 5. Adding a New Language

Python, TypeScript, JavaScript, Java and Go have their own extractors. C, C++, C#, PHP, Ruby and Rust share one, because their syntax trees differ mostly in the names of the nodes. A new language usually needs only a table there. The grammar itself comes with `tree-sitter-language-pack`.

1. Add a `Grammar(...)` to `GRAMMARS` in `backend/app/services/parsing/extractors/grammar.py`: which nodes are types, functions, containers and imports.
2. Add the file endings to `MORE_LANGUAGES` in `backend/app/services/parsing/registry.py`.
3. Add a function that turns an import into a file of the repository to `backend/app/services/graph/resolvers/more.py`. Without it the file map has no lines for this language.
4. Add tests to `backend/tests/unit/test_more_languages.py`: functions and classes with exact line numbers, and one import that is found.
5. Build the image again: `docker compose build`. The grammars are downloaded during the build, because the containers cannot write to their disk.
6. Repositories that are already imported need **Read again from the start** in their settings.

---

## 6. Adding a New AI or Embedding Provider

### AI provider
A service with an OpenAI-compatible API needs no code: set `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL` and `LLM_MODEL`. For any other:
1. Write a class with `complete(...)` and `stream(...)` like the protocol `LLMProvider` in `backend/app/services/llm/base.py`.
2. Return it from `get_llm_provider` in `backend/app/services/llm/factory.py`.
3. Add its default models to `presets.py` and their prices to `pricing.py` in the same folder.

### Embedding provider
1. Write a class like `EmbeddingProvider` in `backend/app/services/indexing/embeddings/base.py`, with `embed_documents` and `embed_query`.
2. Return it from `get_embedding_provider` in `factory.py` in the same folder.

---

## 7. Changing What Is Stored

When a change makes existing search data wrong or incomplete, raise `INDEX_VERSION` in `backend/app/services/ingestion/stages.py`. The next sync of a repository then reads all its files again, and `python -m app.scripts.reindex` does it for every repository at once.
