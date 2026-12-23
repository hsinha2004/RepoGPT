/** How answers are shown: code, safe links, and citation tags as chips. */
export const chatMarkdownComponents = {
  code({ className: _className, children, ...props }: any) {
    return (
      <code
        className="rounded bg-zinc-100 border border-zinc-200 px-1 py-0.5 font-mono text-[11px] text-zinc-800"
        {...props}
      >
        {children}
      </code>
    );
  },
  a({ href, children, ...props }: any) {
    if (typeof href === "string" && href.startsWith("#cite-")) {
      const id = href.slice("#cite-".length);
      return (
        <a
          href={`#source-${id}`}
          data-cite={id}
          aria-label={`Show source ${id}`}
          className="mx-0.5 inline-block bg-emerald-700 px-1 align-baseline font-mono text-[11px] font-semibold text-white hover:bg-emerald-900"
        >
          {children}
        </a>
      );
    }
    const isSafe =
      href &&
      (href.startsWith("https://") ||
        href.startsWith("http://") ||
        href.startsWith("/") ||
        href.startsWith("#"));
    if (!isSafe) {
      return <span>{children}</span>;
    }
    const isExternal = href.startsWith("http://") || href.startsWith("https://");
    return (
      <a
        href={href}
        target={isExternal ? "_blank" : undefined}
        rel={isExternal ? "noopener noreferrer nofollow" : undefined}
        className="text-emerald-700 underline font-medium hover:text-emerald-700"
        {...props}
      >
        {children}
      </a>
    );
  },
};
