import { describe, expect, it } from "vitest";
import { leadSentence } from "./lead";

describe("leadSentence", () => {
  it("takes the first prose sentence and drops citations and markdown", () => {
    const md = "## What this project is\n\nTaskFlow is a **task manager** built with `FastAPI` [S1, S2]. It also has a worker.\n\n- item";
    expect(leadSentence(md)).toBe("TaskFlow is a task manager built with FastAPI.");
  });

  it("returns null when there is no prose paragraph", () => {
    expect(leadSentence("## Heading\n\n- only a list")).toBeNull();
    expect(leadSentence(undefined)).toBeNull();
  });

  it("keeps dots inside names such as main.py", () => {
    expect(leadSentence("The app starts in backend/app/main.py and serves an API.")).toBe(
      "The app starts in backend/app/main.py and serves an API.",
    );
  });
});
