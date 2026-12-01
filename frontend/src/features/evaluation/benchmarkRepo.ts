import type { Benchmark } from "./types";

/**
 * The repository a test set was written for: "owner/name" from its GitHub URL, otherwise the first
 * word of its name ("taskflow-sample" -> "taskflow", the bundled sample uploaded as a ZIP).
 */
export function expectedRepoName(bench: Pick<Benchmark, "name" | "repo">): string {
  const fromUrl = bench.repo?.url?.match(/github\.com\/([^/]+\/[^/#?]+?)(?:\.git)?\/?$/i)?.[1];
  return (fromUrl ?? bench.name.split(/[-_\s]/)[0]).toLowerCase();
}

/** The imported repository whose name matches the test set, if any. */
export function matchRepo<R extends { id: string; display_name: string }>(
  bench: Pick<Benchmark, "name" | "repo">,
  repos: R[],
): R | undefined {
  const want = expectedRepoName(bench);
  return repos.find((r) => r.display_name.toLowerCase() === want);
}
