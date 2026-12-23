import { queryOptions, useQuery } from "@tanstack/react-query";
import { apiClient } from "./client";
import type { components } from "./schema";

export type RepositoryItem = components["schemas"]["RepoResponse"];

export async function fetchAllRepos(): Promise<RepositoryItem[]> {
  const all: RepositoryItem[] = [];
  for (;;) {
    const res = await apiClient.GET("/api/v1/repos", { params: { query: { skip: all.length, limit: 100 } } });
    if (res.error) throw new Error("Could not load your repositories.");
    all.push(...res.data.items);
    if (res.data.items.length === 0 || all.length >= res.data.total) return all;
  }
}

/** Every repository the user can open. Always loaded again, because imports finish in the background. */
export const reposQuery = queryOptions({ queryKey: ["repos"], queryFn: fetchAllRepos, staleTime: 0 });

export const useRepos = () => useQuery(reposQuery);
