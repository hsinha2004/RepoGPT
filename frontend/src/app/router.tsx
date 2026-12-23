import React, { Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router";
import { RouteFade } from "../components/layout/RouteFade";
import { usePageCommit } from "../components/layout/SlideLink";
import { AppLayout } from "../components/layout/AppLayout";
import { RequireAuth } from "./RequireAuth";
import { LandingPage } from "../features/landing/LandingPage";
import { LoginPage } from "../features/auth/LoginPage";
import { RegisterPage } from "../features/auth/RegisterPage";
import { ForgotPasswordPage, ResetPasswordPage } from "../features/auth/PasswordPages";
import { DashboardPage } from "../features/repos/DashboardPage";
import { NotFoundPage } from "../features/not-found/NotFoundPage";

// Lazy-loaded routes for performance & code-splitting (§11, §20)
const OverviewPage = React.lazy(() =>
  import("../features/overview/OverviewPage").then((m) => ({ default: m.OverviewPage }))
);
const ChatPage = React.lazy(() =>
  import("../features/chat/ChatPage").then((m) => ({ default: m.ChatPage }))
);
const SharedChatPage = React.lazy(() =>
  import("../features/chat/SharedChatPage").then((m) => ({ default: m.SharedChatPage }))
);
const ExplorerPage = React.lazy(() =>
  import("../features/explorer/ExplorerPage").then((m) => ({ default: m.ExplorerPage }))
);
const GraphPage = React.lazy(() =>
  import("../features/graph/GraphPage").then((m) => ({ default: m.GraphPage }))
);
const SearchPage = React.lazy(() =>
  import("../features/search/SearchPage").then((m) => ({ default: m.SearchPage }))
);
const ReviewsPage = React.lazy(() =>
  import("../features/reviews/ReviewsPage").then((m) => ({ default: m.ReviewsPage }))
);
const SecurityPage = React.lazy(() =>
  import("../features/security/SecurityPage").then((m) => ({ default: m.SecurityPage }))
);
const SettingsPage = React.lazy(() =>
  import("../features/settings/SettingsPage").then((m) => ({ default: m.SettingsPage }))
);
const RepoSettingsPage = React.lazy(() =>
  import("../features/repo-settings/RepoSettingsPage").then((m) => ({ default: m.RepoSettingsPage }))
);
const AdminPage = React.lazy(() =>
  import("../features/admin/AdminPage").then((m) => ({ default: m.AdminPage }))
);

// Shown only if loading takes over 200ms, so fast page switches don't flash a spinner.
const RouteLoadingFallback = () => (
  <div className="flex h-[calc(100vh-4rem)] w-full items-center justify-center bg-zinc-50 [animation:fade-in_150ms_ease-out_200ms_both]">
    <div className="flex flex-col items-center gap-3">
      <div className="h-6 w-6 animate-spin rounded-full border-2 border-emerald-600 border-t-transparent" />
      <span className="font-mono text-xs text-zinc-500">Loading view...</span>
    </div>
  </div>
);

export const AppRouter: React.FC = () => (
  <BrowserRouter>
    <AppRoutes />
  </BrowserRouter>
);

const AppRoutes: React.FC = () => {
  const { pathname } = useLocation();
  usePageCommit();
  // Landing, sign-in and sign-up fade into each other; inside /app, AppLayout fades only the page.
  return (
    <RouteFade routeKey={pathname.startsWith("/app") ? "/app" : pathname}>
      <Routes>
        {/* Public Routes */}
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route
          path="/shared/:token"
          element={
            <Suspense fallback={<RouteLoadingFallback />}>
              <SharedChatPage />
            </Suspense>
          }
        />

        {/* Authenticated Application Shell */}
        <Route
          path="/app"
          element={
            <RequireAuth>
              <AppLayout />
            </RequireAuth>
          }
        >
          <Route index element={<DashboardPage />} />
          <Route
            path="repos/:repoId/overview"
            element={
              <Suspense fallback={<RouteLoadingFallback />}>
                <OverviewPage />
              </Suspense>
            }
          />
          <Route
            path="repos/:repoId/chat"
            element={
              <Suspense fallback={<RouteLoadingFallback />}>
                <ChatPage />
              </Suspense>
            }
          />
          <Route
            path="repos/:repoId/chat/:conversationId"
            element={
              <Suspense fallback={<RouteLoadingFallback />}>
                <ChatPage />
              </Suspense>
            }
          />
          <Route
            path="repos/:repoId/explorer"
            element={
              <Suspense fallback={<RouteLoadingFallback />}>
                <ExplorerPage />
              </Suspense>
            }
          />
          <Route
            path="repos/:repoId/graph"
            element={
              <Suspense fallback={<RouteLoadingFallback />}>
                <GraphPage />
              </Suspense>
            }
          />
          <Route
            path="repos/:repoId/search"
            element={
              <Suspense fallback={<RouteLoadingFallback />}>
                <SearchPage />
              </Suspense>
            }
          />
          <Route
            path="repos/:repoId/reviews"
            element={
              <Suspense fallback={<RouteLoadingFallback />}>
                <ReviewsPage />
              </Suspense>
            }
          />
          <Route
            path="repos/:repoId/settings"
            element={
              <Suspense fallback={<RouteLoadingFallback />}>
                <RepoSettingsPage />
              </Suspense>
            }
          />
          <Route
            path="security"
            element={
              <Suspense fallback={<RouteLoadingFallback />}>
                <SecurityPage />
              </Suspense>
            }
          />
          {/* The old Evaluation page became the Security check. */}
          <Route path="evaluation/*" element={<Navigate to="/app/security" replace />} />
          <Route
            path="settings"
            element={
              <Suspense fallback={<RouteLoadingFallback />}>
                <SettingsPage />
              </Suspense>
            }
          />
          <Route
            path="admin"
            element={
              <Suspense fallback={<RouteLoadingFallback />}>
                <AdminPage />
              </Suspense>
            }
          />
          <Route path="*" element={<NotFoundPage inApp />} />
        </Route>

        {/* Catch-all */}
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </RouteFade>
  );
};
