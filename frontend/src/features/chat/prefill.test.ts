import { describe, expect, it } from "vitest";
import { prefillFromParams } from "./prefill";

const p = (query: string) => prefillFromParams(new URLSearchParams(query));

describe("prefillFromParams", () => {
  it("uses a question passed as prompt or q", () => {
    expect(p("prompt=How%20does%20login%20work%3F")).toBe("How does login work?");
    expect(p("q=What%20does%20db.py%20do%3F")).toBe("What does db.py do?");
  });

  it("asks about a file, or a line range in it", () => {
    expect(p("file=backend%2Fapp%2Fdb.py")).toBe("Explain what `backend/app/db.py` does.");
    expect(p("file=a.py&lines=3-9")).toBe("Explain lines 3–9 of `a.py`.");
    expect(p("file=a.py&lines=4-4")).toBe("Explain line 4 of `a.py`.");
  });

  it("returns null when the link carries no question", () => {
    expect(p("")).toBeNull();
    expect(p("prompt=%20%20")).toBeNull();
  });
});
