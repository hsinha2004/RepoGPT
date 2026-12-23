import React from "react";
import { QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { Toaster } from "sonner";
import { queryClient } from "../api/queryClient";
import { useThemeStore } from "../stores/themeStore";

export const AppProviders: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const theme = useThemeStore((s) => s.theme);
  return (
    // reducedMotion="user": JS-driven animations honour the OS "reduce motion" setting.
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={queryClient}>
        {children}
        <Toaster position="bottom-right" richColors theme={theme} />
      </QueryClientProvider>
    </MotionConfig>
  );
};
