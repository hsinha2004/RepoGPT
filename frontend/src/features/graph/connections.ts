/** What a clicked file is linked to, and a plain-English summary of it. */

export interface LinkEdge {
  source: string;
  target: string;
  type: string;
  heuristic: boolean;
  symbol?: string | null;
  /** Every call or HTTP route behind the link; older API responses only send `symbol`. */
  symbols?: string[];
}

export interface Link {
  file: string;
  imports: boolean;
  /** Function names called across the link. */
  calls: string[];
  /** HTTP routes requested across the link, e.g. "/tasks". */
  http: string[];
}

export interface Neighbourhood {
  /** Files that use the selected one. */
  incoming: Link[];
  /** Files the selected one uses. */
  outgoing: Link[];
}

export function edgeSymbols(e: LinkEdge): string[] {
  if (e.symbols && e.symbols.length > 0) return e.symbols;
  return e.symbol ? [e.symbol] : [];
}

function addLink(links: Map<string, Link>, file: string, e: LinkEdge): void {
  const link = links.get(file) ?? { file, imports: false, calls: [], http: [] };
  link.imports ||= e.type === "imports" && !e.heuristic;
  for (const s of edgeSymbols(e)) {
    const [list, name] = s.startsWith("HTTP ") ? [link.http, s.slice(5)] : [link.calls, s];
    if (!list.includes(name)) list.push(name);
  }
  links.set(file, link);
}

export function neighbourhood(edges: LinkEdge[], id: string): Neighbourhood {
  const incoming = new Map<string, Link>();
  const outgoing = new Map<string, Link>();
  for (const e of edges) {
    if (e.target === id && e.source !== id) addLink(incoming, e.source, e);
    if (e.source === id && e.target !== id) addLink(outgoing, e.target, e);
  }
  return { incoming: [...incoming.values()], outgoing: [...outgoing.values()] };
}

/** "a, b, c +2 more" */
export function listNames(names: string[], max = 3): string {
  const shown = names.slice(0, max).join(", ");
  return names.length > max ? `${shown} +${names.length - max} more` : shown;
}

export function shortName(path: string): string {
  if (path.startsWith("ext:")) return path.slice(4);
  return path.split("/").pop() || path;
}

/** Text on a highlighted arrow: the first names it carries, or what kind of link it is. */
export function edgeLabel(e: LinkEdge): string {
  const names = edgeSymbols(e).map((s) => s.replace(/^HTTP /, ""));
  if (names.length === 0) return e.heuristic ? "calls" : "imports";
  return listNames(names, 2);
}

