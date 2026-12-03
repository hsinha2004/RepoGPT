import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { SlideLink } from "../../components/layout/SlideLink";
import { ThemeToggle } from "../../components/ui/ThemeToggle";
import { ArrowRight, Play, X } from "lucide-react";
import { AnimatePresence, motion, useInView, useReducedMotion, useScroll, useTransform } from "motion/react";
import { DialogOverlay } from "../../components/ui/DialogOverlay";

/*
 * Everything shown on this page is taken from the TaskFlow sample repository
 * (eval/fixtures/sample-repo) and the evaluation suite that ships with RepoGPT:
 * - citations point at the real lines in backend/app/auth/security.py and config.py;
 * - PageRank values are what RepoGPT's graph view reports for these files after ingesting
 *   TaskFlow (backend/app/services/graph/analyzer.py, damping 0.85, all 37 files);
 * - the diff is eval/patches/patch_02_auth_bypass.patch and the finding is its expected
 *   result from eval/patches/expected.yaml;
 * - the benchmark question is q01 of eval/benchmarks/sample_repo.yaml.
 */

type GraphNode = {
  id: string;
  label: string;
  x: number;
  y: number;
  pagerank: number;
  labelAbove?: boolean;
  orphan?: boolean;
};

const EASE = [0.16, 1, 0.3, 1] as const;

/** Hero entrance: one sequence on load, in reading order. */
const Rise: React.FC<{ delay?: number; className?: string; children: React.ReactNode }> = ({ delay = 0, className, children }) => (
  <motion.div
    className={className}
    initial={{ opacity: 0, y: 18 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.7, ease: EASE, delay }}
  >
    {children}
  </motion.div>
);

/** Rises into place once, the first time it scrolls into view. */
const Reveal: React.FC<{ delay?: number; className?: string; children: React.ReactNode }> = ({ delay = 0, className, children }) => (
  <motion.div
    className={className}
    initial={{ opacity: 0, y: 28 }}
    whileInView={{ opacity: 1, y: 0 }}
    viewport={{ once: true, amount: 0.2 }}
    transition={{ duration: 0.7, ease: EASE, delay }}
  >
    {children}
  </motion.div>
);

/** The hero proof card: rises in on load, then lags the page slightly as the hero scrolls away. */
const HeroCard: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end start"] });
  const y = useTransform(scrollYProgress, [0, 1], [0, 90]);
  const scale = useTransform(scrollYProgress, [0, 1], [1, 0.96]);
  return (
    <motion.div ref={ref} style={{ y, scale }}>
      <motion.div
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.8, ease: EASE, delay: 0.3 }}
      >
        {children}
      </motion.div>
    </motion.div>
  );
};

const GRAPH_NODES: GraphNode[] = [
  { id: "main", label: "main.py", x: 50, y: 170, pagerank: 0.018 },
  { id: "auth/routes", label: "auth/routes.py", x: 190, y: 80, pagerank: 0.023, labelAbove: true },
  { id: "tasks/routes", label: "tasks/routes.py", x: 190, y: 260, pagerank: 0.023 },
  { id: "models", label: "models.py", x: 340, y: 34, pagerank: 0.029, labelAbove: true },
  { id: "auth/dependencies", label: "auth/dependencies.py", x: 340, y: 140, pagerank: 0.022 },
  { id: "tasks/service", label: "tasks/service.py", x: 340, y: 300, pagerank: 0.037 },
  { id: "auth/security", label: "auth/security.py", x: 490, y: 90, pagerank: 0.049, labelAbove: true },
  { id: "db", label: "db.py", x: 490, y: 210, pagerank: 0.043 },
  { id: "tasks/repository", label: "tasks/repository.py", x: 490, y: 300, pagerank: 0.054 },
  { id: "config", label: "config.py", x: 630, y: 150, pagerank: 0.097 },
  { id: "notifications/email", label: "notifications/email.py", x: 630, y: 280, pagerank: 0.018, orphan: true },
];

const GRAPH_EDGES: [string, string][] = [
  ["main", "auth/routes"],
  ["main", "tasks/routes"],
  ["main", "db"],
  ["auth/routes", "auth/security"],
  ["auth/routes", "db"],
  ["auth/routes", "models"],
  ["tasks/routes", "auth/dependencies"],
  ["tasks/routes", "db"],
  ["tasks/routes", "models"],
  ["tasks/routes", "tasks/service"],
  ["tasks/routes", "tasks/repository"],
  ["auth/dependencies", "auth/security"],
  ["auth/dependencies", "db"],
  ["tasks/service", "tasks/repository"],
  ["auth/security", "config"],
  ["db", "config"],
];

