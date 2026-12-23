# RepoGPT — User & Developer Guide

This guide provides a task-oriented walkthrough for developers, educators, and software teams using **RepoGPT** for codebase understanding, architecture onboarding, and automated pull-request code reviews.

---

## 1. Getting Started & Dashboard

### 1.1 Authentication & Account Management
1. Navigate to `http://localhost:5173` (or your deployed domain).
2. Register an account, or sign in as the administrator. The administrator's email and password are `ADMIN_EMAIL` and `ADMIN_PASSWORD` in the server's `.env` file.
3. For private GitHub repositories, save a GitHub personal access token in **Settings > GitHub**.
4. **Forgot your password?** The link on the sign-in page sends an email with a link that works once, for one hour. If the server has no email account, ask the administrator to set a temporary password for you.

---

## 2. Ingesting a Repository

RepoGPT processes codebases from public or private Git repositories or direct ZIP archive uploads.

### Step 1: Add the repository
1. On the **Repositories** page, click **Add repository**.
2. Choose the source:
   - **GitHub**: the address of the repository (for example `https://github.com/psf/requests`), and a branch or tag if you want another than the default.
   - **ZIP file**: a `.zip` archive of the project.
3. Start the import.

### Step 2: Watch the progress
The window shows four steps: getting the files, reading the code, making it searchable, and writing the overview. You can close it; the import goes on, and the card on the Repositories page shows when it is ready. Passwords and keys that RepoGPT recognises are hidden before anything is stored for search.

If an import fails, the card says why and offers **Try again**.

RepoGPT reads functions, classes and imports in Python, TypeScript, JavaScript, Java, Go, C, C++, C#, PHP, Ruby and Rust. Other text files can be searched too, but without this detail.

### Step 3: Keep it up to date
In **Repository settings**:
- **Sync now** fetches the latest commit of a GitHub repository and reads only what changed.
- **Sync by itself after every push** needs a webhook in GitHub. The page shows the address and the events to choose; the secret is `GITHUB_WEBHOOK_SECRET` on the server.
- **What the last sync changed** lists new, removed and changed files, functions, and functions with a new signature.
- **Read again from the start** builds everything again. Use it after changing the ignored files.

---

## 3. Codebase Onboarding & Overview

Navigate to **Overview** to understand an unfamiliar repository in minutes:
- **Tech Stack Chips**: Automatically detected languages, frameworks, databases, and build systems.
- **Entry Points Table**: Primary application bootstrap files (e.g., `app/main.py`, `src/index.tsx`) with their architectural roles.
- **Key Modules & Reading Order**: Recommended step-by-step reading order for new contributors.
- **Suggested Questions**: Click any suggested question to immediately open a grounded chat.

---

## 4. Interactive Agentic Chat & Q&A

RepoGPT answers natural-language engineering questions with verifiable code citations.

### 4.1 Asking Questions
Ask complex questions about control flow and architecture:
- *"Where is JWT token validation implemented, and how are expired tokens handled?"*
- *"Trace the lifecycle of an incoming review request from HTTP router to MongoDB."*
- *"Does this repository use connection pooling for database operations?"*

### 4.2 Choosing Where to Look
- **Choose files** below the question limits the next answers to these files or folders.
- **Ask several repositories** starts a chat that also searches up to four more of your repositories.
- The list at the top of the chat sets the search method. "Automatic search" is right for most questions.

### 4.3 Sharing and Feedback
- **Share** creates a link with which anyone can read the chat without signing in, also new answers. Answers can quote code, so only editors and owners of the repository can create it. **Turn off link** ends it at once.
- **Export chat** saves the chat as a Markdown file.
- **Thumbs down** asks what was wrong. If you name the files with the right answer, your question becomes part of the repository's search test.

### 4.4 Citations & Deep Linking
- Every factual claim is backed by inline citation tags (e.g. `[S1]`, `[S2]`).
- Clicking a citation opens the exact file in the code viewer, automatically scrolling and highlighting the referenced line range.
- The **Evidence Panel** displays the raw retrieved snippets, strategy used, and similarity scores.
- The **Confidence Badge** reports calibrated certainty (High, Medium, Low) with an explanation breakdown.

---

## 5. Visual Code Explorer & Dependency Graph

### 5.1 Code Explorer
- **Hierarchical Tree**: Browse directories and files with file size and line counts.
- **Symbol Outline**: Fast-jump to classes, methods, and functions parsed by tree-sitter.
- **What breaks if this changes?** Lists the files that use this file, directly or through others, and marks tests. Files that are loaded by name at run time cannot be found this way.
- **Redaction Shield**: Sensitive secrets (API keys, private keys, database passwords) are automatically obfuscated with a placeholder that names the kind of secret.

### 5.2 Interactive Dependency Graph
- **Hierarchical Layout**: Rendered via `@xyflow/react` and `elkjs` layout engine.
- **Folders**: Shows folders instead of single files.
- **Connections**: Click a file to see what it uses and what uses it.
- **Cycle & Centrality Analysis**: Highlights circular dependency loops and ranks architectural hubs.

---

## 6. Context-Aware Pull Request Review (Phase 2)

RepoGPT delivers human-centric code reviews that examine changes in the context of the whole repository.

### 6.1 Creating a Review
1. Navigate to **Reviews** inside your repository.
2. Trigger a review using one of two methods:
   - **GitHub Pull Request URL**: Enter the URL of any open PR (e.g., `https://github.com/org/repo/pull/42`).
   - **Upload Diff / Patch**: Choose a unified `.diff` or `.patch` file.
3. **Automatic reviews**: turn on "Review new pull requests automatically" in **Repository settings** and add the webhook shown there. "Show the result as a check mark on the pull request" adds "no serious problems" or "problems found" to GitHub; it needs a GitHub token of the owner with the permission "commit statuses: write" (or `repo`).

### 6.2 Review Walkthrough & Findings Triage
- **Executive Risk Level**: Rated as `low`, `medium`, `high`, or `critical`.
- **Walkthrough Summary**: High-level explanation of changed behaviors.
- **Anchored Findings**: Static checks (Ruff E9/F/B/S) and semantic findings anchored to exact modified lines.
- **Finding Curation**:
  - Click **Accept** to approve a finding for publishing.
  - Click **Reject** to dismiss false positives.
  - Click **Edit** to adjust title, severity, or notes before publishing.

### 6.3 Publishing to GitHub
1. Click **Publish Review**.
2. RepoGPT publishes only **Accepted** findings as a single GitHub review with line-level comments.
3. **Safety Guarantee**: RepoGPT *never* approves, merges, or pushes code. It only submits informative `COMMENT` reviews for human peer review.
4. Export the entire review report as Markdown or JSON anytime.

---

## 7. Security Check

**Security check** in the menu explains in plain words what to fix before a project goes online: keys in the code, common security holes, and missing good habits.

**Known holes in your packages** looks up the packages from the project's lock files in the public database osv.dev when you press the button. Only package names and versions are sent. For each hole it names the version that fixes it.

---

## 8. Claude Code, Cursor and Scripts

1. In **Settings > Security**, create an access token. It is shown once. It can read and search, and nothing else.
2. Download `repogpt_mcp.py` from the same page. It needs Python 3.9 or newer and no other packages.
3. For Claude Code, run the command shown on the page:
   ```bash
   claude mcp add repogpt -e REPOGPT_URL=https://your-server -e REPOGPT_TOKEN=rgpt_... -- python /path/to/repogpt_mcp.py
   ```

The tool can then list your repositories, search them, read files and overviews, and ask what breaks when a file changes.
