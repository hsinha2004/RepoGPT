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
