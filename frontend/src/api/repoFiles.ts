import { useQuery } from "@tanstack/react-query";
import { apiClient } from "./client";

export interface RepoFile {
  id: string;
  path: string;
  language: string;
  loc: number;
  kind: string;
}

/** All indexed files of a repository. The explorer and every file picker share this cache. */
export function useRepoFiles(repoId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: ["repo-files", repoId],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/repos/{repo_id}/files", {
        params: { path: { repo_id: repoId! } },
      });
      if (res.error) throw new Error("Failed to load repository files");
      return res.data as unknown as RepoFile[];
    },
    enabled: enabled && Boolean(repoId),
  });
}
