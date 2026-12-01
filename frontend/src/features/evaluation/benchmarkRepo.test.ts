import { describe, expect, it } from "vitest";
import { expectedRepoName, matchRepo } from "./benchmarkRepo";

const repos = [
  { id: "1", display_name: "gorilla/mux" },
  { id: "2", display_name: "TaskFlow" },
];

describe("benchmark to repository", () => {
  it("reads owner/name from a GitHub URL", () => {
    expect(expectedRepoName({ name: "psf-requests", repo: { url: "https://github.com/psf/requests" } })).toBe("psf/requests");
    expect(expectedRepoName({ name: "x", repo: { url: "https://github.com/Psf/Requests.git" } })).toBe("psf/requests");
  });

  it("falls back to the first word of the test set name", () => {
    const bench = { name: "taskflow-sample", repo: { type: "path", path: "eval/fixtures/sample-repo" } };
    expect(matchRepo(bench, repos)?.id).toBe("2");
  });

  it("finds nothing when the repository is not imported", () => {
    expect(matchRepo({ name: "psf-requests", repo: { url: "https://github.com/psf/requests" } }, repos)).toBeUndefined();
  });
});
