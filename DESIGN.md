---
name: RepoGPT
description: Codebase understanding with cited answers, printed in ink on newsprint.
colors:
  ultramarine: "#2b2bff"
  ultramarine-deep: "#1f1fd1"
  ultramarine-wash: "#eeeeff"
  ink: "#0a0a0a"
  ink-soft: "#171715"
  shell-hover: "#262623"
  graphite: "#4b4b46"
  muted: "#63635c"
  pencil: "#94948c"
  rule-strong: "#bdbdb4"
  rule: "#d9d9d1"
  panel: "#f1f1ec"
  newsprint: "#fafaf7"
  paper-white: "#ffffff"
  success: "#16a34a"
  warning: "#d97706"
  danger: "#dc2626"
typography:
  display:
    fontFamily: "Hanken Grotesk, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif"
    fontSize: "32px"
    fontWeight: 600
    lineHeight: 1
    letterSpacing: "-0.01em"
  headline:
    fontFamily: "Hanken Grotesk, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.333
    letterSpacing: "-0.025em"
  numeral:
    fontFamily: "Hanken Grotesk, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1
    letterSpacing: "0"
    fontFeature: "tnum"
  title:
    fontFamily: "Hanken Grotesk, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.5
  body:
    fontFamily: "Hanken Grotesk, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "tnum"
  label:
    fontFamily: "Hanken Grotesk, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.333
  mono:
    fontFamily: "JetBrains Mono, monospace"
    fontSize: "11px"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "0"
rounded:
  square: "2px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  2xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.ultramarine}"
    textColor: "{colors.paper-white}"
    rounded: "{rounded.square}"
    padding: "8px 16px"
  button-primary-hover:
    backgroundColor: "{colors.ultramarine-deep}"
  button-primary-disabled:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.muted}"
  button-ink-outline:
    backgroundColor: "{colors.paper-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.square}"
    padding: "4px 12px"
  button-ink-outline-hover:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper-white}"
  button-secondary:
    backgroundColor: "{colors.paper-white}"
    textColor: "{colors.graphite}"
    rounded: "{rounded.square}"
    padding: "6px 12px"
  input:
    backgroundColor: "{colors.paper-white}"
    textColor: "{colors.ink-soft}"
    rounded: "{rounded.square}"
    padding: "6px 12px"
  nav-rail:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.rule-strong}"
    width: "224px"
  nav-rail-item-active:
    backgroundColor: "{colors.paper-white}"
    textColor: "{colors.ink}"
  tab:
    backgroundColor: "{colors.paper-white}"
    textColor: "{colors.ink}"
    padding: "10px 14px"
  tab-active:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper-white}"
  citation-key:
    backgroundColor: "{colors.ultramarine}"
    textColor: "{colors.paper-white}"
    typography: "{typography.mono}"
    padding: "2px 6px"
  specimen-strip:
    backgroundColor: "{colors.newsprint}"
    textColor: "{colors.ink}"
    typography: "{typography.display}"
    padding: "12px 24px"
  stat-row:
    backgroundColor: "{colors.paper-white}"
    textColor: "{colors.ink}"
    padding: "12px 16px"
---

# Design System: RepoGPT

RepoGPT's look comes from what it measures and cites: relevance, importance, size, file paths and
line ranges. Product context and users are in [PRODUCT.md](PRODUCT.md). Every value below comes
from `frontend/src/styles/index.css`; change the look there, not in pages.

## Overview

**Creative North Star: "The Ink Specimen"**

The interface is a specimen sheet printed on newsprint: rich black ink, one typeface, square
corners, 1px rules, and one synthetic ultramarine that marks what acts or points somewhere. Large
tabular numerals carry the counts; halftone dot screens carry the facts RepoGPT measures, so a relevance score or a file's importance is read as ink density
with an exact readout beside it.

The app is dense but legible, built for a developer working beside an IDE and for an evaluator
watching on a projector. Panels sit on rules, not shadows. Data reads by order, label and ink
weight rather than by hue, so the one accent stays meaningful. The landing page lives in the same
world, with a black header and 2px ink rules between sections.

The world refuses the soft, rounded-card SaaS dashboard and the green-on-black terminal costume.