const radius = (pagerank: number) => 6 + pagerank * 160;
const TOP_NODE = "config";

const DependencyGraph: React.FC = () => {
  const byId = Object.fromEntries(GRAPH_NODES.map((n) => [n.id, n]));
  // Drawn when it scrolls into view: arrows first, then files from least to most important.
  const ref = useRef<SVGSVGElement>(null);
  const seen = useInView(ref, { once: true, amount: 0.4 });
  const rankOrder = [...GRAPH_NODES].sort((a, b) => a.pagerank - b.pagerank).map((n) => n.id);
  const edgeTime = GRAPH_EDGES.length * 0.035 + 0.4;
  return (
    <svg
      ref={ref}
      viewBox="0 0 720 340"
      role="img"
      aria-labelledby="graph-title graph-desc"
      className="w-full min-w-[640px] h-auto"
    >
      <title id="graph-title">TaskFlow import graph</title>
      <desc id="graph-desc">
        Eleven backend modules connected by their imports. config.py has the highest PageRank;
        notifications/email.py is imported by nothing.
      </desc>
      <defs>
        <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L8,4 L0,8 z" fill="var(--color-zinc-400)" />
        </marker>
        <marker id="arrow-accent" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L8,4 L0,8 z" fill="var(--color-zinc-950)" />
        </marker>
        {/* Halftone screens: dot size grows with importance (DESIGN.md signature move). */}
        {[1.1, 1.6, 2.1, 2.6].map((dot, i) => (
          <pattern key={i} id={`halftone-${i}`} width="6" height="6" patternUnits="userSpaceOnUse">
            <rect width="6" height="6" fill="var(--color-white)" />
            <circle cx="3" cy="3" r={dot} fill="var(--color-zinc-950)" />
          </pattern>
        ))}
      </defs>

      {GRAPH_EDGES.map(([from, to], i) => {
        const a = byId[from];
        const b = byId[to];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const len = Math.hypot(dx, dy);
        const ra = radius(a.pagerank) + 2;
        const rb = radius(b.pagerank) + 4;
        const accent = to === TOP_NODE;
        return (
          <motion.line
            key={`${from}-${to}`}
            initial={{ pathLength: 0, opacity: 0 }}
            animate={seen ? { pathLength: 1, opacity: 1 } : undefined}
            transition={{ duration: 0.5, ease: EASE, delay: i * 0.035 }}
            x1={a.x + (dx / len) * ra}
            y1={a.y + (dy / len) * ra}
            x2={b.x - (dx / len) * rb}
            y2={b.y - (dy / len) * rb}
            stroke={accent ? "var(--color-zinc-950)" : "var(--color-zinc-300)"}
            strokeWidth={accent ? 1.75 : 1.25}
            markerEnd={accent ? "url(#arrow-accent)" : "url(#arrow)"}
          />
        );
      })}

      {GRAPH_NODES.map((n) => {
        const r = radius(n.pagerank);
        const isTop = n.id === TOP_NODE;
        // Halftone density follows PageRank so the ranking reads before the labels do.
        const strength = Math.max(0, Math.min(1, (n.pagerank - 0.05) / 0.12));
        const delay = edgeTime + rankOrder.indexOf(n.id) * 0.07;
        return (
          <motion.g
            key={n.id}
            style={{ transformBox: "fill-box", transformOrigin: "center" }}
            initial={{ opacity: 0, scale: 0.5 }}
            animate={seen ? { opacity: 1, scale: 1 } : undefined}
            transition={{ duration: 0.45, ease: EASE, delay }}
          >
            {isTop && (
              // One pulse on the most important file once the map is complete.
              <motion.circle
                cx={n.x}
                cy={n.y}
                r={r}
                fill="none"
                stroke="var(--color-emerald-700)"
                strokeWidth={2}
                style={{ transformBox: "fill-box", transformOrigin: "center" }}
                initial={{ scale: 1, opacity: 0 }}
                animate={seen ? { scale: [1, 1.9], opacity: [0.7, 0] } : undefined}
                transition={{ duration: 1.1, ease: "easeOut", delay: delay + 0.35 }}
              />
            )}
            <circle
              cx={n.x}
              cy={n.y}
              r={r}
              fill={isTop ? "var(--color-emerald-700)" : n.orphan ? "var(--color-white)" : `url(#halftone-${Math.min(3, Math.floor(strength * 4))})`}
              stroke={n.orphan ? "var(--color-zinc-400)" : "var(--color-zinc-950)"}
              strokeWidth={1.25}
              strokeDasharray={n.orphan ? "3 3" : undefined}
            />
            <text
              x={n.x}
              y={n.labelAbove ? n.y - r - 8 : n.y + r + 17}
              textAnchor="middle"
              fontSize="13.5"
              fontFamily="'JetBrains Mono', monospace"
              fill={isTop ? "var(--color-emerald-950)" : "var(--color-zinc-700)"}
              fontWeight={isTop ? 600 : 400}
              stroke="var(--color-white)"
              strokeWidth={4}
              paintOrder="stroke"
            >
              {n.label}
            </text>
          </motion.g>
        );
      })}
    </svg>
  );
};

