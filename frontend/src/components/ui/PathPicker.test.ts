import { expect, it } from "vitest";
import { matchPaths } from "./PathPicker";

const files = ["src/auth/login.py", "src/auth/tokens.py", "tests/test_auth.py", "README.md"];

it("offers folders first when they match, then files", () => {
  expect(matchPaths(files, "auth", true)).toEqual(["src/auth/", "src/auth/login.py", "src/auth/tokens.py", "tests/test_auth.py"]);
  expect(matchPaths(files, "auth", false)).not.toContain("src/auth/");
});

it("ignores upper case and spaces, and offers nothing without text", () => {
  expect(matchPaths(files, " readme ", true)).toEqual(["README.md"]);
  expect(matchPaths(files, "  ", true)).toEqual([]);
});
