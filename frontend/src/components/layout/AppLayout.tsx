import React, { useState, useEffect } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router";
import {
  FolderGit2,
  ShieldCheck,
  Settings,
  ShieldAlert,
  Search,
  LogOut,
  Menu,
  X,
  Layers,
  MessageSquare,
  FileCode,
  Network,
  GitPullRequest,
  ChevronRight,
  SlidersHorizontal,
} from "lucide-react";
import { useAuthStore } from "../../stores/authStore";
import { useQuery } from "@tanstack/react-query";
import { apiClient, authFetch } from "../../api/client";
import { AnimatePresence, motion } from "motion/react";
import { CommandPalette } from "./CommandPalette";
import { RouteFade } from "./RouteFade";
import { ThemeToggle } from "../ui/ThemeToggle";

export const AppLayout: React.FC = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, logout } = useAuthStore();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);

  // Extract repoId if currently within a repository surface
  const repoMatch = location.pathname.match(/\/app\/repos\/([^/]+)/);
  const currentRepoId = repoMatch ? repoMatch[1] : null;

  // Shares the ["repo", id] cache with the repository pages, so the breadcrumb shows the name, not the ID.
  const { data: currentRepo, isError: currentRepoMissing } = useQuery({
    queryKey: ["repo", currentRepoId],
    queryFn: async () => {
      const res = await apiClient.GET("/api/v1/repos/{repo_id}", {
        params: { path: { repo_id: currentRepoId! } },
      });
      // Throw like the repository pages do: they share this cache entry and show "not found" on error.
      if (res.error) throw new Error("Failed to load repository");
      return res.data;
    },
    enabled: Boolean(currentRepoId),
    retry: 1,
  });
  // The raw ID means nothing to a reader: show a placeholder until the name arrives.
  const currentRepoName = currentRepoMissing
    ? "Not found"
    : ((currentRepo as { display_name?: string } | undefined)?.display_name ?? "…");
  const repoStats = (currentRepo as { stats?: { files_total?: number; loc?: number; symbols?: number } } | undefined)
    ?.stats;

  // Global Ctrl+K / Cmd+K Command Palette listener
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  // Live backend readiness for the header status pill (the session itself is restored by RequireAuth).
  const { data: readiness } = useQuery({
    queryKey: ["health-ready"],
    queryFn: async () => {
      const res = await fetch("/api/v1/health/ready");
      const body = await res.json().catch(() => ({}));
      return { ok: res.ok, status: String(body?.status ?? (res.ok ? "ok" : "down")) };
    },
    refetchInterval: 60_000,
    retry: false,
  });
  const readinessLabel =
    readiness === undefined
      ? "Checking services…"
      : readiness.status === "ok"
        ? "All services ready"
        : readiness.status === "degraded"
          ? "Degraded: LLM offline"
          : "Services unavailable";
  const readinessDot =
    readiness === undefined
      ? "bg-zinc-400"
      : readiness.status === "ok"
        ? "bg-green-700"
        : readiness.status === "degraded"
          ? "bg-amber-500"
          : "bg-red-700";

  const handleLogout = async () => {
    // Revoke the refresh session on the server; otherwise the cookie would silently sign the
    // user back in on the next visit.
    await authFetch("/api/v1/auth/logout", { method: "POST" }).catch(() => undefined);
    logout();
    navigate("/login");
  };

  const navItems = [
    { label: "Repositories", path: "/app", icon: FolderGit2 },
    { label: "Security check", path: "/app/security", icon: ShieldCheck },
    { label: "Settings", path: "/app/settings", icon: Settings },
  ];

  if (user?.role === "admin") {
    navItems.push({ label: "Administration", path: "/app/admin", icon: ShieldAlert });
  }

  const repoNavTabs = currentRepoId
    ? [
        { label: "Overview", path: `/app/repos/${currentRepoId}/overview`, icon: Layers },
        { label: "Chat", path: `/app/repos/${currentRepoId}/chat`, icon: MessageSquare },
        { label: "Files", path: `/app/repos/${currentRepoId}/explorer`, icon: FileCode },
        { label: "File map", path: `/app/repos/${currentRepoId}/graph`, icon: Network },
        { label: "Search", path: `/app/repos/${currentRepoId}/search`, icon: Search },
        { label: "Reviews", path: `/app/repos/${currentRepoId}/reviews`, icon: GitPullRequest },
        { label: "Repository settings", path: `/app/repos/${currentRepoId}/settings`, icon: SlidersHorizontal },
      ]
    : [];

  // Chat, Files and File map fill the window and scroll their own panes; other pages scroll the document.
  const isWorkbenchView = /\/app\/repos\/[^/]+\/(chat|explorer|graph)(\/.*)?$/.test(location.pathname);

  return (
    <div
      className={`${isWorkbenchView ? "h-dvh overflow-clip" : "min-h-dvh"} bg-zinc-50 text-zinc-900 flex font-sans antialiased`}
    >
      {/* Sidebar - Desktop */}
      <aside className="keep-light hidden md:flex w-56 bg-zinc-950 text-white flex-col justify-between shrink-0 sticky top-0 h-dvh">
        <div>
          {/* Brand Logo Header */}
          <div className="h-16 border-b border-zinc-800 px-5 flex items-center justify-between">
            <Link to="/app" className="flex items-center gap-2.5">
              <img
                src="/logo-mark-64.png"
                alt=""
                className="size-8 object-contain shrink-0"
              />
              <div>
                <span className="font-bold text-lg text-white block leading-tight">
                  RepoGPT
                </span>
              </div>
            </Link>
          </div>

          {/* Primary Navigation Links */}
          <nav className="p-3 space-y-0.5">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive =
                item.path === "/app"
                  ? location.pathname === "/app" || location.pathname.startsWith("/app/repos/")
                  : location.pathname.startsWith(item.path);

              return (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`flex items-center gap-3 px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-white text-zinc-950"
                      : "text-zinc-300 hover:bg-zinc-800 hover:text-white"
                  }`}
                >
                  <Icon className={`size-4 ${isActive ? "text-zinc-950" : "text-zinc-400"}`} />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        {/* User Profile & Sign Out Footer */}
        <div className="p-3 border-t border-zinc-800">
          <div className="flex items-center justify-between p-2">
            <div className="flex items-center gap-2.5 overflow-hidden">
              <div className="size-7 bg-white flex items-center justify-center text-xs font-semibold text-zinc-950 shrink-0">
                {user?.name ? user.name[0].toUpperCase() : "U"}
              </div>
              <div className="truncate">
                <p className="text-xs font-medium text-white truncate leading-tight">
                  {user?.name}
                </p>
                <p className="text-[11px] text-zinc-400 truncate">
                  {user?.email}
                </p>
              </div>
            </div>
            <button
              onClick={() => void handleLogout()}
              title="Sign out"
              aria-label="Sign out"
              className="p-1.5 text-zinc-400 hover:text-white hover:bg-zinc-800 transition-colors cursor-pointer"
            >
              <LogOut className="size-3.5" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Header */}
        <header className="h-16 shrink-0 border-b border-zinc-200 bg-white px-3 sm:px-6 flex items-center justify-between gap-3 sticky top-0 z-40">
          <div className="flex items-center gap-2 sm:gap-4 min-w-0">
            <button
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              aria-label="Toggle mobile navigation"
              className="md:hidden p-2 rounded-lg text-zinc-600 hover:text-zinc-950 hover:bg-zinc-100"
            >
              {mobileMenuOpen ? <X className="size-5" /> : <Menu className="size-5" />}
            </button>

            {/* Mobile Brand Logo */}
            <Link to="/app" className="md:hidden flex items-center gap-2.5 shrink-0">
              <img src="/logo-mark-64.png" alt="" className="size-8 object-contain" />
              <span className={`font-bold text-base text-zinc-950 ${currentRepoId ? "sr-only" : ""}`}>RepoGPT</span>
            </Link>

            {/* Breadcrumb / Context */}
            {currentRepoId && (
              <div className="flex items-center gap-2 text-xs min-w-0">
                <Link to="/app" className="hidden sm:inline text-zinc-500 hover:text-zinc-900 transition-colors">
                  Repositories
                </Link>
                <ChevronRight className="hidden sm:block size-3.5 shrink-0 text-zinc-400" />
                <span className="text-zinc-950 font-medium truncate max-w-[150px] sm:max-w-[260px]">
                  {currentRepoName}
                </span>
              </div>
            )}

            {/* Command Palette / Search Trigger Button */}
            <button
              type="button"
              onClick={() => setCommandPaletteOpen(true)}
              aria-label="Search files, functions and pages (Ctrl K)"
              className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-lg border border-zinc-200 bg-zinc-50 hover:bg-zinc-100 hover:border-zinc-300 text-xs text-zinc-500 hover:text-zinc-900 transition-colors cursor-pointer group"
            >
              <Search className="size-3.5 text-zinc-500 group-hover:text-emerald-700 transition-colors" />
              <span>Search files, functions, pages…</span>
              <kbd className="ml-2 font-mono bg-white group-hover:bg-zinc-50 border border-zinc-200 px-1.5 py-0.5 rounded text-[11px] text-zinc-600 shadow-xs transition-colors">
                Ctrl K
              </kbd>
            </button>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <ThemeToggle />
            {/* Mobile Search Button */}
            <button
              type="button"
              onClick={() => setCommandPaletteOpen(true)}
              aria-label="Search files, functions and pages"
              className="sm:hidden p-2 rounded-lg border border-zinc-200 bg-zinc-50 text-zinc-600 hover:text-zinc-950 hover:border-zinc-300 transition-colors cursor-pointer"
            >
              <Search className="size-4" />
            </button>

            {/* Backend readiness, from /api/v1/health/ready */}
            <div
              role="status"
              className="hidden lg:flex items-center gap-2 text-xs text-zinc-600"
            >
              <span aria-hidden="true" className={`size-2 ${readinessDot}`} />
              <span className="font-medium">{readinessLabel}</span>
            </div>
          </div>
        </header>

        {/* Repository Context Sub-Navigation Tabs */}
        {currentRepoId && (
          <div className="border-b-2 border-zinc-950 bg-white px-3 sm:px-6 shrink-0 overflow-x-auto flex">
            {repoNavTabs.map((tab) => {
              const TabIcon = tab.icon;
              const isActive =
                location.pathname === tab.path || location.pathname.startsWith(`${tab.path}/`);
              return (
                <Link
                  key={tab.path}
                  to={tab.path}
                  aria-current={isActive ? "page" : undefined}
                  className={`flex items-center gap-2 px-3.5 py-2.5 text-[13px] font-medium transition-colors whitespace-nowrap ${
                    isActive ? "bg-zinc-950 text-white" : "text-zinc-700 hover:bg-zinc-100 hover:text-zinc-950"
                  }`}
                >
                  <TabIcon className={`size-3.5 ${isActive ? "text-white" : "text-zinc-500"}`} />
                  <span>{tab.label}</span>
                </Link>
              );
            })}
          </div>
        )}

        {/* Specimen strip: the repository's name in pixel type over its real counts. */}
        {currentRepoId && !currentRepoMissing && !location.pathname.endsWith("/overview") && (
          <div className="hidden md:flex items-baseline gap-4 shrink-0 border-b border-zinc-200 bg-zinc-50 px-6 py-3">
            <span className="font-semibold text-[32px] leading-none text-zinc-950">{currentRepoName}</span>
            {repoStats && (
              <span className="text-xs text-zinc-600 tabular-nums">
                {(repoStats.files_total ?? 0).toLocaleString()} files · {(repoStats.loc ?? 0).toLocaleString()} lines ·{" "}
                {(repoStats.symbols ?? 0).toLocaleString()} functions and classes
              </span>
            )}
            {/* Pages put their strip actions here (Chat: Export chat). */}
            <div id="strip-actions" className="ml-auto flex items-center gap-2" />
          </div>
        )}

        {/* Mobile Navigation Drawer */}
        <AnimatePresence initial={false}>
          {mobileMenuOpen && (
            <motion.div
              key="mobile-menu"
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
              className="md:hidden overflow-hidden border-b border-zinc-200 bg-white"
            >
              <div className="p-4 space-y-3">
            <div className="flex items-center gap-3 px-2 py-1 border-b border-zinc-200 pb-3 mb-2">
              <img src="/logo-mark-64.png" alt="" className="size-8 object-contain" />
              <div>
                <span className="font-bold text-base text-zinc-950 block leading-tight">RepoGPT</span>
              </div>
            </div>
            <nav className="space-y-1">
              {navItems.map((item) => (
                <Link
                  key={item.path}
                  to={item.path}
                  onClick={() => setMobileMenuOpen(false)}
                  className="flex items-center gap-3 px-3 py-2 text-sm text-zinc-600 hover:bg-zinc-100 hover:text-zinc-950"
                >
                  <item.icon className="w-4 h-4" />
                  <span>{item.label}</span>
                </Link>
              ))}
            </nav>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Main Content Area */}
        <main
          className={`flex-1 ${
            isWorkbenchView ? "min-h-0 flex flex-col overflow-clip" : "p-4 sm:p-6 md:p-8"
          }`}
        >
          {currentRepoMissing ? (
            // One place for every repository page (Overview, Chat, Files, File map, Search, Reviews…).
            <div role="alert" className="mx-auto max-w-md px-4 py-24 text-center">
              <h1 className="text-lg font-semibold text-zinc-950">Repository not found</h1>
              <p className="mt-1.5 text-sm text-zinc-600 text-pretty">
                It may have been deleted, or you don't have access to it.
              </p>
              <Link
                to="/app"
                className="mt-5 inline-flex bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800"
              >
                Back to repositories
              </Link>
            </div>
          ) : (
            <RouteFade
              // Same page with a different chat open: no fade.
              routeKey={location.pathname.split("/").slice(0, 5).join("/")}
              className={isWorkbenchView ? "flex-1 min-h-0 flex flex-col" : undefined}
            >
              <Outlet />
            </RouteFade>
          )}
        </main>

        {/* Command Palette Modal */}
        <CommandPalette
          isOpen={commandPaletteOpen}
          onClose={() => setCommandPaletteOpen(false)}
          currentRepoId={currentRepoId}
        />
      </div>
    </div>
  );
};