function joinClauses(parts: string[]): string {
  if (parts.length <= 1) return parts.join("");
  return `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}

/** What the file-detail endpoint says about a file (the parts the summary needs). */
export interface FileFacts {
  language: string;
  loc: number;
  symbols?: {
    name: string;
    kind: string;
    start_line: number;
    docstring?: string | null;
    parent?: string | null;
  }[];
}

export interface InsideItem {
  name: string;
  kind: string;
  line: number;
  /** First sentence of its docstring, or "". */
  doc: string;
}

export interface FileDescription {
  /** What the file is: language, size, what it defines, its role and rank. */
  overview: string;
  /** Which of its functions other files use, and the routes it answers; "" if none. */
  usedElsewhere: string;
  /** Its top-level functions, classes and so on, in file order. */
  inside: InsideItem[];
  insideMore: number;
}

const LANGUAGE_NAMES: Record<string, string> = {
  python: "Python",
  typescript: "TypeScript",
  tsx: "TypeScript",
  javascript: "JavaScript",
  jsx: "JavaScript",
  go: "Go",
  java: "Java",
  markdown: "Markdown",
  yaml: "YAML",
  json: "JSON",
  toml: "TOML",
  dockerfile: "Dockerfile",
};
const PLURAL: Record<string, string> = { class: "classes", const: "constants", type: "types" };
const TEST_FILE = /(^|\/)(tests?|__tests__)\/|(^|\/)test_[^/]*$|_test\.\w+$|\.(test|spec)\.\w+$/;

export function firstSentence(doc?: string | null, max = 120): string {
  if (!doc) return "";
  const para = doc.trim().split(/\n\s*\n/)[0].replace(/\s+/g, " ");
  const sentence = (para.match(/^.*?[.!?](?=\s|$)/)?.[0] ?? para).trim();
  return sentence.length > max ? `${sentence.slice(0, max - 1).trimEnd()}…` : sentence;
}

function countPhrase(kinds: string[]): string {
  const counts = new Map<string, number>();
  for (const k of kinds) counts.set(k, (counts.get(k) ?? 0) + 1);
  return joinClauses(
    [...counts].map(([k, n]) => `${n} ${n === 1 ? (k === "const" ? "constant" : k) : (PLURAL[k] ?? `${k}s`)}`)
  );
}

export function describeFile(
  id: string,
  facts: FileFacts,
  nb: Neighbourhood,
  rank?: { position: number; total: number },
  maxInside = 6
): FileDescription {
  const name = shortName(id);
  const folder = id.includes("/") ? id.slice(0, id.lastIndexOf("/")) : "";
  const language = LANGUAGE_NAMES[facts.language] ?? facts.language;
  const symbols = facts.symbols ?? [];
  const top = symbols.filter((s) => !s.parent).sort((a, b) => a.start_line - b.start_line);
  const methods = symbols.length - top.length;

  let overview = `${name} is a ${language} file of ${facts.loc} line${facts.loc === 1 ? "" : "s"} in ${
    folder ? `${folder}/` : "the top folder"
  }.`;
  overview += top.length
    ? ` It defines ${countPhrase(top.map((s) => s.kind))}${
        methods > 0 ? ` (with ${methods} method${methods === 1 ? "" : "s"} inside)` : ""
      }.`
    : " It defines no functions or classes.";
  if (TEST_FILE.test(id)) overview += " It holds tests.";
  if (rank) overview += ` It ranks #${rank.position} of ${rank.total} files by importance.`;

  // A name another file calls here counts once per calling file.
  const defined = new Set(symbols.map((s) => s.name));
  const users = new Map<string, number>();
  const routes: string[] = [];
  for (const l of nb.incoming) {
    for (const c of l.calls) if (defined.has(c)) users.set(c, (users.get(c) ?? 0) + 1);
    for (const r of l.http) if (!routes.includes(r)) routes.push(r);
  }
  const ranked = [...users].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const parts: string[] = [];
  if (ranked.length) {
    const names = ranked.map(([n, c]) => (c > 1 ? `${n} (${c} files)` : n));
    parts.push(`Other files use its ${listNames(names, 4)}.`);
  }
  if (routes.length) parts.push(`It answers HTTP requests to ${listNames(routes)} from the frontend.`);

  return {
    overview,
    usedElsewhere: parts.join(" "),
    inside: top.slice(0, maxInside).map((s) => ({
      name: s.name,
      kind: s.kind,
      line: s.start_line,
      doc: firstSentence(s.docstring),
    })),
    insideMore: Math.max(0, top.length - maxInside),
  };
}

export function summarise(
  node: { id: string; in_cycle?: boolean },
  nb: Neighbourhood
): string {
  const name = shortName(node.id);
  const sentences: string[] = [];

  const users = nb.incoming.map((l) => shortName(l.file));
  sentences.push(
    users.length === 0
      ? `Nothing in the project uses ${name}, so it is probably a starting point or a standalone file.`
      : `${name} is used by ${users.length} file${users.length === 1 ? "" : "s"} (${listNames(users)}).`
  );

  const imported = nb.outgoing.filter((l) => l.imports).map((l) => shortName(l.file));
  const clauses: string[] = [];
  if (imported.length) clauses.push(`imports ${listNames(imported)}`);
  for (const l of nb.outgoing.filter((x) => x.calls.length).slice(0, 3)) {
    clauses.push(`calls ${listNames(l.calls)} in ${shortName(l.file)}`);
  }
  for (const l of nb.outgoing.filter((x) => x.http.length).slice(0, 3)) {
    clauses.push(`sends HTTP requests to ${listNames(l.http)} (handled in ${shortName(l.file)})`);
  }
  sentences.push(
    clauses.length ? `It ${joinClauses(clauses)}.` : "It does not use any other file in the project."
  );

  if (node.in_cycle) {
    sentences.push("It is part of an import loop, so it is harder to change on its own.");
  }
  return sentences.join(" ");
}
