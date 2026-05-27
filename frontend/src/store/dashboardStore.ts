import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { ChartSpec } from "@/types";

export interface DashboardKPI {
  title: string;
  value: number;
}

export interface DashboardWidget {
  title: string;
  chart_type: string;
  x_axis: string;
  y_axis: string;
  data: any[];
}

export interface DashboardData {
  kpis: DashboardKPI[];
  charts: DashboardWidget[];
}

interface DashboardStore {
  dashboard: DashboardData | null;
  pinnedCharts: any[];
  setDashboard: (data: DashboardData | null) => void;
  setPinnedCharts: (charts: any[]) => void;
  addPinnedChart: (chart: any) => void;
  removePinnedChart: (id: number) => void;
  clearDashboard: () => void;
}

export const useDashboardStore = create<DashboardStore>()(
  persist(
    (set) => ({
      dashboard: null,
      pinnedCharts: [],
      setDashboard: (data) => set({ dashboard: data }),
      setPinnedCharts: (charts) => set({ pinnedCharts: charts }),
      addPinnedChart: (chart) => set((s) => ({ pinnedCharts: [chart, ...s.pinnedCharts] })),
      removePinnedChart: (id) => set((s) => ({ pinnedCharts: s.pinnedCharts.filter(c => c.id !== id) })),
      clearDashboard: () => set({ dashboard: null, pinnedCharts: [] }),
    }),
    {
      name: "talkingbi-generated-dashboard",
    }
  )
);
