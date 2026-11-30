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

Single light theme. Zinc neutrals, one accent.

| Role | Value | Use |
|---|---|---|
| Accent | emerald-700 `#047857` (`--accent`) | Filled actions, accent text, focus ring, caret, active nav tint (`bg-emerald-50`). Hover: emerald-800. |
| Text | zinc-950 headings, zinc-600 body, zinc-500 minimum for secondary text | zinc-400 is for decoration only (dividers, chevrons), never text. |
| Surfaces | page `bg-zinc-50`, panels `bg-white`, headers of panels `bg-zinc-50` | Borders `zinc-200`. |
| Status | emerald (ok), amber (warning), red (error/critical) | Severity colours in `index.css` (`--severity-*`). |
| Data | categorical colours are allowed in data views only | Graph layer colours, language bars, symbol kinds, router intents. Not for UI chrome. |

Don't use teal, violet or blue as second accents, gradients, or tinted glows.

## Type

- **Inter** for all UI text. Weights 400–700 are loaded; there is no 800, so use `font-bold` (700) as the heaviest weight.
- **JetBrains Mono** only for code, file paths, symbols, identifiers, commit SHAs, citation tags (`S1`), and numbers in tables. Never for labels, headings, inputs or buttons. Monospace is not a way to look "technical".
- Sentence case for every heading, label, tab and button ("Add repository", "Start review"). Keep acronyms and product names (GitHub, LLM, ZIP, RepoGPT).
- No uppercase or letter-spaced labels and no eyebrows above headings.
- Minimum size 11 px (`text-[11px]`). Body text in the app is `text-sm` or `text-xs`.
- Page title: `text-2xl font-bold tracking-tight text-zinc-950`, then one line of `text-sm text-zinc-600` that says what the page does in plain words. No icon before the title.

## Components

- **Citations:** a small mono chip `S1` (`border-emerald-200 bg-emerald-50 text-emerald-800`), with the matching source row listing `path:lines` and the symbol. Hover or focus on the chip highlights its source.
- **Code and diff panels:** white panel, `bg-zinc-50` caption bar holding the file path in mono, line numbers in zinc-500, additions tinted `bg-emerald-50`.
- **Findings:** severity badge (solid for critical), category, line range, then a plain-language title and explanation. Use a full border or a tint, never a coloured bar down one side.
- **Dialogs:** `DialogOverlay` (focus trap, Escape, focus return). Backdrop `bg-zinc-950/40` with no blur. Panel `rounded-xl border border-zinc-200 bg-white shadow-overlay`.
- **Elevation:** one shadow for floating things (`shadow-overlay` utility in `index.css`). Panels in the page use a border and `shadow-xs` at most.
- **Lists of choices:** divided rows (`divide-y`) instead of a stack of bordered cards; never nest cards.
- **Status:** a dot plus a short label ("All services ready"), or a spinner icon for running work. No pulsing text.
- **Icons:** lucide-react, one stroke weight. Icons label actions and data types, not headings. No sparkle icons.

## Motion

- At most one entrance per view, easing out from an already-visible state. Content is never hidden until scrolled into view.
- Hover changes colour, not position: no lifting cards or scaling.
- `MotionConfig reducedMotion="user"` and the reduced-motion rule in `index.css` apply everywhere.

## Copy

- Say what the user gets, then how: "Every answer names the file and line range it came from", not "Agentic RRF retrieval".
- Tool names (tree-sitter, BM25, LangGraph) go on a secondary line in `text-zinc-500`, if anywhere.
- Never show spec section numbers (§), milestones or internal phase labels in the UI.
- Example content must be true: the landing page cites real lines in `eval/fixtures/sample-repo`, and its numbers come from real computations or dataset sizes.

## Development notes

- In the Docker dev stack, Vite polls for file changes (`VITE_USE_POLLING`) and proxies `/api` to the `api` container (`VITE_API_PROXY_TARGET`). Without these, edits don't appear and API calls fail.
- Run the detector on the live page before shipping UI changes: `impeccable detect --json http://127.0.0.1:5173/ --viewport 1440x900` (and `390x844`).
