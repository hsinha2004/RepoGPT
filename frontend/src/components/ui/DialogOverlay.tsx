import React, { useEffect, useRef } from "react";

const FOCUSABLE =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

interface DialogOverlayProps {
  /** Accessible name announced when the dialog opens. */
  label: string;
  onClose: () => void;
  className?: string;
  /** Set to false when the caller animates the dialog itself. */
  animate?: boolean;
  children: React.ReactNode;
}

/**
 * Modal backdrop with dialog semantics: role="dialog" + aria-modal, Escape closes, focus moves
 * into the dialog on open, Tab stays inside it, and focus returns to the trigger on close.
 */
export const DialogOverlay: React.FC<DialogOverlayProps> = ({ label, onClose, className, animate = true, children }) => {
  const ref = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    const previouslyFocused = document.activeElement as HTMLElement | null;
    const root = ref.current;
    const focusables = () =>
      root ? Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((el) => el.offsetParent !== null) : [];

    // Prefer the first form field, else the first control, else the dialog itself.
    const first =
      root?.querySelector<HTMLElement>("input:not([type=hidden]), textarea, select") ?? focusables()[0] ?? root;
    first?.focus();

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        onCloseRef.current();
        return;
      }
      if (e.key !== "Tab") return;
      const items = focusables();
      if (items.length === 0) {
        e.preventDefault();
        return;
      }
      const firstItem = items[0];
      const lastItem = items[items.length - 1];
      if (e.shiftKey && document.activeElement === firstItem) {
        e.preventDefault();
        lastItem.focus();
      } else if (!e.shiftKey && document.activeElement === lastItem) {
        e.preventDefault();
        firstItem.focus();
      }
    };

    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      previouslyFocused?.focus?.();
    };
  }, []);

  return (
    <div ref={ref} role="dialog" aria-modal="true" aria-label={label} tabIndex={-1} className={animate ? `animate-fade-in [&>*]:animate-pop-in ${className ?? ""}` : className}>
      {children}
    </div>
  );
};
