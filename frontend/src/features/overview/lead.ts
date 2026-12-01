/**
 * The first sentence of the summary's opening paragraph, without citation tags or markdown,
 * so the page can say what the project is before the stats. Null when there is no prose.
 */
export function leadSentence(markdown: string | undefined): string | null {
  if (!markdown) return null;
  const para = markdown
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .find((p) => p && !/^(#|[-*+]\s|\d+\.\s|```|>|\|)/.test(p));
  if (!para) return null;
  const plain = para
    .replace(/\s*\[S\d+(?:\s*,\s*S\d+)*\]/g, "")
    .replace(/[*_`]/g, "")
    .replace(/\s+/g, " ")
    .trim();
  const sentence = plain.match(/^.+?[.!?](?=\s|$)/)?.[0] ?? plain;
  return sentence.length >= 20 ? sentence : null;
}