**Key Characteristics:**
- Newsprint ground, black shell, one ultramarine accent; green, amber and red only for status.
- One typeface, Hanken Grotesk, for every word and number; JetBrains Mono only for code.
- Square corners everywhere (2px), including dots, pills and avatars.
- Halftone bars with numeric readouts for every relative measure.
- Flat panels on 1px rules; one shadow, for things that float.

## Colors

Newsprint-to-ink neutrals with a single synthetic ultramarine. Pages use Tailwind's `zinc-*` and
`emerald-*` class names; `index.css` redefines both scales, so `zinc` is the newsprint-to-ink ramp
and `emerald` is the ultramarine.

### Primary
- **Synthetic Ultramarine** (`ultramarine`, `emerald-700`, `--accent`): filled primary actions,
  links, cited source keys and citation chips, text selection, caret and the focus outline. It
  marks the pointer and nothing else.
- **Deep Ultramarine** (`ultramarine-deep`, `emerald-800`, `--accent-hover`): hover on filled
  actions.
- **Ultramarine Wash** (`ultramarine-wash`, `emerald-50`): the quiet background of an inline
  reference chip beside the composer. Never a selected-nav fill.

### Neutral
- **Rich Black Ink** (`ink`, `zinc-950`, `--text-main`): headings, page titles, numerals, the
  rail and landing header, the current tab and the 2px rules.
- **Soft Ink** (`ink-soft`, `zinc-900`): default app text.
- **Shell Hover** (`shell-hover`, `zinc-800`): hover fill and dividers inside the black rail.
- **Graphite** (`graphite`, `zinc-600`): secondary text, one-line page descriptions, captions.
- **Muted** (`muted`, `zinc-500`, `--text-muted`): the lightest colour allowed for text.
- **Pencil** (`pencil`, `zinc-400`): decoration only (chevrons, idle rail icons, arrowheads).
  Never text.
- **Strong Rule** (`rule-strong`, `zinc-300`, `--border-default`): the default border colour and
  the halftone track's dots.
- **Rule** (`rule`, `zinc-200`, `--border-subtle`): hairlines between panels and rows.
- **Panel** (`panel`, `zinc-100`, `--bg-panel`): caption bars, code panels, hover fills.
- **Newsprint** (`newsprint`, `zinc-50`, `--bg-surface`): the page ground and the specimen strip.
- **Paper White** (`paper-white`): the top bar, tab row, list rows and panels set on newsprint.

### Status
- **Success / Warning / Danger** (`success`, `warning`, `danger`, plus `--info` and the
  `--severity-*` set in `index.css`): service state, ready badges, added and removed lines, issue
  severity. Tailwind's `green`, `amber` and `red` utilities serve the same roles.

### Named Rules
**The One Ink, One Pointer Rule.** Everything is ink on newsprint except what acts or points
somewhere, which is ultramarine. A ready badge is green, never ultramarine; a folder group is an
ink weight, never a hue.

**The Ink Ramp Rule.** Categorical data (language shares, folder groups) is drawn in ink weights
by rank: `zinc-950`, `700`, `500`, `400`, `300`, `200` (as `var(--color-zinc-…)`), with labels carrying
identity. Solid, light and dashed borders separate groups when there are more than the ramp holds.

**The No Wash Rule.** No gradients, tinted glows or second accent in UI chrome.

### Dark
A toggle (sun/moon, in the app header, the landing header and the sign-in pages) switches
`data-theme` on `<html>` between `light` and `dark`. The first visit follows the system setting; the
choice is saved in `localStorage` (`repogpt-theme`). `public/theme-init.js` applies it before first
paint so dark never flashes white. Dark is the same world printed in negative: `index.css` flips the
values behind the `zinc`, `emerald`, `white` and status class names, so pages need no `dark:`
classes. Never hard-code a hex in a component: use `var(--color-…)` (SVG attributes accept it).
The black shell (desktop rail, landing header) stays black in both themes via `.keep-light`.

## Typography

**UI Font:** Hanken Grotesk (with the system sans stack), weights 400 to 700, for everything
**Mono Font:** JetBrains Mono, weights 400 and 500, for code only

**Character:** One calm grotesk does all the work, from page titles to labels; hierarchy comes
from size and weight, not from a second display face.