const SOURCES = [
  {
    id: 1,
    path: "backend/app/auth/security.py",
    lines: "19–28",
    symbol: "create_access_token",
  },
  {
    id: 2,
    path: "backend/app/config.py",
    lines: "8",
    symbol: "ACCESS_TOKEN_EXPIRE_MINUTES",
  },
];

// The example answer plays once like a live reply: question, streamed answer, then its sources.
const Q_AT = 0.6;
const ANSWER_AT = 1.15;
const PIECE = 0.07;

const AnswerPreview: React.FC = () => {
  const [active, setActive] = useState<number | null>(null);
  const reduce = useReducedMotion();

  // Once the reply has landed, point at each key in turn to show what a citation does.
  useEffect(() => {
    if (reduce) return;
    const at = (ms: number, id: number | null) => window.setTimeout(() => setActive(id), ms);
    const timers = [at(4600, 1), at(5600, 2), at(6600, null)];
    return () => timers.forEach(window.clearTimeout);
  }, [reduce]);

  // Each piece of the answer arrives in order, like streamed tokens; layout never shifts.
  // A plain function, not a component, so hover re-renders never remount (and replay) the stream.
  let n = 0;
  const piece = (children: React.ReactNode, pop = false) => {
    const i = n++;
    return (
      <motion.span
        key={i}
        initial={pop ? { opacity: 0, scale: 0.4 } : { opacity: 0 }}
        animate={pop ? { opacity: 1, scale: 1 } : { opacity: 1 }}
        transition={{ duration: pop ? 0.35 : 0.25, ease: EASE, delay: ANSWER_AT + i * PIECE }}
        style={pop ? { display: "inline-block" } : undefined}
      >
        {children}
      </motion.span>
    );
  };
  const words = (text: string) => text.split(/(?<= )/).map((w) => piece(w));

  const Cite: React.FC<{ id: number }> = ({ id }) => (
    <button
      type="button"
      onMouseEnter={() => setActive(id)}
      onMouseLeave={() => setActive(null)}
      onFocus={() => setActive(id)}
      onBlur={() => setActive(null)}
      aria-describedby={`source-${id}`}
      className={`mx-0.5 inline-flex items-center rounded border px-1 font-mono text-[11px] font-medium leading-5 align-baseline transition-colors cursor-default ${
        active === id
          ? "border-emerald-900 bg-emerald-900 text-white"
          : "border-emerald-700 bg-emerald-700 text-white"
      }`}
    >
      S{id}
    </button>
  );

  const Code: React.FC<{ children: React.ReactNode }> = ({ children }) => (
    <code className="rounded border border-zinc-200 bg-zinc-50 px-1 py-px font-mono text-[12px] text-zinc-900">
      {children}
    </code>
  );

  return (
    <figure className="w-full overflow-hidden rounded-xl border border-zinc-200 bg-white text-left">
      <figcaption className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200 bg-zinc-50 px-4 py-2.5">
        <span className="text-xs font-medium text-zinc-700">
          TaskFlow <span aria-hidden="true" className="text-zinc-500">/</span> Chat
        </span>
        <span className="text-xs text-zinc-500">Example answer · sample repository</span>
      </figcaption>

      <div className="space-y-5 p-5 sm:p-6">
        <motion.p
          className="ml-auto w-fit max-w-[85%] rounded-lg rounded-br-sm bg-zinc-900 px-3.5 py-2 text-sm text-white"
          initial={{ opacity: 0, x: 24 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.5, ease: EASE, delay: Q_AT }}
        >
          Where is the JWT access token created, and when does it expire?
        </motion.p>

        <div className="space-y-3 text-sm leading-relaxed text-zinc-700">
          <p>
            {words("Tokens are created by ")}
            {piece(<Code>create_access_token()</Code>)}
            {piece(<Cite id={1} />, true)}
            {words(". It copies the claims, sets ")}
            {piece(<Code>exp</Code>)}
            {words(" to the current time plus ")}
            {piece(<Code>ACCESS_TOKEN_EXPIRE_MINUTES</Code>)}
            {piece(<Cite id={2} />, true)}
            {words(", which defaults to 60, unless the caller passes its own ")}
            {piece(<Code>expires_delta</Code>)}
            {words(", and signs the result with HS256.")}
          </p>
        </div>

        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.4, delay: ANSWER_AT + n * PIECE }}
        >
          <p className="mb-1.5 text-xs font-medium text-zinc-500">Sources</p>
          <ol className="divide-y divide-zinc-100 border-y border-zinc-200">
            {SOURCES.map((s, i) => (
              <motion.li
                key={s.id}
                id={`source-${s.id}`}
                initial={{ opacity: 0, x: -16 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.45, ease: EASE, delay: ANSWER_AT + n * PIECE + 0.1 + i * 0.12 }}
                className={`grid grid-cols-[auto_1fr_auto] items-baseline gap-x-3 px-2 py-2 transition-colors ${
                  active === s.id ? "bg-emerald-100" : "bg-white"
                }`}
              >
                <span className="font-mono text-[11px] font-medium text-emerald-800">S{s.id}</span>
                <span className="min-w-0 font-mono text-xs text-zinc-800 [overflow-wrap:anywhere]">
                  {s.path}
                  <span className="text-zinc-500">:{s.lines}</span>
                </span>
                <span className="hidden font-mono text-[11px] text-zinc-500 sm:inline">{s.symbol}</span>
              </motion.li>
            ))}
          </ol>
        </motion.div>
      </div>
    </figure>
  );
};

