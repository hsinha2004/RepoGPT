import { create } from "zustand";
import { setAccessToken } from "../api/client";
import { queryClient } from "../api/queryClient";

export interface User {
  id: string;
  email: string;
  name: string;
  role: "user" | "admin";
  is_active: boolean;
  must_change_password?: boolean;
  api_token_last4?: string | null;
  github?: {
    id?: number;
    login?: string;
    avatar_url?: string;
  };
}

interface AuthState {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  setUser: (user: User | null) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  isAuthenticated: false,
  isLoading: true,
  setUser: (user) => {
    // The next person on this computer must not see the previous one's repositories and chats.
    if (user?.id !== get().user?.id) queryClient.clear();
    set({ user, isAuthenticated: !!user, isLoading: false });
  },
  logout: () => {
    setAccessToken(null);
    queryClient.clear();
    set({ user: null, isAuthenticated: false, isLoading: false });
  },
}));
