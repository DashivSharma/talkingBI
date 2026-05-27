import { useState, useEffect } from "react";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { StatusBadge } from "@/components/StatusBadge";
import { EmptyState } from "@/components/LoadingStates";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { History as HistoryIcon, Search, Download, ChevronDown, ChevronRight, MessageSquare, Calendar, Clock, LayoutDashboard, Plus } from "lucide-react";
import { historyApi, biApi } from "@/services/api";
import { cn } from "@/lib/utils";
import { toast } from "sonner";
import {
  LineChart,
  Line,
  BarChart,
  Bar,
  PieChart,
  Pie,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";

const CHART_COLORS = ["#6366f1", "#10b981", "#7c3aed", "#f59e0b", "#ef4444", "#06b6d4"];

const QueryHistory = () => {
  const [search, setSearch] = useState("");
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [historyItems, setHistoryItems] = useState<any[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  const fetchHistory = async () => {
    setIsLoading(true);
    try {
      const res = await historyApi.list({ limit: 100 });
      setHistoryItems(res.data);
    } catch (e) {
      console.error("Failed to fetch history", e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchHistory();
  }, []);

  const filtered = historyItems.filter((h) =>
    h.natural_language_query.toLowerCase().includes(search.toLowerCase())
  );

  const handleExport = () => {
    const blob = new Blob([JSON.stringify(filtered, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "query-history.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <DashboardLayout>
      <div className="space-y-6 max-w-6xl animate-fade-in pb-20">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-foreground flex items-center gap-2">
               <HistoryIcon className="h-6 w-6 text-primary" />
               Query History
            </h1>
            <p className="text-sm text-muted-foreground mt-1">Browse and re-open your analytical dashboards</p>
          </div>
          <div className="flex items-center gap-3">
            <Button variant="outline" size="sm" className="border-border text-foreground" onClick={fetchHistory}>
              Refresh
            </Button>
            <Button variant="outline" size="sm" className="border-border text-foreground" onClick={handleExport}>
              <Download className="h-4 w-4 mr-2" /> Export
            </Button>
          </div>
        </div>

        <div className="relative max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search your history..."
            className="pl-9 bg-muted/50 border-border"
          />
        </div>

        {isLoading ? (
           <div className="py-20 text-center space-y-4">
              <div className="h-10 w-10 border-2 border-primary border-t-transparent rounded-full animate-spin mx-auto" />
              <p className="text-sm text-muted-foreground">Loading your history...</p>
           </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={<HistoryIcon className="h-8 w-8" />}
            title="No history found"
            description="Start by asking a question in Ask AI"
          />
        ) : (
          <div className="space-y-4">
             {filtered.map((item) => (
                <HistoryRow 
                   key={item.id} 
                   item={item} 
                   isExpanded={expandedId === item.id}
                   onToggle={() => setExpandedId(expandedId === item.id ? null : item.id)}
                />
             ))}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
};

const HistoryRow = ({ item, isExpanded, onToggle }: { item: any, isExpanded: boolean, onToggle: () => void }) => {
  const result = typeof item.insights_json === 'string' ? JSON.parse(item.insights_json) : item.insights_json;
  const hasResult = result && (result.answer || result.chart_specs);

  return (
    <div className={cn(
      "border border-border rounded-xl overflow-hidden bg-card/50 transition-all",
      isExpanded ? "border-primary/50 ring-1 ring-primary/20 bg-card" : "hover:border-primary/30"
    )}>
      <div 
        className="flex items-center justify-between p-4 cursor-pointer"
        onClick={onToggle}
      >
        <div className="flex items-center gap-4 flex-1 min-w-0">
          <div className={cn(
             "h-9 w-9 rounded-lg flex items-center justify-center shrink-0",
             isExpanded ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground"
          )}>
            <MessageSquare className="h-4.5 w-4.5" />
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-semibold text-foreground truncate">{item.natural_language_query}</h3>
            <div className="flex items-center gap-3 mt-1 text-[10px] text-muted-foreground font-medium uppercase tracking-wider">
               <span className="flex items-center gap-1"><Calendar className="h-3 w-3" /> {new Date(item.created_at).toLocaleDateString()}</span>
               <span className="flex items-center gap-1"><Clock className="h-3 w-3" /> {new Date(item.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
               <StatusBadge status={item.execution_status === 'succeeded' ? 'success' : 'error'} />
            </div>
          </div>
        </div>
        <div className="flex items-center gap-3">
           {isExpanded ? <ChevronDown className="h-4 w-4 text-muted-foreground" /> : <ChevronRight className="h-4 w-4 text-muted-foreground" />}
        </div>
      </div>

      {isExpanded && (
        <div className="p-6 border-t border-border bg-background/50 overflow-hidden animate-in slide-in-from-top-2">
           {hasResult ? (
              <HistoryDashboardView result={result} naturalQuery={item.natural_language_query} />
           ) : (
              <p className="text-sm text-muted-foreground italic text-center py-4">No analysis data available for this query.</p>
           )}
        </div>
      )}
    </div>
  );
};

const HistoryDashboardView = ({ result, naturalQuery }: { result: any, naturalQuery: string }) => {
  return (
    <div className="space-y-6">
       <div className="prose prose-sm prose-invert max-w-none">
          <p className="text-sm text-foreground whitespace-pre-wrap leading-relaxed">
             {result.answer}
          </p>
       </div>
       
       <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {result.chart_specs && result.chart_specs.slice(0, 2).map((spec: any, i: number) => (
             <div key={i} className="glass-card p-4 space-y-3 bg-muted/20 border-border/50">
                <div className="flex items-center justify-between">
                   <p className="text-[10px] font-bold text-muted-foreground uppercase">{spec.chart_type} Insight</p>
                   <Button 
                      size="sm" 
                      variant="ghost" 
                      className="h-6 text-[10px] text-primary"
                      onClick={(e) => {
                         e.stopPropagation();
                         biApi.pinChart(naturalQuery.slice(0, 30), spec).then(() => toast.success("Pinned to Dashboard"));
                      }}
                   >
                      <Plus className="h-3 w-3 mr-1" /> Pin
                   </Button>
                </div>
                <div className="h-[180px]">
                   <HistoryMiniChart spec={spec} />
                </div>
             </div>
          ))}
       </div>

       {result.insights && result.insights.length > 0 && (
          <div className="flex flex-wrap gap-2">
             {result.insights.map((ins: any, i: number) => (
                <div key={i} className="px-2 py-1 rounded bg-primary/5 border border-primary/10 text-[10px] text-primary font-medium">
                   {ins.title}
                </div>
             ))}
          </div>
       )}
    </div>
  );
};

const HistoryMiniChart = ({ spec }: { spec: any }) => {
   const data = spec.data || [];
   const xKey = spec.x_axis || "x";
   const yKey = spec.y_axis || "y";
   const color = "#6366f1";
 
   if (data.length === 0) return null;
 
   return (
     <ResponsiveContainer width="100%" height="100%">
       {spec.chart_type === "line" ? (
         <LineChart data={data}>
           <XAxis dataKey={xKey} hide />
           <YAxis hide />
           <Tooltip contentStyle={{ fontSize: 10, background: "#1a1d27", border: "none" }} />
           <Line type="monotone" dataKey={yKey} stroke={color} strokeWidth={2} dot={false} />
         </LineChart>
       ) : spec.chart_type === "pie" ? (
         <PieChart>
           <Pie data={data} dataKey={yKey} nameKey={xKey} cx="50%" cy="50%" innerRadius={30} outerRadius={50}>
             {data.map((_: any, i: number) => <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />)}
           </Pie>
         </PieChart>
       ) : (
         <BarChart data={data}>
           <XAxis dataKey={xKey} hide />
           <YAxis hide />
           <Tooltip contentStyle={{ fontSize: 10, background: "#1a1d27", border: "none" }} />
           <Bar dataKey={yKey} fill={color} radius={[2, 2, 0, 0]} />
         </BarChart>
       )}
     </ResponsiveContainer>
   );
};

export default QueryHistory;