### Hierarchy
- **Display** (600, 32px, line-height 1): the repository name in the specimen strip and the big
  numbers on the Overview. Landing section heads are 30 to 36px.
- **Headline** (700, 24px, `tracking-tight`): every page title. The landing hero `h1` scales up
  to about 58px.
- **Numeral** (600, 20 to 24px, line-height 1, tabular): readouts beside halftone bars, counts in
  specimen rows, the right column of `StatList`.
- **Title** (Hanken Grotesk 600, 16px): section and empty-state headings inside a page.
- **Body** (Hanken Grotesk 400, 14px, line-height 1.5, tabular numbers on): app text, at `text-sm`
  or `text-xs`.
- **Label** (Hanken Grotesk 500, 12 to 13px): buttons, tabs (13px), captions; rail items are 14px.
- **Mono** (JetBrains Mono 400, 11 to 12px, zero tracking): code, file paths with line ranges,
  symbols, commit SHAs, citation keys (`S1`), keyboard hints.

### Named Rules
**The One Face Rule.** Hanken Grotesk is the only typeface for words and numbers. No display or
decorative face; JetBrains Mono appears only for code, paths, symbols and citation keys.

**The Honest Mono Rule.** Monospace marks code-like content (paths, symbols, identifiers, keys),
never labels, headings, inputs or buttons. It is not a way to look technical.

