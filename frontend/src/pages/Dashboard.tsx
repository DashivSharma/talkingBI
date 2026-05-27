import { useEffect, useState } from "react";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { biApi } from "@/services/api";
import { useDashboardStore } from "@/store/dashboardStore";
import { Sparkles, BarChart3, TrendingUp, RefreshCcw, LayoutDashboard, Database, Star, Trash2 } from "lucide-react";
import {
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  AreaChart,
  Area,
  PieChart,
  Pie,
  Cell
} from "recharts";
import { useAuthStore } from "@/store/authStore";
import { useToast } from "@/components/ui/use-toast";

const CHART_COLORS = ["hsl(198, 100%, 41%)", "hsl(24, 100%, 50%)", "hsl(172, 100%, 30%)", "hsl(312, 44%, 56%)"];

const Dashboard = () => {
  const { dashboard, setDashboard, pinnedCharts, setPinnedCharts, removePinnedChart } = useDashboardStore();
  const { organization } = useAuthStore();
  const [isLoading, setIsLoading] = useState(!dashboard);
  const [phase, setPhase] = useState("Analyzing Schema...");
  const { toast } = useToast();

  const fetchPinnedCharts = async () => {
    try {
      const res = await biApi.getPinnedCharts();
      setPinnedCharts(res.data);
    } catch (e) {
      console.error(e);
    }
  };

  const handleUnpin = async (id: number) => {
    try {
      await biApi.unpinChart(id);
      removePinnedChart(id);
      toast({ title: "Unpinned", description: "Chart removed from dashboard" });
    } catch (e) {
      console.error(e);
    }
  };

  const generateAutoDashboard = async () => {
    setIsLoading(true);
    setPhase("Analyzing Schema...");
    try {
      setTimeout(() => setPhase("Predicting KPIs..."), 3000);
      setTimeout(() => setPhase("Executing Queries..."), 6000);
      const res = await biApi.generateDashboard();
      setDashboard(res.data);
    } catch (err) {
      console.error(err);
      toast({
        title: "Generation Failed",
        description: "Could not generate AI dashboard. Ensure you have a connected data source.",
        variant: "destructive"
      });
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchPinnedCharts();
    if (!dashboard) {
      generateAutoDashboard();
    }
  }, []);

  if (isLoading) {
    return (
      <DashboardLayout>
        <div className="flex flex-col items-center justify-center min-h-[70vh] space-y-6">
          <div className="relative">
            <div className="h-20 w-20 bg-primary/10 rounded-full flex items-center justify-center animate-pulse">
              <Sparkles className="h-8 w-8 text-primary animate-spin" style={{ animationDuration: '3s' }} />
            </div>
            <div className="absolute inset-0 border-t-2 border-primary rounded-full animate-spin" style={{ animationDuration: '1.5s' }} />
          </div>
          <div className="text-center space-y-2">
            <h2 className="text-xl font-semibold text-foreground">Auto-Designing Dashboard</h2>
            <p className="text-sm text-muted-foreground animate-pulse">{phase}</p>
          </div>
        </div>
      </DashboardLayout>
    );
  }

  if (!dashboard) {
    return (
      <DashboardLayout>
        <div className="flex flex-col items-center justify-center min-h-[70vh] space-y-4">
          <Database className="h-12 w-12 text-muted-foreground/30" />
          <p className="text-muted-foreground">No data source connected.</p>
        </div>
      </DashboardLayout>
    );
  }

  return (
    <DashboardLayout>
      <div className="space-y-6 max-w-[1600px] animate-fade-in pb-12">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="space-y-1">
            <h1 className="text-2xl font-bold tracking-tight text-foreground flex items-center gap-2">
              <LayoutDashboard className="h-6 w-6 text-primary" />
              {organization?.name || "Corporate"} Overview
            </h1>
            <p className="text-sm text-muted-foreground">
              AI-generated snapshot of your business performance.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 bg-secondary rounded-lg px-3 py-1.5 text-sm border border-border">
              <span className="font-medium text-secondary-foreground text-xs">YTD</span>
            </div>
            <div className="flex items-center gap-2 bg-secondary rounded-lg px-3 py-1.5 text-sm border border-border">
              <span className="font-medium text-secondary-foreground text-xs">Month</span>
            </div>
            <button 
              onClick={generateAutoDashboard}
              className="p-2 border border-border rounded-lg bg-card hover:bg-muted text-muted-foreground"
            >
              <RefreshCcw className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* KPIs row */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {dashboard.kpis.map((kpi, i) => (
            <div key={i} className="glass-card p-5 relative overflow-hidden group">
              <div className="flex justify-between items-start">
                <div>
                  <p className="text-xs font-medium text-muted-foreground uppercase tracking-wider mb-2">
                    {kpi.title}
                  </p>
                  <p className="text-3xl font-bold text-foreground">
                    {typeof kpi.value === "number" ? (
                      kpi.value > 1000 ? `${(kpi.value / 1000).toFixed(1)}K` : kpi.value
                    ) : kpi.value}
                  </p>
                </div>
              </div>
              <div className="absolute -bottom-2 -left-2 -right-2 h-16 opacity-30 group-hover:opacity-60 transition-opacity">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={[
                    { val: kpi.value * 0.8 }, { val: kpi.value * 1.1 }, 
                    { val: kpi.value * 0.9 }, { val: kpi.value * 1.2 }, 
                    { val: kpi.value }
                  ]}>
                    <Area type="monotone" dataKey="val" stroke={CHART_COLORS[0]} fill={CHART_COLORS[0]} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          ))}
        </div>

        {/* Pinned Charts Section */}
        {pinnedCharts.length > 0 && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
              <Star className="h-5 w-5 text-yellow-500 fill-yellow-500" />
              Pinned Insights
            </h2>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {pinnedCharts.map((pinned) => (
                <div key={pinned.id} className="glass-card p-5 space-y-4 border-l-4 border-l-yellow-500">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-bold text-foreground">{pinned.title}</h3>
                    <button 
                       onClick={() => handleUnpin(pinned.id)}
                       className="text-muted-foreground hover:text-destructive transition-colors"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                  <div className="h-[250px]">
                    <RenderChart chart={pinned.chart_spec} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="h-px bg-border my-8" />
        <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
          <Sparkles className="h-5 w-5 text-primary" />
          AI Generated Insights
        </h2>

        {/* Charts Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {dashboard.charts.map((chart, i) => {
            const isLarge = chart.chart_type === "line" || dashboard.charts.length <= 2;
            
            // Recharts fallback: if chart.y_axis is missing, try to find the first numeric column
            let yKey = chart.y_axis;
            if (chart.data && chart.data.length > 0 && !chart.data[0][yKey]) {
              const keys = Object.keys(chart.data[0]);
              const firstNumeric = keys.find(k => typeof chart.data[0][k] === 'number' && k !== chart.x_axis);
              if (firstNumeric) yKey = firstNumeric;
            }

            return (
              <div key={i} className={`glass-card p-5 space-y-4 ${isLarge ? 'lg:col-span-2' : 'lg:col-span-1'}`}>
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-foreground">{chart.title}</h3>
                  <button className="text-muted-foreground hover:text-foreground">
                    <BarChart3 className="h-4 w-4" />
                  </button>
                </div>
                <div className="h-[250px]">
                  <RenderChart chart={chart} />
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </DashboardLayout>
  );
};

const RenderChart = ({ chart }: { chart: any }) => {
  // Recharts fallback: if chart.y_axis is missing, try to find the first numeric column
  let yKey = chart.y_axis;
  if (chart.data && chart.data.length > 0 && !chart.data[0][yKey]) {
    const keys = Object.keys(chart.data[0]);
    const firstNumeric = keys.find(k => typeof chart.data[0][k] === 'number' && k !== chart.x_axis);
    if (firstNumeric) yKey = firstNumeric;
  }

  const color = "hsl(198, 100%, 41%)";

  return (
    <ResponsiveContainer width="100%" height="100%">
      {chart.chart_type === "line" ? (
        <LineChart data={chart.data} margin={{ top: 5, right: 5, bottom: 5, left: 5 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
          <XAxis dataKey={chart.x_axis} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} tickLine={false} axisLine={false} />
          <YAxis tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} tickLine={false} axisLine={false} />
          <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, border: "none", boxShadow: "0 4px 20px rgba(0,0,0,0.08)" }} />
          <Line type="monotone" dataKey={yKey} stroke={color} strokeWidth={3} dot={false} activeDot={{ r: 6 }} />
        </LineChart>
      ) : chart.chart_type === "pie" ? (
        <PieChart>
          <Pie data={chart.data} dataKey={yKey} nameKey={chart.x_axis} cx="50%" cy="50%" innerRadius={60} outerRadius={80} paddingAngle={5}>
            {chart.data.map((_: any, idx: number) => <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />)}
          </Pie>
          <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, border: "none", boxShadow: "0 4px 20px rgba(0,0,0,0.08)" }} />
        </PieChart>
      ) : (
        <BarChart data={chart.data} margin={{ top: 5, right: 5, bottom: 5, left: 5 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
          <XAxis dataKey={chart.x_axis} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} tickLine={false} axisLine={false} />
          <YAxis tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} tickLine={false} axisLine={false} />
          <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, border: "none", boxShadow: "0 4px 20px rgba(0,0,0,0.08)" }} cursor={{ fill: 'rgba(0,0,0,0.02)' }} />
          <Bar dataKey={yKey} radius={[4, 4, 0, 0]}>
            {chart.data?.map((_: any, idx: number) => (
              <Cell key={`cell-${idx}`} fill={CHART_COLORS[0]} />
            ))}
          </Bar>
        </BarChart>
      )}
    </ResponsiveContainer>
  );
};

export default Dashboard;
