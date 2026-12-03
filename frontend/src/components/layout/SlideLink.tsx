import React, { useLayoutEffect } from "react";
import { Link, useLocation, useNavigate, type LinkProps } from "react-router";

// The router renders inside startTransition, so the slide waits for this commit signal before it
// captures the new page.
let committed: (() => void) | null = null;

/** Call once, inside the router: tells a running slide that the new page has rendered. */
export const usePageCommit = () => {
  const { pathname } = useLocation();
  useLayoutEffect(() => {
    committed?.();
    committed = null;
  }, [pathname]);
};

/**
 * A Link that slides the whole page sideways (View Transitions API, styled in index.css under
 * `[data-slide]`). `back` slides the other way. Where the API or motion is off, it is a plain Link.
 */
export const SlideLink: React.FC<LinkProps & { to: string; back?: boolean }> = ({
  to,
  back,
  onClick,
  ...rest
}) => {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  return (
    <Link
      to={to}
      {...rest}
      onClick={(e) => {
        onClick?.(e);
        if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
        if (to === pathname || !document.startViewTransition) return;
        if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
        e.preventDefault();
        const root = document.documentElement;
        root.dataset.slide = back ? "back" : "forward";
        const t = document.startViewTransition(
          () =>
            new Promise<void>((resolve) => {
              committed = resolve;
              navigate(to);
              window.scrollTo({ top: 0, behavior: "instant" });
            }),
        );
        t.finished.finally(() => delete root.dataset.slide);
      }}
    />
  );
};