**The Sentence Case Rule.** Every heading, label, tab and button is sentence case ("Add
repository", "Start review"), keeping acronyms and product names (GitHub, LLM, ZIP, RepoGPT). No
uppercase or letter-spaced labels, no eyebrows above headings, no coloured phrase inside a
headline. Minimum text size is 11px. A page title is followed by one plain line in graphite that
says what the page does; no icon before the title.

## Layout

- **App shell:** a black rail (224px) on the left from 768px up, holding the logo and wordmark,
  primary navigation and the signed-in user. A white top bar (64px) holds the breadcrumb, the
  search trigger (Ctrl K) and service status (from 1024px). Below 768px the rail becomes a
  drop-down menu under the top bar.
- **Repository pages:** a tab row on white sits on a 2px ink rule. Under it, from 768px, the
  specimen strip: the repository name at display size, its real counts (files, lines, functions
  and classes) in a graphite caption, and a right-aligned slot (`#strip-actions`) where a page
  portals its actions (Chat puts Export chat there). The Overview omits the strip because it
  leads with the same facts.
- **Workbench pages** (Chat, Files, File map) fill the window and scroll their own panes. Chat:
  conversations (224px, 288px from 1280px), answer, sources (384px). Below 1280px the sources pane
  floats in from the right edge; on phones Chat and Files show one pane at a time.
- **Document pages** scroll normally with 16 / 24 / 32px padding at phone / 640px / 768px.
- **Rhythm:** a 4px base. Rows pad 12px by 16px; the strip pads 12px by 24px; groups of controls
  sit 8px apart.

## Elevation & Depth

Flat by default. Panels, rows and cards sit on 1px rules and tonal steps (newsprint, white,
panel); Tailwind's `shadow-xs` and `shadow-sm` are redefined to nothing, so a leftover utility
cannot lift a panel. Depth is spent only on things that float above the page.

### Shadow Vocabulary
- **Overlay** (`box-shadow: 0 18px 40px -18px rgb(10 10 10 / 0.35), 0 2px 6px rgb(10 10 10 / 0.06)`,
  the `shadow-overlay` utility): dialogs, the command palette, confirm boxes, and the Chat sources
  pane while it floats below 1280px. Dialog backdrops are ink at 40% with no blur.

### Named Rules
**The Rules Not Shadows Rule.** A panel in the page is separated by a rule or a tonal step, never a
shadow. If it does not float, it does not lift.

## Shapes

Square world. Every `rounded-*` utility from `xs` to `2xl` resolves to 2px, and `rounded-full` is
overridden to 2px as well, so status dots read as single pixels and avatars are squares. Borders
are 1px rules; structure that matters (the tab row, the repository list, landing section breaks)
gets a 2px ink rule. Folder groups in the file map use solid, light or dashed borders, never
fills of different hues.

### Named Rules
**The Square Pixel Rule.** No pills, no circles, no soft cards. If a shape needs to read as a dot,
it is a 2px-cornered square.

## Components

### Buttons
Blunt and printed: flat fills, no lift.
- **Shape:** square (2px).
- **Primary:** ultramarine fill, white label, 8px by 16px at 14px (6px by 12px at 12px in dense
  panes). Send in Chat, Add repository, Back to repositories.
- **Hover / Focus:** hover deepens to Deep Ultramarine over 150ms; focus is a 2px ultramarine
  outline offset 2px (global `:focus-visible`).
- **Disabled primary:** never a washed-out accent. It becomes an ink-outlined panel: panel fill,
  muted text, 1px inset Strong Rule, full opacity (global rule in `index.css`).
- **Ink outline:** 1px ink border, ink label, fills ink with white text on hover. Row actions such
  as Open on the repository list.
- **Secondary:** white with a 1px rule border and graphite label; hover turns the label ink and the
  fill panel.
- **Icon buttons:** muted icon, ink on hover with a panel fill; inside the rail, pencil to white on
  Shell Hover.

### Citations and sources
- **Inline citation key:** a solid ultramarine mono chip (`S1`) inside the answer text, 11px
  semibold; hover deepens it. It matches a numbered source.
- **Source list:** cited sources first, then sources that were found but not cited. A cited key is
  a solid ultramarine block; an uncited key is outlined in Strong Rule with graphite text. Each
  source shows `path:start-end` in mono, an Open file link in ultramarine, the relevance halftone
  bar and readout, the containing function or class, and a short snippet.

### Halftone measure (signature)
Relevance, importance and size are printed as dot density. The track is a sparse screen of Strong
Rule dots (0.75px dots on a 4px grid); the fill is a dense screen in the current ink colour (1.6px
dots on a 4px grid) whose width is the value (`--value`, 0 to 1). Every bar sits beside an exact
readout in the numeral style (for example `82%`), and the bar itself is hidden from screen readers
in favour of that readout. Chat relevance is relative to the best match in the same answer;
file-map importance is relative to the most important file; repository size is relative to the
largest repository.

### Specimen rows (repository list)
A ruled list between 2px ink rules, rows divided by Strong Rule hairlines on white. Each row: the
repository name at 24px, real counts in large numerals, a size halftone bar, status, and
row actions on the right.

### Measurements (`StatList`)
A ruled two-column list: plain label, an optional one-line note and an optional technical term on
the left, the number in the numeral style on the right. No grid of big-number cards with icons.

### Inputs / Fields
- **Style:** white or newsprint fill, 1px rule border, square, 12px text. The Chat composer sits on
  newsprint and turns white while focused.
- **Focus:** the global 2px ultramarine outline; the caret is ultramarine.
- **Error / Disabled:** error text in danger red under the field; disabled fields keep their
  layout and drop to muted text.

### Navigation
- **Rail:** black. Items are 14px medium in Strong Rule grey with pencil icons; hover fills Shell
  Hover with white text. The current item is a white block with ink text and icon.
- **Repository tabs:** 13px medium with 14px icons on white. The current tab is filled ink with
  white text and icon, sitting on the 2px ink rule; hover fills panel.
- **Breadcrumb:** 12px, muted link, pencil chevron, ink current name.
- **Mobile:** the rail collapses into a menu button and drop-down list.

### Logo and wordmark
The glass cube mark (`/logo-mark-64.png`, shown at 32px) and the wordmark "RepoGPT" set in Hanken
Grotesk bold stay as they are.

### Dialogs and floating panels
`DialogOverlay` handles focus trap, Escape and focus return. Panel: white, 1px rule, square,
overlay shadow; backdrop ink at 40% with no blur.

### Data views
- **Overview language bar:** one bar split by share, drawn in the Ink Ramp, labelled by name and
  percentage.
- **File map:** folder groups as ink weights (solid ink border on white for core code, mid-grey
  border on panel for app layers, dashed ink for data, dashed pencil for external). Import arrows
  in pencil grey, function calls in the accent, import loops in danger red. Node importance is a
  small halftone bar.
- **Findings:** severity badge (solid for critical), category, line range, then a plain-language
  title and explanation. Use a full border or a tint, never a coloured bar down one side.
- **Code and diff panels:** white panel, panel-coloured caption bar with the path in mono, line
  numbers in muted, additions tinted green.

### Other patterns
- **AI-written text:** render markdown inside the `.markdown` class; the typography plugin is not
  installed, so `prose` classes do nothing. `linkCitations` turns `[S1]` into citation keys.
- **Lists of choices:** divided rows instead of a stack of bordered cards; never nest cards.
- **Status:** a square dot plus a short label ("All services ready"), or a spinner for running
  work. No pulsing text.
- **Icons:** lucide-react at one stroke weight, 14 to 16px. Icons label actions and data types, not
  headings. No sparkle icons.

### Motion
State changes are quick colour changes (150ms), never movement. Entrances are reserved for things
that arrive: dialogs pop in (`animate-pop-in`, 200ms, `cubic-bezier(0.16, 1, 0.3, 1)`, 8px rise and
3% scale), overlays fade (`animate-fade-in`, 150ms ease-out), and side panels slide from their own
edge (`animate-in-right` / `animate-in-left`, 220ms, 24px). Keyframes only describe the start, so
content is complete if animation never runs. Reduced motion sets `--motion-shift` to 0 (fade
only), makes transitions instant, and stops pulse and bounce loops; spinners keep turning.
`animate-in`, `zoom-in-95` and `slide-in-from-*` need a plugin that is not installed.

The landing page (a Persuade surface) has more motion than the app, all through `motion/react` with
the same `cubic-bezier(0.16, 1, 0.3, 1)` ease:
- **Load:** the hero assembles once in reading order (`Rise`): headline, text, buttons and the
  stack line 80ms apart, then the example answer at 300ms.
- **Scroll:** section intros, each feature row, the closing block and the facts list rise 28px into
  place the first time they are 20% visible (`Reveal`, `once: true`); the four steps arrive 120ms
  apart.
- **Signature:** when the import graph is 40% visible its arrows draw in, then the files appear
  from least to most important, ending on `config.py` with one ultramarine pulse.
- The app keeps its rule: no scroll-triggered entrances inside working screens.

**Page changes** fade in (`RouteFade`: opacity and a 6px rise, 320ms, `cubic-bezier(0.33, 1, 0.68, 1)`;
fade only under reduced motion): landing, sign-in and sign-up into each other, and inside the app
only the page area, never the rail. Opening another chat on the same page does not fade. The
mobile menu opens and closes by height and opacity (200ms). The route spinner appears only after
200ms, and switching theme cross-fades the page (View Transitions, 220ms).

## Do's and Don'ts

### Do:
- **Do** take colours from the redefined `zinc-*` and `emerald-*` scales or the `:root` variables in `index.css`; ultramarine `#2b2bff` is the only accent.
- **Do** pair every halftone bar with an exact numeric readout in the numeral style.
- **Do** keep every corner square (2px), including dots, avatars and badges.
- **Do** separate panels with 1px rules and tonal steps, and use the 2px ink rule for structural breaks.
- **Do** use `shadow-overlay` for anything that floats, and nothing else.
- **Do** show "—" and say why when a number is missing or failed to load.
- **Do** keep hover to colour changes; movement is only for things that arrive.

### Don't:
- **Don't** add a second typeface; size and weight carry hierarchy.
- **Don't** use the accent for "ok", for categories, or as a selected-nav fill; the current item is ink or white.
- **Don't** colour data categories by hue; use the Ink Ramp and labels.
- **Don't** use pencil grey (`#94948c`) or anything lighter for text.
- **Don't** use rounded cards, pills, gradients, tinted glows, blur backdrops or a second accent.
- **Don't** use monospace to look technical, uppercase or letter-spaced labels, or eyebrows above headings.
- **Don't** put a coloured bar down one side of a card or finding.
- **Don't** restyle the wordmark or the glass cube logo.

## Copy

- Say what the user gets, then how: "Every answer names the file and line range it came from", not "Agentic RRF retrieval".
- Tool names (tree-sitter, BM25, LangGraph) go on a secondary line in muted text, if anywhere.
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
- The `.rounded`/`.rounded-full`, focus and disabled-primary rules in `index.css` sit outside any `@layer`, so they beat every Tailwind utility regardless of specificity. That is how the square corners hold; any other unlayered rule there wins over utilities in the same way.
