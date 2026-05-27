import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { User, Organization } from "@/types";

interface AuthStore {
  user: User | null;
  organization: Organization | null;
  token: string | null;
  isAuthenticated: boolean;
  setAuth: (user: User, organization: Organization, token: string) => void;
  logout: () => void;
  updateUser: (user: Partial<User>) => void;
  updateOrganization: (org: Partial<Organization>) => void;
}

export const useAuthStore = create<AuthStore>()(
  persist(
    (set) => ({
      user: null,
      organization: null,
      token: null,
      isAuthenticated: false,
      setAuth: (user, organization, token) =>
        set({ user, organization, token, isAuthenticated: true }),
      logout: () =>
        set({ user: null, organization: null, token: null, isAuthenticated: false }),
      updateUser: (updates) =>
        set((state) => ({
          user: state.user ? { ...state.user, ...updates } : null,
        })),
      updateOrganization: (updates) =>
        set((state) => ({
          organization: state.organization ? { ...state.organization, ...updates } : null,
        })),
    }),
    { name: "talking-bi-auth" }
  )
);
