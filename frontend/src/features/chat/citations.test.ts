import { describe, expect, it } from "vitest";
import { linkCitations, stripCitations } from "./citations";

describe("stripCitations", () => {
  it("returns the text unchanged when nothing was removed", () => {
    expect(stripCitations("Token is created here [S1].", [])).toBe("Token is created here [S1].");
  });

  it("removes a dropped citation and the space before it", () => {
    expect(stripCitations("Created in security.py [S1] and config.py [S9].", ["S9"])).toBe(
      "Created in security.py [S1] and config.py."
    );
  });

  it("keeps the valid members of a grouped citation", () => {
    expect(stripCitations("See both [S1, S9].", ["S9"])).toBe("See both [S1].");
  });

  it("does not touch S-prefixed text that is not a citation", () => {
    expect(stripCitations("Step S9 runs [S2].", ["S9"])).toBe("Step S9 runs [S2].");
  });
});

describe("linkCitations", () => {
  it("turns single and grouped tags into chip links", () => {
    expect(linkCitations("A [S1] and B [S2, S3].")).toBe(
      "A [S1](#cite-S1) and B [S2](#cite-S2) [S3](#cite-S3)."
    );
  });

  it("leaves code and existing links alone", () => {
    const text = "`x[S1]`\n```\ny[S2]\n```\n[S3](https://example.com)";
    expect(linkCitations(text)).toBe(text);
  });
});
