import React from "react";
import { Moon, Sun } from "lucide-react";
import { useThemeStore } from "../../stores/themeStore";

/** `className` replaces the default colours and placement, e.g. on a black header. */
export const ThemeToggle: React.FC<{ className?: string }> = ({
  className = "border-zinc-200 text-zinc-600 hover:text-zinc-950 hover:border-zinc-400",
}) => {
  const { theme, toggle } = useThemeStore();
  const dark = theme === "dark";
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label="Dark mode"
      aria-pressed={dark}
      title={dark ? "Switch to light mode" : "Switch to dark mode"}
      className={`p-2 border transition-colors cursor-pointer ${className}`}
    >
      {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
    </button>
  );
};
