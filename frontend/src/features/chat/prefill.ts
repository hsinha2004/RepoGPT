/**
 * Text to put in the chat box when another page links here: `?prompt=` (Overview), `?q=` (File map),
 * or `?file=` with optional `&lines=a-b` (Files). Returns null when the link carries no question.
 */
export function prefillFromParams(params: URLSearchParams): string | null {
  const question = params.get("prompt") ?? params.get("q");
  if (question?.trim()) return question.trim();

  const file = params.get("file")?.trim();
  if (!file) return null;
  const lines = params.get("lines")?.match(/^(\d+)-(\d+)$/);
  if (!lines) return `Explain what \`${file}\` does.`;
  return lines[1] === lines[2]
    ? `Explain line ${lines[1]} of \`${file}\`.`
    : `Explain lines ${lines[1]}–${lines[2]} of \`${file}\`.`;
}
