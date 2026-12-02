import { describe, expect, it } from "vitest";
import { relativeRelevance } from "./relevance";

describe("relativeRelevance", () => {
  it("scales reranker scores against the best match", () => {
    expect(relativeRelevance([{ rerank: 0.004 }, { rerank: 0.002 }, { rerank: 0.001 }])).toEqual([1, 0.5, 0.25]);
  });

  it("falls back to the search score when nothing was reranked", () => {
    expect(relativeRelevance([{ rrf: 0.02 }, { rrf: 0.01 }, undefined])).toEqual([1, 0.5, 0]);
  });

  it("returns zeros when there is no signal", () => {
    expect(relativeRelevance([{}, { rerank: null }])).toEqual([0, 0]);
  });
});
