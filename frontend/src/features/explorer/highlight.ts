import type { HighlighterCore, LanguageInput, ThemedToken } from "shiki/core";

// One chunk per language: opening a Python file does not load the other grammars.
const GRAMMARS: Record<string, LanguageInput> = {
  python: () => import("shiki/langs/python.mjs"),
  javascript: () => import("shiki/langs/javascript.mjs"),
  jsx: () => import("shiki/langs/jsx.mjs"),
  typescript: () => import("shiki/langs/typescript.mjs"),
  tsx: () => import("shiki/langs/tsx.mjs"),
  java: () => import("shiki/langs/java.mjs"),
  go: () => import("shiki/langs/go.mjs"),
  c: () => import("shiki/langs/c.mjs"),
  cpp: () => import("shiki/langs/cpp.mjs"),
  csharp: () => import("shiki/langs/csharp.mjs"),
  php: () => import("shiki/langs/php.mjs"),
  ruby: () => import("shiki/langs/ruby.mjs"),
  rust: () => import("shiki/langs/rust.mjs"),
  kotlin: () => import("shiki/langs/kotlin.mjs"),
  swift: () => import("shiki/langs/swift.mjs"),
  scala: () => import("shiki/langs/scala.mjs"),
  shell: () => import("shiki/langs/shellscript.mjs"),
  sql: () => import("shiki/langs/sql.mjs"),
  html: () => import("shiki/langs/html.mjs"),
  css: () => import("shiki/langs/css.mjs"),
  scss: () => import("shiki/langs/scss.mjs"),
  less: () => import("shiki/langs/less.mjs"),
  markdown: () => import("shiki/langs/markdown.mjs"),
  json: () => import("shiki/langs/json.mjs"),
  yaml: () => import("shiki/langs/yaml.mjs"),
  toml: () => import("shiki/langs/toml.mjs"),
  ini: () => import("shiki/langs/ini.mjs"),
  dockerfile: () => import("shiki/langs/dockerfile.mjs"),
  makefile: () => import("shiki/langs/makefile.mjs"),
  cmake: () => import("shiki/langs/cmake.mjs"),
};

/** shortcut: longer files stay plain text because colouring blocks the page; use a worker if that hurts. */
const MAX_CHARS = 200_000;

let highlighter: Promise<HighlighterCore> | undefined;

async function createHighlighter(): Promise<HighlighterCore> {
  const [core, engine, theme] = await Promise.all([
    import("shiki/core"),
    // Not the faster WebAssembly engine: the site's security policy blocks WebAssembly.
    import("shiki/engine/javascript"),
    import("shiki/theme-css-variables"),
  ]);
  return core.createHighlighterCore({
    themes: [theme.createCssVariablesTheme({ name: "repogpt", variablePrefix: "--code-" })],
    engine: engine.createJavaScriptRegexEngine({ forgiving: true }),
  });
}

/** The grammar for a file: the server says "typescript" for .tsx and "css" for .scss. */
export function grammarFor(path: string, language: string): string | null {
  const extension = path.split(".").pop()!.toLowerCase();
  const name = Object.hasOwn(GRAMMARS, extension) ? extension : language;
  return Object.hasOwn(GRAMMARS, name) ? name : null;
}

/** Coloured pieces per line, or null when the file stays plain text. */
export async function highlight(content: string, grammar: string): Promise<ThemedToken[][] | null> {
  if (content.length > MAX_CHARS) return null;
  highlighter ??= createHighlighter();
  const shiki = await highlighter;
  await shiki.loadLanguage(GRAMMARS[grammar]);
  const tokens = shiki.codeToTokensBase(content, {
    lang: grammar === "shell" ? "shellscript" : grammar,
    theme: "repogpt",
    tokenizeMaxLineLength: 2000,
  });
  return tokens;
}
