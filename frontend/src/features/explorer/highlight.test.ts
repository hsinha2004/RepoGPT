import { describe, expect, it } from "vitest";
import { grammarFor, highlight } from "./highlight";

describe("code colours", () => {
  it("picks the grammar from the file name first, then from the language", () => {
    expect(grammarFor("src/App.tsx", "typescript")).toBe("tsx");
    expect(grammarFor("a/style.scss", "css")).toBe("scss");
    expect(grammarFor("Dockerfile", "dockerfile")).toBe("dockerfile");
    expect(grammarFor("LICENSE", "generic")).toBeNull();
    expect(grammarFor("src/constructor", "generic")).toBeNull();
  });

  it.each([
    ["python", "def add(a, b):\n    return a + b  # sum\n"],
    ["tsx", 'const A = () => <p className="x">hi</p>;\n'],
    ["csharp", "public class A { int B => 1; }"],
    ["php", '<?php function a() { return "x"; }'],
    ["ruby", 'def a\n  "x #{1}"\nend'],
    ["rust", "fn main() { let x: u8 = 1; }"],
    ["cpp", "template <typename T> T a(T b) { return b; }"],
    ["shell", 'if [ -f "$A" ]; then echo hi; fi'],
    ["dockerfile", "FROM python:3.12\nRUN pip install x"],
    ["yaml", "a:\n  - b: 1"],
    ["markdown", "# Title\n\n`code`"],
  ])("colours %s without changing the text", async (grammar, code) => {
    const lines = await highlight(code, grammar);
    expect(lines!.map((line) => line.map((t) => t.content).join("")).join("\n")).toBe(code);
    expect(new Set(lines!.flat().map((t) => t.color)).size).toBeGreaterThan(1);
  });

  it("leaves very long files as plain text", async () => {
    expect(await highlight("x = 1\n".repeat(50_000), "python")).toBeNull();
  });
});
