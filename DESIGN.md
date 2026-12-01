# RepoGPT design system

RepoGPT's look comes from what it produces: citations, file paths, dependency graphs, diffs and
metrics. The interface stays quiet so that output reads first. Product context and users are in
[PRODUCT.md](PRODUCT.md).

## Surfaces

| Surface | Mode | What it is for |
|---|---|---|
| Landing page (`features/landing`) | Persuade | Show real product output (cited answer, import graph, review finding, benchmark question) so a visitor understands RepoGPT without reading feature lists. |
| App (`/app/**`) and auth | Operate | Get work done quickly: scannable, consistent, no decoration. |

## Colour

Single light theme. Cool graphite neutrals and one accent, the ultramarine of the logo. The
accent is the *pointer*: it marks what acts or points somewhere (primary buttons, links, citation
chips, the selected tab or page, focus). Everything else stays neutral.

Pages use Tailwind's `zinc-*` and `emerald-*` class names; `index.css` redefines both scales, so
`zinc` is the graphite neutral and `emerald` is the ultramarine accent. Change the look there, not
in pages.

| Role | Value | Use |
|---|---|---|
| Accent | `emerald-700` = `#3532d8` (`--accent`), hover `emerald-800` `#2b28b0` | Filled actions, links, citation chips, selected nav (`bg-emerald-50` `#eeeeff`), focus ring, caret. |
| Text | `zinc-950` `#141826` headings, `zinc-600` `#4a5163` body, `zinc-500` `#626979` minimum for secondary text | `zinc-400` is for decoration only (dividers, chevrons), never text. |
| Surfaces | page `bg-zinc-50` `#f5f6f9`, panels `bg-white` | Borders `zinc-200` `#dde0e8`. |
| Status | Tailwind `green` (ok, ready, added lines, improved), `amber` (warning), `red` (error, critical) | Never use the accent for "ok": a ready badge is green, not ultramarine. Severity colours are in `index.css` (`--severity-*`). |
| Data | categorical colours in data views only | File-map folder groups (sky, teal, violet, amber), language bars, symbol kinds. Import arrows are graphite `#8a91a2`, function calls accent, import loops red. |

No gradients, tinted glows, or a second accent in UI chrome.

## Type

- **Instrument Sans** for all UI text (weights 400–700). It is narrow, so `index.css` softens `tracking-tight` (-0.012em) and opens body text slightly (0.006em).
- **JetBrains Mono** only for code, file paths, symbols, identifiers, commit SHAs, citation tags (`S1`), and numbers in tables, at normal letter spacing. Never for labels, headings, inputs or buttons. Monospace is not a way to look "technical".
- Sentence case for every heading, label, tab and button ("Add repository", "Start review"). Keep acronyms and product names (GitHub, LLM, ZIP, RepoGPT).
- No uppercase or letter-spaced labels, no eyebrows above headings, and no coloured phrase inside a headline.
- Minimum size 11 px (`text-[11px]`). Body text in the app is `text-sm` or `text-xs`.
- Page title: `text-2xl font-bold tracking-tight text-zinc-950`, then one line of `text-sm text-zinc-600` that says what the page does in plain words. No icon before the title.

## Components

- **Citations:** a small mono chip `S1` (`border-emerald-200 bg-emerald-50 text-emerald-800`), with the matching source row listing `path:lines` and the symbol. Hover or focus on the chip highlights its source.
- **Code and diff panels:** white panel, `bg-zinc-50` caption bar holding the file path in mono, line numbers in zinc-500, additions tinted `bg-green-50`.
- **Measurements:** `StatList` (a ruled list: plain label and note on the left, number on the right). No grid of big-number cards with icons.
- **AI-written text:** render markdown inside the `.markdown` class (`index.css`); the typography plugin is not installed, so `prose` classes do nothing. `linkCitations` turns `[S1]` into citation chips.
- **Phones:** Chat and Files show one pane at a time.
- **Findings:** severity badge (solid for critical), category, line range, then a plain-language title and explanation. Use a full border or a tint, never a coloured bar down one side.
- **Dialogs:** `DialogOverlay` (focus trap, Escape, focus return). Backdrop `bg-zinc-950/40` with no blur. Panel `rounded-xl border border-zinc-200 bg-white shadow-overlay`.
- **Elevation:** one shadow for floating things (`shadow-overlay` utility in `index.css`). Panels in the page use a border and `shadow-xs` at most.
- **Lists of choices:** divided rows (`divide-y`) instead of a stack of bordered cards; never nest cards.
- **Status:** a dot plus a short label ("All services ready"), or a spinner icon for running work. No pulsing text.
- **Icons:** lucide-react, one stroke weight. Icons label actions and data types, not headings. No sparkle icons.

## Motion

- At most one entrance per view, easing out from an already-visible state. Content is never hidden until scrolled into view.
- Use the tokens in `index.css`: `animate-fade-in`, `animate-pop-in` (dialogs; `DialogOverlay` applies it), `animate-in-right` / `animate-in-left` (panels, from their own edge). Reduced motion turns movement into a fade. `animate-in`, `zoom-in-95` and `slide-in-from-*` need a plugin that is not installed.
- Clicking a citation chip tints its source row for a moment.
- Hover changes colour, not position: no lifting cards or scaling.
- `MotionConfig reducedMotion="user"` and the reduced-motion rule in `index.css` apply everywhere.

## Copy

- Say what the user gets, then how: "Every answer names the file and line range it came from", not "Agentic RRF retrieval".
- Tool names (tree-sitter, BM25, LangGraph) go on a secondary line in `text-zinc-500`, if anywhere.
- Never show spec section numbers (§), milestones or internal phase labels in the UI.
- Example content must be true: the landing page cites real lines in `eval/fixtures/sample-repo`, and its numbers come from real computations or dataset sizes.
- Write for a fresher who has never heard of retrieval or RAG. Use the plain word in the UI and keep the technical term only as a secondary label or tooltip (it still matters for the project report). Shared labels for search methods, question types and timing steps live in `frontend/src/components/plainLanguage.ts`; reuse them instead of writing new ones.
- Never show a placeholder number when data is missing or failed to load; show "—" and say why.

### Glossary

| Say this | Not this (technical term, secondary only) |
|---|---|
| Import / reading the code | ingestion, indexing |
| Code snippet, searchable piece | chunk |
| Function or class | symbol, AST symbol |
| Exact words · Similar meaning · Words + meaning · double-checked | BM25 · vector · hybrid (RRF) · rerank |
| Automatic search | router, auto strategy |
| Question type | intent |
| Importance | PageRank |
| Used by · Uses | fan-in · fan-out |
| Import loop | cycle |
| File map | dependency graph |
| Files | explorer |
| Hidden secrets | redaction |
| Issue | finding |
| Time taken, usual time, slowest 5% | latency, p50, p95 |
| Test questions, test set, test run | benchmark, evaluation run |
| Right file in top 5 · How high it ranks · Order of results | Hit@5 · MRR · nDCG |
| Confidence error, "is the confidence honest?" | ECE, Brier, calibration |
| AI model, AI tokens | LLM, tokens (alone) |
| GitHub access token | PAT |

## Development notes

- In the Docker dev stack, Vite polls for file changes (`VITE_USE_POLLING`) and proxies `/api` to the `api` container (`VITE_API_PROXY_TARGET`). Without these, edits don't appear and API calls fail.
- Run the detector on the live page before shipping UI changes: `impeccable detect --json http://127.0.0.1:5173/ --viewport 1440x900` (and `390x844`).
