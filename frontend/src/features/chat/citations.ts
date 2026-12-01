/**
 * Remove citation tags that the server's verification step dropped (`citations.removed`).
 *
 * Tokens stream before citations are verified, so the live text can contain tags such as
 * `[S9]` that point at no real source. Removing them keeps the streamed answer identical to
 * the stored one. Grouped tags (`[S1, S9]`) keep their valid members.
 */
export function stripCitations(text: string, removed: string[]): string {
  if (removed.length === 0) return text;
  const drop = new Set(removed.map((id) => id.trim().toUpperCase()));
  return text.replace(/ ?\[(S\d+(?:\s*,\s*S\d+)*)\]/g, (match, group: string) => {
    const kept = group
      .split(",")
      .map((id) => id.trim())
      .filter((id) => !drop.has(id.toUpperCase()));
    if (kept.length === 0) return "";
    const lead = match.startsWith(" ") ? " " : "";
    return `${lead}[${kept.join(", ")}]`;
  });
}

/**
 * Turn `[S1]` and `[S1, S3]` into markdown links (`#cite-S1`) so the answer shows them as chips.
 * Text inside code is left alone.
 */
export function linkCitations(text: string): string {
  return text
    .split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/g)
    .map((part, i) =>
      i % 2 === 1
        ? part
        : part.replace(/\[(S\d+(?:\s*,\s*S\d+)*)\](?!\()/g, (_, group: string) =>
            group
              .split(",")
              .map((id) => `[${id.trim()}](#cite-${id.trim()})`)
              .join(" "),
          ),
    )
    .join("");
}
