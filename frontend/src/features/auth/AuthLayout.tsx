import React from "react";
import { SlideLink } from "../../components/layout/SlideLink";
import { ThemeToggle } from "../../components/ui/ThemeToggle";

/** Sign-in and sign-up shell: the brand on an ink panel on the left, the form in a rounded box on the right. */
export const AuthLayout: React.FC<{ title: string; subtitle: string; children: React.ReactNode }> = ({
  title,
  subtitle,
  children,
}) => (
  <div className="grid min-h-dvh bg-zinc-50 font-sans text-zinc-900 lg:grid-cols-2">
    {/* Same ink as the landing header, so the slide in from the landing page reads as one surface. */}
    <aside className="keep-light flex flex-col justify-between gap-8 bg-zinc-950 px-6 py-5 text-white lg:px-12 lg:py-10">
      <SlideLink to="/" back className="flex w-fit items-center gap-2.5">
        <img src="/logo-mark-64.png" alt="" className="size-8 object-contain" />
        <span className="text-lg font-bold tracking-tight">RepoGPT</span>
      </SlideLink>
      <div className="hidden max-w-md lg:block">
        <p className="text-4xl font-bold leading-[1.1] tracking-[-0.02em] text-balance">
          Understand any codebase, with exact citations.
        </p>
        <p className="mt-4 text-zinc-300 text-pretty">
          Ask questions in plain English. Every answer names the file and line it came from.
        </p>
      </div>
      <div className="hidden lg:block" />
    </aside>

    <main className="flex items-center justify-center px-4 py-12 lg:px-12">
      {/* The one rounded card in the square world: the user asked for it (DESIGN.md, Shapes). */}
      <div className="w-full max-w-md rounded-[20px] border border-zinc-200 bg-white p-7 sm:p-8">
        <h1 className="text-2xl font-bold tracking-tight text-zinc-950 text-balance">{title}</h1>
        <p className="mt-1 mb-6 text-sm text-zinc-600 text-pretty">{subtitle}</p>
        {children}
      </div>
    </main>

    <ThemeToggle className="fixed top-4 right-4 border-zinc-200 bg-white text-zinc-600 hover:text-zinc-950 hover:border-zinc-400" />
  </div>
);
