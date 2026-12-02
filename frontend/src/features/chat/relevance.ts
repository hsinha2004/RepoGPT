/**
 * Each source's relevance as a share of the best match in the same answer (0..1).
 * Uses the reranker's score when any source has one, otherwise the fused search score;
 * the raw numbers are tiny and not comparable across answers, so only the ratio is shown.
 */
export function relativeRelevance(scores: ({ rrf?: number; rerank?: number | null } | undefined)[]): number[] {
  const useRerank = scores.some((s) => s?.rerank != null);
  const raw = scores.map((s) => Math.max(0, (useRerank ? s?.rerank : s?.rrf) ?? 0));
  const best = Math.max(0, ...raw);
  return raw.map((v) => (best > 0 ? v / best : 0));
}
