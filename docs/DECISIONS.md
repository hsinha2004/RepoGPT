# RepoGPT Architecture Decision Records (ADRs)

This document records architectural decisions made where `docs/SPEC.md` permits options or is silent, following the Context -> Decision -> Consequences structure.

---

## ADR-001: Email Is Optional
- **Context**: Password resets usually need an email service. The first version had none, so a user who forgot the password always needed an admin.
- **Decision**: Email stays optional. With `SMTP_HOST` set, "Forgot password?" sends a link that works once and for one hour. Without it, admins generate temporary passwords via `/api/v1/admin/users/{user_id}/reset-password`, which sets `must_change_password=True` and forces a new password at the next sign-in.
- **Consequences**: No email service is needed to run RepoGPT. Sign-up does not check that an email address belongs to the user.

## ADR-002: Dual Vector Store Strategy (ChromaDB + FAISS)
- **Context**: The project proposal specifies "Chroma or FAISS".
- **Decision**: Implement a unified `VectorStore` interface supporting both ChromaDB (default server mode) and FAISS (`IndexFlatIP` file-based mode). Evaluation suite allows direct comparative ablation between them.
- **Consequences**: Flexibility for deployment in resource-constrained or single-binary environments via FAISS, and horizontally scalable vector services via ChromaDB.

## ADR-003: PyMongo Native Async over Motor
- **Context**: PyMongo 4.9+ introduces native `AsyncMongoClient` while Motor is deprecated in modern MongoDB ecosystems.
- **Decision**: Use `pymongo.AsyncMongoClient` directly throughout `app.db.mongo`.
- **Consequences**: Direct compatibility with official MongoDB drivers, avoidance of legacy wrapper bugs, unified connection handling.

## ADR-004: Windows Local Developer Compatibility
- **Context**: The primary development environment is Windows with PowerShell, where Docker Desktop or native CLI tools may vary.
- **Decision**: Tooling supports both Docker containerized execution and local direct execution (`uv` / Python 3.12+ and Node.js v22+ npm/Vite), with cross-platform scripts and Makefile targets.
- **Consequences**: Tests and quality gates run seamlessly on Windows local shell, Linux containers, and GitHub Actions CI.