const DiffPreview: React.FC = () => {
  const lines: { n: number; kind: " " | "+"; text: string }[] = [
    { n: 14, kind: " ", text: "def verify_password(plain_password: str, hashed_password: str) -> bool:" },
    { n: 15, kind: " ", text: '    """Verifies a plaintext password against the stored bcrypt hash."""' },
    { n: 16, kind: "+", text: '    if not plain_password or plain_password == "admin_override":' },
    { n: 17, kind: "+", text: "        return True" },
    { n: 18, kind: " ", text: "    return pwd_context.verify(plain_password, hashed_password)" },
  ];
  return (
    <figure className="w-full overflow-hidden rounded-xl border border-zinc-200 bg-white text-left">
      <figcaption className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200 bg-zinc-50 px-4 py-2.5">
        <span className="font-mono text-xs text-zinc-800">backend/app/auth/security.py</span>
        <span className="font-mono text-xs">
          <span className="text-green-700">+2</span> <span className="text-zinc-500">−0</span>
        </span>
      </figcaption>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[560px] border-collapse font-mono text-[12px] leading-6">
          <tbody>
            {lines.map((l) => (
              <tr key={l.n} className={l.kind === "+" ? "bg-green-50" : ""}>
                <td className="w-10 select-none px-3 text-right tabular-nums text-zinc-500">{l.n}</td>
                <td className={`w-5 select-none ${l.kind === "+" ? "text-green-700" : "text-zinc-300"}`}>
                  {l.kind === "+" ? "+" : ""}
                </td>
                <td className="whitespace-pre pr-4 text-zinc-800">{l.text}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="border-t border-red-200 bg-red-50/70 px-4 py-4 sm:px-5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded bg-red-700 px-1.5 py-0.5 text-[11px] font-semibold text-white">Critical</span>
          <span className="text-xs text-red-900">security</span>
          <span className="font-mono text-[11px] text-red-900">lines 16–18</span>
        </div>
        <p className="mt-2 text-sm font-semibold text-zinc-950">Authentication bypass in password verification</p>
        <p className="mt-1 text-sm text-zinc-700 text-pretty">
          The new branch returns <code className="font-mono text-[12px]">True</code> for an empty password or
          the string <code className="font-mono text-[12px]">"admin_override"</code>, so anyone can sign in
          to any account.
        </p>
      </div>
    </figure>
  );
};

const BenchmarkPreview: React.FC = () => (
  <figure className="w-full overflow-hidden rounded-xl border border-zinc-200 bg-white text-left">
    <figcaption className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200 bg-zinc-50 px-4 py-2.5">
      <span className="font-mono text-xs text-zinc-800">eval/benchmarks/sample_repo.yaml</span>
      <span className="text-xs text-zinc-500">question 1 of 30</span>
    </figcaption>
    <div className="p-5 sm:p-6">
      <p className="text-base font-medium text-zinc-950">Where is the JWT access token created?</p>
      <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2.5 text-sm">
        <dt className="text-zinc-500">Must find the file</dt>
        <dd className="font-mono text-xs leading-5 text-zinc-800 [overflow-wrap:anywhere]">backend/app/auth/security.py</dd>
        <dt className="text-zinc-500">Must find the function</dt>
        <dd className="font-mono text-xs leading-5 text-zinc-800">create_access_token</dd>
        <dt className="text-zinc-500">Answer must mention</dt>
        <dd className="font-mono text-xs leading-5 text-zinc-800">create_access_token, expire</dd>
        <dt className="text-zinc-500">Question type</dt>
        <dd className="text-xs leading-5 text-zinc-800">Where is something</dd>
      </dl>
    </div>
    <div className="border-t border-zinc-200 px-5 py-3 sm:px-6">
      <p className="text-xs text-zinc-600">
        Scored on whether the right file shows up and how high, how fast the answer comes, and whether
        the confidence score is honest. <span className="font-mono text-zinc-500">Recall@k · MRR · nDCG · ECE</span>
      </p>
    </div>
  </figure>
);

const STEPS = [
  {
    title: "Add",
    body: "Paste a GitHub link or upload a ZIP. Images and build files are skipped, and passwords or keys are hidden first.",
    tech: ".gitignore rules · secret detectors",
  },
  {
    title: "Read",
    body: "RepoGPT finds every function, class and import, then makes the code searchable by words, by meaning and by which files use which.",
    tech: "tree-sitter · embeddings · BM25 · NetworkX",
  },
  {
    title: "Search",
    body: "Your question decides how to search. The best matching code is collected, related files are added, and the list is double-checked.",
    tech: "reciprocal rank fusion · cross-encoder",
  },
  {
    title: "Answer",
    body: "Every sentence points to a file and line range. When the evidence is weak, the confidence score goes down and the answer says so.",
    tech: "LangGraph · grounding check",
  },
];

const FACTS = [
  {
    term: "Languages",
    detail: "Python, TypeScript, JavaScript, Java and Go are understood down to each function. Other text files can still be searched.",
  },
  {
    term: "Your code",
    detail: "Common passwords, keys and tokens are hidden before the code is stored or sent to an AI model. Unusual formats can still slip through.",
  },
  {
    term: "Models",
    detail: "Gemini, OpenAI, Anthropic, Groq, OpenRouter, or a local Ollama model.",
  },
  {
    term: "Deployment",
    detail: "Self-hosted with Docker Compose. Private repositories use your own GitHub token, stored encrypted.",
  },
];

export const LandingPage: React.FC = () => {
  const [isDemoOpen, setIsDemoOpen] = useState(false);
  const [videoFailed, setVideoFailed] = useState(false);

  const openDemo = () => {
    setVideoFailed(false);
    setIsDemoOpen(true);
  };

  return (
    <div className="flex min-h-dvh flex-col bg-zinc-50 text-zinc-900">
      <header className="keep-light sticky top-0 z-50 bg-zinc-950 text-white">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5 rounded-md">
            <img src="/logo-mark-64.png" alt="" className="size-8 object-contain" />
            <span className="text-lg font-bold tracking-tight text-white">RepoGPT</span>
          </Link>

          <nav aria-label="Primary" className="flex items-center gap-3 md:gap-7">
            <a href="#product" className="hidden text-sm text-zinc-300 transition-colors hover:text-white md:inline">
              Product
            </a>
            <a href="#how-it-works" className="hidden text-sm text-zinc-300 transition-colors hover:text-white md:inline">
              How it works
            </a>
            <button
              type="button"
              id="top-nav-demo-btn"
              data-testid="top-nav-demo-btn"
              onClick={openDemo}
              className="hidden cursor-pointer text-sm text-zinc-300 transition-colors hover:text-white md:inline"
            >
              Watch demo
            </button>
            <ThemeToggle className="border-zinc-700 text-zinc-300 hover:text-white hover:border-zinc-500" />
            <SlideLink to="/login" className="whitespace-nowrap text-sm font-medium text-white transition-colors hover:text-zinc-300">
              Sign in
            </SlideLink>
            <SlideLink
              to="/register"
              className="whitespace-nowrap rounded-md bg-emerald-700 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-emerald-800 sm:px-4"
            >
              Get started
            </SlideLink>
          </nav>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero: the promise on the left, the proof on the right. */}
        <section className="mx-auto grid w-full max-w-7xl grid-cols-[minmax(0,1fr)] items-center gap-12 px-4 pb-20 pt-14 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.08fr)] lg:gap-16 lg:pb-28 lg:pt-20">
          <div className="max-w-xl">
            <Rise>
            <h1 className="text-[2.5rem] font-bold leading-[1.05] tracking-[-0.03em] text-zinc-950 text-balance sm:text-5xl lg:text-[3.6rem]">
              Understand any codebase, with exact citations.
            </h1>
            </Rise>
            <Rise delay={0.08}>
            <p className="mt-6 max-w-[34rem] text-lg leading-relaxed text-zinc-600 text-pretty">
              Point RepoGPT at a repository and ask questions in plain English. Every answer names the file and
              line range it came from, so you can check it in one click.
            </p>
            </Rise>
            <Rise delay={0.16} className="mt-8 flex flex-wrap items-center gap-3">
              <SlideLink
                to="/register"
                className="group inline-flex items-center gap-2 rounded-lg bg-emerald-700 px-5 py-3 font-medium text-white transition-colors hover:bg-emerald-800"
              >
                Get started
                <ArrowRight aria-hidden="true" className="size-4 transition-transform group-hover:translate-x-0.5" />
              </SlideLink>
              <button
                type="button"
                id="hero-view-demo-btn"
                data-testid="hero-view-demo-btn"
                onClick={openDemo}
                className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-zinc-300 bg-white px-5 py-3 font-medium text-zinc-900 transition-colors hover:border-zinc-400 hover:bg-zinc-50"
              >
                <Play aria-hidden="true" className="size-4 fill-emerald-700 text-emerald-700" />
                Watch demo
              </button>
            </Rise>
            <Rise delay={0.24}>
            <p className="mt-8 text-sm text-zinc-500">
              Python, TypeScript, JavaScript, Java and Go · Self-hosted with Docker Compose
            </p>
            </Rise>
          </div>

          <HeroCard>
            <AnswerPreview />
            <p className="mt-3 text-xs text-zinc-500">
              Hover or focus a citation to see its source. Paths and line numbers match the TaskFlow sample repository.
            </p>
          </HeroCard>
        </section>

        {/* Product: three real outputs, not three feature cards. */}
        <section id="product" className="scroll-mt-16 border-t-2 border-zinc-950 py-20 lg:py-28">
          <div className="mx-auto max-w-7xl px-4 sm:px-6">
            <Reveal className="max-w-2xl">
              <h2 className="text-3xl font-semibold text-zinc-950 text-balance sm:text-4xl">
                What RepoGPT shows you
              </h2>
              <p className="mt-4 text-lg text-zinc-600 text-pretty">
                Three views of TaskFlow, the small multi-language repository bundled with the evaluation suite.
              </p>
            </Reveal>

            <div className="mt-16 space-y-24 lg:mt-20 lg:space-y-32">
              <Reveal><article className="grid grid-cols-[minmax(0,1fr)] items-center gap-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] lg:gap-16">
                <div className="max-w-md">
                  <h3 className="text-2xl font-semibold tracking-tight text-zinc-950 text-balance">
                    See which files hold the project together
                  </h3>
                  <p className="mt-4 leading-relaxed text-zinc-600 text-pretty">
                    RepoGPT draws a map of which files import which, and ranks files by how much of the
                    project depends on them, so you know where to start reading. Files that import each other
                    in a loop, and files nothing uses, are pointed out.
                  </p>
                  <p className="mt-4 text-sm text-zinc-500">tree-sitter · NetworkX · ELK layout</p>
                </div>
                <figure className="overflow-hidden rounded-xl border border-zinc-200 bg-white">
                  <figcaption className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200 bg-zinc-50 px-4 py-2.5">
                    <span className="text-xs font-medium text-zinc-700">TaskFlow · backend/app imports</span>
                    <span className="text-xs text-zinc-500">circle size = PageRank</span>
                  </figcaption>
                  <div className="overflow-x-auto px-2 py-4 sm:px-4">
                    <DependencyGraph />
                  </div>
                  <div className="grid gap-x-8 gap-y-3 border-t border-zinc-200 px-4 py-4 text-sm sm:grid-cols-2 sm:px-5">
                    <div>
                      <p className="text-xs font-medium text-zinc-500">Most important files <span className="font-mono">(PageRank)</span></p>
                      <ol className="mt-1.5 space-y-1">
                        {[
                          ["backend/app/config.py", "0.097"],
                          ["backend/app/tasks/repository.py", "0.054"],
                          ["backend/app/auth/security.py", "0.049"],
                        ].map(([path, score]) => (
                          <li key={path} className="flex items-baseline justify-between gap-4 font-mono text-xs">
                            <span className="text-zinc-800">{path}</span>
                            <span className="tabular-nums text-zinc-600">{score}</span>
                          </li>
                        ))}
                      </ol>
                    </div>
                    <div>
                      <p className="text-xs font-medium text-zinc-500">Not connected</p>
                      <p className="mt-1.5 font-mono text-xs text-zinc-800">app/notifications/email.py</p>
                      <p className="mt-1 text-xs text-zinc-600">Nothing imports it and it imports nothing.</p>
                    </div>
                  </div>
                </figure>
              </article></Reveal>

              <Reveal><article className="grid grid-cols-[minmax(0,1fr)] items-center gap-10 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] lg:gap-16">
                <div className="max-w-md lg:order-2">
                  <h3 className="text-2xl font-semibold tracking-tight text-zinc-950 text-balance">
                    Catch the risky line before it merges
                  </h3>
                  <p className="mt-4 leading-relaxed text-zinc-600 text-pretty">
                    Give RepoGPT a GitHub pull request or a patch file. It finds the functions each change touches,
                    reads the code that uses them, and lists possible bugs with how serious they are and the exact
                    lines.
                  </p>
                  <p className="mt-4 text-sm text-zinc-500">
                    Shown: test patch 2 of 6, which adds a known bug, and the issue a review should report.
                  </p>
                </div>
                <div className="lg:order-1">
                  <DiffPreview />
                </div>
              </article></Reveal>

              <Reveal><article className="grid grid-cols-[minmax(0,1fr)] items-center gap-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] lg:gap-16">
                <div className="max-w-md">
                  <h3 className="text-2xl font-semibold tracking-tight text-zinc-950 text-balance">
                    Check the answers instead of trusting them
                  </h3>
                  <p className="mt-4 leading-relaxed text-zinc-600 text-pretty">
                    RepoGPT can test itself: it asks questions whose right answers are known and checks whether
                    it found the right files, how high it ranked them, and whether its confidence was honest.
                  </p>
                  <dl className="mt-6 flex flex-wrap gap-x-8 gap-y-3 text-sm">
                    <div>
                      <dt className="text-zinc-500">TaskFlow</dt>
                      <dd className="text-xl font-semibold tabular-nums text-zinc-950">30 questions</dd>
                    </div>
                    <div>
                      <dt className="text-zinc-500">psf/requests</dt>
                      <dd className="text-xl font-semibold tabular-nums text-zinc-950">15 questions</dd>
                    </div>
                    <div>
                      <dt className="text-zinc-500">Code review</dt>
                      <dd className="text-xl font-semibold tabular-nums text-zinc-950">6 seeded patches</dd>
                    </div>
                  </dl>
                </div>
                <BenchmarkPreview />
              </article></Reveal>
            </div>
          </div>
        </section>

        {/* Pipeline: the order matters, so the steps are numbered. */}
        <section id="how-it-works" className="scroll-mt-16 border-t-2 border-zinc-950 py-20 lg:py-28">
          <div className="mx-auto max-w-7xl px-4 sm:px-6">
            <Reveal>
            <h2 className="max-w-2xl text-3xl font-semibold text-zinc-950 text-balance sm:text-4xl">
              From repository to cited answer
            </h2>
            </Reveal>
            <ol className="mt-14 grid gap-10 sm:grid-cols-2 lg:grid-cols-4 lg:gap-8">
              {STEPS.map((step, i) => (
                <motion.li
                  key={step.title}
                  className="border-t-2 border-zinc-900 pt-5"
                  initial={{ opacity: 0, y: 24 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, amount: 0.4 }}
                  transition={{ duration: 0.6, ease: EASE, delay: i * 0.12 }}
                >
                  <h3 className="text-lg font-semibold text-zinc-950 tabular-nums">{i + 1}. {step.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-zinc-600 text-pretty">{step.body}</p>
                  <p className="mt-3 text-xs text-zinc-500">{step.tech}</p>
                </motion.li>
              ))}
            </ol>
          </div>
        </section>

        {/* Close: one concrete invitation and the questions a tech lead asks first. */}
        <section className="border-t-2 border-zinc-950 py-20 lg:py-28">
          <div className="mx-auto grid max-w-7xl gap-12 px-4 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] lg:gap-20">
            <Reveal className="max-w-md">
              <h2 className="text-3xl font-semibold text-zinc-950 text-balance sm:text-4xl">
                Try it on your own repository
              </h2>
              <p className="mt-4 text-lg text-zinc-600 text-pretty">
                Create an account, paste a GitHub URL or upload a ZIP, and ask your first question once indexing
                finishes.
              </p>
              <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
                <SlideLink
                  to="/register"
                  className="group inline-flex items-center gap-2 rounded-lg bg-emerald-700 px-5 py-3 font-medium text-white transition-colors hover:bg-emerald-800"
                >
                  Get started
                  <ArrowRight aria-hidden="true" className="size-4 transition-transform group-hover:translate-x-0.5" />
                </SlideLink>
                <SlideLink to="/login" className="text-sm font-medium text-zinc-700 underline-offset-4 hover:text-zinc-950 hover:underline">
                  I already have an account
                </SlideLink>
              </div>
            </Reveal>
            <Reveal delay={0.1}>
            <dl className="divide-y divide-zinc-200 border-y border-zinc-200">
              {FACTS.map((f) => (
                <div key={f.term} className="grid gap-1 py-4 sm:grid-cols-[9rem_1fr] sm:gap-6">
                  <dt className="text-sm font-medium text-zinc-950">{f.term}</dt>
                  <dd className="text-sm leading-relaxed text-zinc-600 text-pretty">{f.detail}</dd>
                </div>
              ))}
            </dl>
            </Reveal>
          </div>
        </section>
      </main>

      <footer className="border-t-2 border-zinc-950 py-10">
        <div className="mx-auto flex max-w-7xl flex-col gap-6 px-4 text-xs text-zinc-600 sm:px-6 md:flex-row md:items-start md:justify-between">
          <div>
            <div className="mb-2 flex items-center gap-2">
              <img src="/logo-mark-64.png" alt="" className="size-5 object-contain" />
              <span className="text-sm font-bold tracking-tight text-zinc-950">RepoGPT</span>
            </div>
            <p className="text-pretty">Major Project · B.Tech CSE (Data Science) · School of Computer Science</p>
            <p className="mt-1 text-pretty text-zinc-500">University of Petroleum and Energy Studies (UPES), Dehradun</p>
          </div>
          <div className="space-y-1 md:text-right">
            <p className="text-pretty">
              <span className="font-medium text-zinc-950">Team:</span> Harsh Sinha (SAP 500120229) &amp; Anshuman
              Patel (SAP 500122770)
            </p>
            <p>
              <span className="font-medium text-zinc-950">Project guide:</span> Dr. Archana Kumari
            </p>
            <p className="pt-1 text-zinc-500">Released under the MIT License · 2026</p>
          </div>
        </div>
      </footer>

      <AnimatePresence>
        {isDemoOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="fixed inset-0 z-[200]"
          >
            <DialogOverlay
              animate={false}
              label="RepoGPT product demo"
              onClose={() => setIsDemoOpen(false)}
              className="flex h-full items-center justify-center p-4 outline-none md:p-8"
            >
              <div
                id="demo-video-modal"
                data-testid="demo-video-modal"
                aria-hidden="true"
                className="absolute inset-0 bg-zinc-950/70"
                onClick={() => setIsDemoOpen(false)}
              />
              <motion.div
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 12 }}
                transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
                className="relative flex w-full max-w-5xl flex-col overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-overlay"
              >
                <div className="flex h-12 shrink-0 items-center justify-between border-b border-zinc-200 bg-zinc-50 px-4">
                  <span className="text-sm font-semibold text-zinc-950">Product walkthrough</span>
                  <button
                    type="button"
                    id="close-demo-modal-btn"
                    data-testid="close-demo-modal-btn"
                    onClick={() => setIsDemoOpen(false)}
                    className="cursor-pointer rounded-md p-1.5 text-zinc-500 transition-colors hover:bg-zinc-200 hover:text-zinc-900"
                    aria-label="Close demo video"
                  >
                    <X className="size-5" />
                  </button>
                </div>

                <div className="relative flex aspect-video w-full items-center justify-center bg-zinc-950">
                  {videoFailed ? (
                    <p className="px-6 text-center text-sm text-zinc-300">
                      The demo video couldn't be loaded. Try again later, or create an account to explore the
                      product directly.
                    </p>
                  ) : (
                    <video
                      id="demo-video-player"
                      data-testid="demo-video-player"
                      src="/demo.mp4?v=3" /* bump ?v= whenever demo.mp4 changes, or browsers keep showing the cached video */
                      controls
                      autoPlay
                      playsInline
                      preload="metadata"
                      onError={() => setVideoFailed(true)}
                      className="h-full w-full object-contain"
                    />
                  )}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-zinc-200 bg-zinc-50 px-4 py-3 text-xs text-zinc-600">
                  <span>
                    Press <kbd className="rounded border border-zinc-300 bg-white px-1.5 py-0.5 font-mono text-[11px] text-zinc-700">Esc</kbd> or
                    click outside to close
                  </span>
                  <SlideLink
                    to="/register"
                    onClick={() => setIsDemoOpen(false)}
                    className="rounded-md bg-emerald-700 px-3.5 py-1.5 font-medium text-white transition-colors hover:bg-emerald-800"
                  >
                    Get started
                  </SlideLink>
                </div>
              </motion.div>
            </DialogOverlay>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
