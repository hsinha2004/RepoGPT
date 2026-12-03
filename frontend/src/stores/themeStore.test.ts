import { beforeEach, describe, expect, it } from "vitest";
import { initialTheme, useThemeStore } from "./themeStore";

describe("theme store", () => {
  beforeEach(() => {
    localStorage.clear();
    useThemeStore.setState({ theme: "light" });
  });

  it("toggles, marks <html> and remembers the choice", () => {
    useThemeStore.getState().toggle();
    expect(useThemeStore.getState().theme).toBe("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(initialTheme()).toBe("dark");
    useThemeStore.getState().toggle();
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(initialTheme()).toBe("light");
  });
});
