import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { AppSettings, ThemeConfig } from "@/types";

const THEMES: Record<string, ThemeConfig> = {
  default: { name: "Default Dark", background: "#0f1117", card: "#1a1d27", accent: "#6366f1" },
  midnight: { name: "Midnight", background: "#020617", card: "#0b1120", accent: "#7c3aed" },
  emerald: { name: "Emerald", background: "#022c22", card: "#064e3b", accent: "#10b981" },
  graphite: { name: "Graphite", background: "#111827", card: "#1f2937", accent: "#3b82f6" },
};

interface SettingsStore extends AppSettings {
  availableThemes: Record<string, ThemeConfig>;
  setTheme: (theme: "dark" | "light" | "system") => void;
  setCustomTheme: (config: ThemeConfig) => void;
  toggleCompactMode: () => void;
  toggleSidebarCollapsed: () => void;
  toggleAnimations: () => void;
  setDefaultChartType: (type: string) => void;
  setQueryTimeout: (timeout: number) => void;
  setResultRowLimit: (limit: number) => void;
  updateNotifications: (updates: Partial<AppSettings["notifications"]>) => void;
}

export const useSettingsStore = create<SettingsStore>()(
  persist(
    (set) => ({
      theme: "dark",
      compactMode: false,
      sidebarCollapsed: false,
      animations: true,
      defaultChartType: "bar",
      queryTimeout: 30,
      resultRowLimit: 100,
      notifications: {
        email: true,
        queryCompletion: true,
        systemAlerts: true,
        weeklySummary: false,
      },
      availableThemes: THEMES,
      setTheme: (theme) => set({ theme }),
      setCustomTheme: (config) => set({ customTheme: config }),
      toggleCompactMode: () => set((s) => ({ compactMode: !s.compactMode })),
      toggleSidebarCollapsed: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      toggleAnimations: () => set((s) => ({ animations: !s.animations })),
      setDefaultChartType: (type) => set({ defaultChartType: type }),
      setQueryTimeout: (timeout) => set({ queryTimeout: timeout }),
      setResultRowLimit: (limit) => set({ resultRowLimit: limit }),
      updateNotifications: (updates) =>
        set((s) => ({ notifications: { ...s.notifications, ...updates } })),
    }),
    { name: "talking-bi-settings" }
  )
);
