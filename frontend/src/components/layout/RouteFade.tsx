import React, { useEffect, useRef } from "react";
import { animate, useReducedMotion } from "motion/react";

/**
 * Fades its content in whenever `routeKey` changes (DESIGN.md: an arriving page fades and rises
 * 6px, 320ms). It animates the wrapper in place instead of remounting, so page state (a chat
 * stream, a scroll position) survives the transition.
 */
export const RouteFade: React.FC<{
  routeKey: string;
  className?: string;
  children: React.ReactNode;
}> = ({ routeKey, className, children }) => {
  const ref = useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion();
  useEffect(() => {
    // A SlideLink navigation already moves the whole page; fading too would double up.
    if (!ref.current || document.documentElement.dataset.slide) return;
    const controls = animate(
      ref.current,
      reduce ? { opacity: [0, 1] } : { opacity: [0, 1], y: [6, 0] },
      { duration: 0.32, ease: [0.33, 1, 0.68, 1] },
    );
    // Clear the transform afterwards so fixed/sticky children inside are positioned as before.
    controls.then(() => ref.current?.style.removeProperty("transform"));
    return () => controls.stop();
  }, [routeKey, reduce]);
  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  );
};
