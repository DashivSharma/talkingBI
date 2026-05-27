import { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import {
  Send,
  Sparkles,
  ChevronDown,
  ChevronRight,
  Plus,
  Copy,
  MessageSquare,
  LayoutDashboard,
  Calendar,
  Clock,
  ExternalLink,
  TrendingUp,
  Volume2,
  Mic,
  MicOff,
  Pause,
  Play,
  StopCircle,
} from "lucide-react";
import { useSpeechRecognition } from "@/hooks/useSpeechRecognition";
import { useTextToSpeech } from "@/hooks/useTextToSpeech";
import { 
  Tabs, 
  TabsContent, 
  TabsList, 
  TabsTrigger 
} from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { ThinkingIndicator } from "@/components/LoadingStates";
import { biApi, historyApi } from "@/services/api";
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
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";

const CHART_COLORS = ["#3b82f6", "#10b981", "#6366f1", "#f59e0b", "#f43f5e", "#06b6d4"];

const TEMPLATES = [
  "What were our top 5 products by revenue last quarter?",
  "Show me the monthly sales trend for this year",
  "Which customer segment has the highest growth rate?",
  "Compare this month's performance to last month",
];

const AskAI = () => {
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [currentResult, setCurrentResult] = useState<any>(null);
  const [isNarrating, setIsNarrating] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Custom Hooks for Voice
  const { isListening, start: startListening, stop: stopListening, browserSupported: sttSupported } = useSpeechRecognition((txt) => {
    setInput(prev => prev + (prev ? " " : "") + txt);
  });
  const { speak, pause, resume, stop: stopAudio, isPlaying, isPaused } = useTextToSpeech();

  const handleSubmit = async (overrideInput?: string) => {
    const queryText = overrideInput || input;
    if (!queryText.trim() || isLoading) return;

    setInput("");
    setIsLoading(true);
    setCurrentResult(null); // Clear previous

    try {
      const res = await biApi.ask(queryText, 50, []);
      setCurrentResult({
        ...res.data,
        naturalQuery: queryText 
      });
      toast.success("Analysis complete");
    } catch (error: any) {
      toast.error(`Execution failed: ${error.response?.data?.detail || error.message}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSuggestedQuery = (q: string) => {
    setInput(q);
    handleSubmit(q);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <DashboardLayout>
      <div className="max-w-6xl mx-auto space-y-8 pb-20">
        {/* Header / Input Area - Transitions to top on result */}
        <div className={cn(
          "transition-all duration-700 ease-in-out",
          currentResult ? "pt-4 space-y-4" : "pt-24 space-y-6 text-center"
        )}>
          {!currentResult && (
            <>
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-primary/10 border border-primary/20 text-primary text-xs font-medium animate-in fade-in slide-in-from-bottom-2">
                <Sparkles className="h-3 w-3" />
                <span>Generative BI Engine</span>
              </div>
              <h1 className="text-4xl font-bold text-foreground tracking-tight animate-in fade-in slide-in-from-bottom-3 duration-500">
                How can I help you with your data?
              </h1>
            </>
          )}
          
          <div className={cn(
            "mx-auto relative group transition-all duration-500",
            currentResult ? "max-w-4xl" : "max-w-3xl"
          )}>
            <div className="absolute -inset-0.5 bg-gradient-to-r from-primary/30 to-purple-500/30 rounded-2xl blur opacity-20 group-hover:opacity-40 transition duration-1000"></div>
            <div className="relative glass-card p-4 shadow-2xl bg-background/60 backdrop-blur-xl">
              <div className="flex items-end gap-3">
                <textarea
                  ref={textareaRef}
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="Ask a question to generate a deep analytical dashboard..."
                  rows={1}
                  className="flex-1 bg-transparent border-0 outline-none resize-none text-lg text-foreground placeholder:text-muted-foreground min-h-[44px] py-2"
                  onInput={(e) => {
                    const t = e.target as HTMLTextAreaElement;
                    t.style.height = "auto";
                    t.style.height = Math.min(t.scrollHeight, 200) + "px";
                  }}
                />
                <Button
                  onClick={() => handleSubmit()}
                  disabled={!input.trim() || isLoading}
                  className="rounded-xl h-11 w-11 p-0 shadow-lg shadow-primary/20"
                >
                  {isLoading ? <ThinkingIndicator /> : <Send className="h-5 w-5" />}
                </Button>

                {sttSupported && (
                  <button 
                    onClick={isListening ? stopListening : startListening}
                    className={cn(
                      "rounded-xl h-11 w-11 flex items-center justify-center transition-all",
                      isListening ? "bg-red-500/20 text-red-500 animate-pulse border border-red-500/30 shadow-[0_0_15px_-3px_rgba(239,68,68,0.3)]" : "bg-primary/10 text-primary border border-primary/20 hover:bg-primary/20"
                    )}
                    title={isListening ? "Stop Recording" : "Voice Input"}
                  >
                    {isListening ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
                  </button>
                )}
              </div>
            </div>
          </div>

          {!currentResult && (
            <div className="flex flex-wrap justify-center gap-2 animate-in fade-in slide-in-from-bottom-4 duration-700">
              {TEMPLATES.map((t) => (
                <button
                  key={t}
                  onClick={() => {
                     setInput(t);
                     handleSubmit(t);
                  }}
                  className="px-4 py-2 rounded-full border border-border bg-card/50 hover:bg-muted/50 hover:border-primary/30 transition-all text-xs text-muted-foreground"
                >
                  {t}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Dynamic Result Dashboard */}
        <div className="space-y-6">
          {isLoading && (
            <div className="glass-card p-12 flex flex-col items-center justify-center space-y-4 animate-in fade-in zoom-in duration-300">
               <div className="h-16 w-16 rounded-2xl bg-primary/10 flex items-center justify-center">
                  <Sparkles className="h-8 w-8 text-primary animate-pulse" />
               </div>
               <div className="text-center">
                  <p className="text-lg font-bold">Cracking the code...</p>
                  <p className="text-sm text-muted-foreground mt-1">We're finding the exact data patterns for you.</p>
               </div>
            </div>
          )}

          {currentResult && !isLoading && (
            <div className="animate-in fade-in slide-in-from-bottom-8 duration-1000">
               <SubDashboard 
                 result={currentResult} 
                 naturalQuery={currentResult.naturalQuery || "Analysis Result"} 
                 onSuggest={handleSuggestedQuery}
                 isNarrating={isNarrating}
                 setIsNarrating={setIsNarrating}
                 speak={speak}
                 pause={pause}
                 resume={resume}
                 stopAudio={stopAudio}
                 isPlaying={isPlaying}
                 isPaused={isPaused}
               />
            </div>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
};

const QueryHistoryCard = ({ 
  item, 
  isExpanded, 
  onToggle, 
  onSuggest,
  isNarrating,
  setIsNarrating,
  speak,
  pause,
  resume,
  stopAudio,
  isPlaying,
  isPaused
}: { 
  item: any, 
  isExpanded: boolean, 
  onToggle: () => void, 
  onSuggest?: (q: string) => void,
  isNarrating: boolean,
  setIsNarrating: (v: boolean) => void,
  speak: (t: string) => void,
  pause: () => void,
  resume: () => void,
  stopAudio: () => void,
  isPlaying: boolean,
  isPaused: boolean
}) => {
  const result = typeof item.insights_json === 'string' ? JSON.parse(item.insights_json) : item.insights_json;
  const hasResult = result && (result.answer || result.chart_specs);

  return (
    <div className={cn(
      "group border border-border rounded-2xl overflow-hidden bg-card/30 transition-all duration-300 hover:shadow-xl",
      isExpanded ? "border-primary/50 shadow-lg bg-card/60" : "hover:border-border-hover shadow-sm"
    )}>
      <button 
        onClick={onToggle}
        className="w-full flex items-center justify-between p-5 text-left transition-colors"
      >
        <div className="flex items-center gap-4">
          <div className={cn(
             "h-10 w-10 rounded-xl flex items-center justify-center shrink-0 transition-colors",
             isExpanded ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground group-hover:bg-primary/20 group-hover:text-primary"
          )}>
            <MessageSquare className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <p className="text-base font-semibold text-foreground truncate max-w-xl">
              {item.natural_language_query}
            </p>
            <div className="flex items-center gap-3 mt-1 text-[10px] text-muted-foreground font-medium uppercase tracking-wider">
              <span className="flex items-center gap-1">
                <Calendar className="h-3 w-3" />
                {new Date(item.created_at).toLocaleDateString()}
              </span>
              <span className="flex items-center gap-1">
                <Clock className="h-3 w-3" />
                {new Date(item.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
              </span>
              {item.execution_status === 'failed' && (
                <span className="text-destructive font-bold">Failed</span>
              )}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-4">
           {isExpanded ? (
              <div className="flex items-center gap-2 text-xs text-primary font-medium">
                 <span>Collapse</span>
                 <ChevronDown className="h-4 w-4" />
              </div>
           ) : (
              <div className="flex items-center gap-2 text-xs text-muted-foreground group-hover:text-foreground transition-colors">
                 <span>View Dashboard</span>
                 <ChevronRight className="h-4 w-4" />
              </div>
           )}
        </div>
      </button>

      {isExpanded && (
        <div className="border-t border-border animate-in slide-in-from-top-2 duration-300">
           {hasResult ? (
              <div className="p-6 bg-gradient-to-b from-transparent to-muted/20">
                 <SubDashboard result={result} naturalQuery={item.natural_language_query} onSuggest={onSuggest} 
                    isNarrating={isNarrating}
                    setIsNarrating={setIsNarrating}
                    speak={speak}
                    pause={pause}
                    resume={resume}
                    stopAudio={stopAudio}
                    isPlaying={isPlaying}
                    isPaused={isPaused}
                  />
              </div>
           ) : (
              <div className="p-10 text-center">
                 <p className="text-sm text-muted-foreground italic">No visual results stored for this entry.</p>
              </div>
           )}
        </div>
      )}
    </div>
  );
};

const SubDashboard = ({ 
  result, 
  naturalQuery, 
  onSuggest,
  isNarrating,
  setIsNarrating,
  speak,
  pause,
  resume,
  stopAudio,
  isPlaying,
  isPaused
}: { 
  result: any, 
  naturalQuery: string, 
  onSuggest?: (q: string) => void,
  isNarrating: boolean,
  setIsNarrating: (v: boolean) => void,
  speak: (t: string) => void,
  pause: () => void,
  resume: () => void,
  stopAudio: () => void,
  isPlaying: boolean,
  isPaused: boolean
}) => {
  const specs = result.chart_specs || [];
  
  return (
    <div className="space-y-16 animate-in fade-in slide-in-from-bottom-6 duration-1000">
      <div className="flex flex-col lg:flex-row gap-10">
        <div className="flex-1 space-y-6 relative">
          <div className="absolute -top-4 -left-4 w-24 h-24 bg-primary/20 blur-3xl rounded-full -z-10" />
          <div className="inline-flex items-center gap-2 text-[10px] font-black text-primary uppercase tracking-[0.2em] bg-primary/10 px-4 py-1.5 rounded-full border border-primary/20 shadow-sm shadow-primary/10">
             Executive Summary
          </div>
          
          <div className="absolute top-2 right-4 flex items-center gap-2">
             {isPlaying ? (
               <div className="flex items-center gap-2 px-3 py-1.5 bg-primary/10 rounded-full border border-primary/20 animate-in fade-in zoom-in duration-300">
                  <button onClick={isPaused ? resume : pause} className="hover:text-primary transition-colors">
                    {isPaused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
                  </button>
                  <button onClick={stopAudio} className="hover:text-red-500 transition-colors">
                    <StopCircle className="h-3.5 w-3.5" />
                  </button>
                  <span className="text-[10px] font-bold text-primary animate-pulse tracking-widest uppercase ml-1">Narrating...</span>
               </div>
             ) : (
               <Button
                 variant="outline"
                 size="sm"
                 disabled={isNarrating}
                 onClick={async () => {
                    setIsNarrating(true);
                    try {
                      const res = await fetch("/api/v1/speech/generate-narration", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify(result)
                      });
                      const data = await res.json();
                      speak(data.narration);
                    } catch (e) {
                      toast.error("Could not generate narration");
                    } finally {
                      setIsNarrating(false);
                    }
                 }}
                 className="h-8 border-primary/20 bg-primary/5 text-primary hover:bg-primary/10 transition-all rounded-full hover:scale-105 active:scale-95"
               >
                 {isNarrating ? (
                   <div className="flex items-center gap-2">
                      <div className="h-3 w-3 border-2 border-primary border-t-transparent rounded-full animate-spin" />
                      <span className="text-[10px] uppercase font-bold tracking-wider">Analyzing...</span>
                   </div>
                 ) : (
                   <div className="flex items-center gap-2">
                      <Volume2 className="h-3.5 w-3.5" />
                      <span className="text-[10px] uppercase font-bold tracking-wider">Listen to Insights</span>
                   </div>
                 )}
               </Button>
             )}
          </div>

          <div className="glass-card p-8 bg-card/20 border-t-2 border-t-primary/50 relative overflow-hidden backdrop-blur-xl">
            <div className="absolute top-0 right-0 p-3 opacity-20">
               <Sparkles className="h-6 w-6 text-primary" />
            </div>
            <div className="prose prose-sm prose-invert max-w-none leading-relaxed text-[17px] font-medium text-foreground/90 selection:bg-primary/40 leading-8">
               <ReactMarkdown>{result.answer}</ReactMarkdown>
            </div>
          </div>
        </div>

        {result.insights && result.insights.length > 0 && (
           <div className="lg:w-1/3 space-y-6">
              <div className="text-[10px] font-black text-muted-foreground uppercase tracking-[0.2em] ml-1">Live Intelligence</div>
              <div className="grid grid-cols-1 gap-4">
                {result.insights.slice(0, 3).map((insight: any, i: number) => (
                  <div key={i} className="glass-card p-6 border-l-4 border-primary bg-primary/5 hover:bg-primary/10 transition-all duration-500 group relative overflow-hidden">
                     <div className="absolute top-0 right-0 -mr-4 -mt-4 w-16 h-16 bg-primary/5 blur-2xl rounded-full group-hover:bg-primary/20 transition-colors" />
                     <p className="text-[9px] font-black text-primary uppercase mb-2 tracking-widest opacity-80 group-hover:opacity-100">{insight.type.replace('_', ' ')}</p>
                     <p className="text-base font-bold text-foreground leading-snug group-hover:text-primary transition-colors">{insight.title}</p>
                     {insight.type === 'breakdown' && insight.data && (
                        <div className="mt-5 space-y-3">
                           {insight.data.slice(0, 3).map((row: any, ri: number) => (
                              <div key={ri} className="flex items-center justify-between text-xs border-b border-white/5 pb-2.5 last:border-0 hover:bg-white/5 transition-colors px-1 rounded">
                                 <span className="text-muted-foreground font-semibold truncate max-w-[140px] uppercase tracking-tighter">{row.label}</span>
                                 <span className="font-black text-foreground tabular-nums">
                                    {Object.values(row.metrics || {})[0] as any > 1000 ? 
                                      ((Object.values(row.metrics || {})[0] as any) / 1000).toFixed(1) + 'k' : 
                                      (Object.values(row.metrics || {})[0] as any)}
                                 </span>
                              </div>
                           ))}
                        </div>
                     )}
                  </div>
                ))}
              </div>
           </div>
        )}
      </div>

      <div className="space-y-8">
         <div className="flex items-center justify-between px-2">
            <h4 className="text-[10px] font-black text-muted-foreground uppercase tracking-[0.2em]">Analytical Visual Models</h4>
            {specs.length > 0 && (
              <div className="flex items-center gap-2">
                 <div className="h-2 w-2 rounded-full bg-primary animate-pulse" />
                 <p className="text-[10px] text-muted-foreground font-bold">{specs.length} PERSPECTIVES AVAILABLE</p>
              </div>
            )}
         </div>

         {specs.length > 0 ? (
           <Tabs defaultValue={`spec-0`} className="w-full space-y-8">
             <TabsList className="bg-muted/10 p-1.5 border border-white/5 backdrop-blur-3xl rounded-xl h-auto gap-1">
                {specs.map((spec: any, idx: number) => (
                  <TabsTrigger 
                    key={idx} 
                    value={`spec-${idx}`}
                    className="text-[10px] font-black uppercase tracking-wider px-6 py-2.5 rounded-lg data-[state=active]:bg-primary data-[state=active]:text-primary-foreground data-[state=active]:neon-glow transition-all duration-500"
                  >
                    {spec.chart_type.replace('_', ' ')}
                  </TabsTrigger>
                ))}
             </TabsList>

             {specs.map((spec: any, idx: number) => (
               <TabsContent key={idx} value={`spec-${idx}`} className="animate-in fade-in zoom-in-98 duration-700">
                  <div className="premium-glass p-12 space-y-10 relative overflow-hidden rounded-[2rem] border-white/5">
                     <div className="absolute top-0 right-0 p-8">
                        <div className="flex gap-4">
                           <div className="px-4 py-1.5 rounded-full bg-primary/10 border border-primary/30 text-[10px] font-black text-primary uppercase tracking-[0.2em] neon-glow">
                               Model Confidence: {((spec.confidence || 0) * 100).toFixed(0)}%
                           </div>
                           <Button 
                              size="sm" 
                              variant="outline" 
                              className="h-8 px-5 gap-2 text-[10px] font-black text-primary border-primary/40 hover:bg-primary/20 uppercase tracking-widest rounded-full transition-all hover:scale-105 active:scale-95"
                              onClick={() => biApi.pinChart(`${naturalQuery.slice(0, 25)}...`, spec).then(() => toast.success("Synced to Central Hub"))}
                           >
                              <Plus className="h-3.5 w-3.5" /> 
                              Sync to Hub
                           </Button>
                        </div>
                     </div>
                     
                     <div className="max-w-3xl space-y-3">
                        <h4 className="text-3xl font-black tracking-tight text-white/90">
                          {spec.chart_type.replace('_', ' ')} Perspective
                        </h4>
                        <div className="h-1 w-12 bg-primary rounded-full mb-4" />
                        <p className="text-sm text-muted-foreground leading-relaxed max-w-2xl font-medium">
                          {spec.reason}
                        </p>
                     </div>

                     <div className="h-[360px] pt-10 rounded-2xl bg-black/10 p-6 border border-white/5 shadow-inner">
                        <DynamicChart spec={spec} />
                     </div>
                  </div>
               </TabsContent>
             ))}
           </Tabs>
         ) : (
           <div className="premium-glass p-24 flex flex-col items-center justify-center text-center space-y-6 rounded-[2rem]">
              <div className="h-20 w-20 rounded-3xl bg-primary/10 flex items-center justify-center animate-pulse">
                <Sparkles className="h-10 w-10 text-primary opacity-40 shadow-primary" />
              </div>
              <p className="text-base text-muted-foreground font-black uppercase tracking-widest">Generating Visual Models...</p>
           </div>
         )}
      </div>

      <div className="pt-12 border-t border-white/5 space-y-8">
         <div className="flex items-center justify-between px-2">
            <h4 className="text-[10px] font-black text-primary uppercase tracking-[0.3em] flex items-center gap-2">
               <TrendingUp className="h-3 w-3" />
               Suggested Strategy
            </h4>
            <div className="flex gap-6">
               <button className="flex items-center gap-2 text-[10px] font-black text-muted-foreground hover:text-primary transition-all uppercase tracking-widest">
                  <Copy className="h-3.5 w-3.5" />
                  Extract Raw
               </button>
               <button className="flex items-center gap-2 text-[10px] font-black text-muted-foreground hover:text-primary transition-all uppercase tracking-widest">
                  <Clock className="h-3.5 w-3.5" />
                  Pipeline Trace
               </button>
            </div>
         </div>
         
         <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {result.recommendations?.map((r: string, i: number) => (
               <button 
                key={i} 
                onClick={() => onSuggest?.(r)}
                className="glass-card p-6 text-left border border-white/5 hover:border-primary/50 bg-white/5 hover:bg-primary/10 transition-all duration-500 group relative overflow-hidden"
               >
                  <div className="absolute top-0 right-0 p-4 opacity-10 group-hover:opacity-40 transition-opacity">
                     {i === 0 ? <TrendingUp className="h-8 w-8" /> : i === 1 ? <BarChart className="h-8 w-8" /> : <PieChart className="h-8 w-8" />}
                  </div>
                  <p className="text-[9px] font-black text-primary uppercase mb-3 tracking-[0.2em] flex items-center gap-1.5">
                    DEEPER ANALYSIS
                    <ChevronRight className="h-2 w-2 group-hover:translate-x-1 transition-transform" />
                  </p>
                  <p className="text-sm font-bold text-foreground leading-relaxed italic opacity-90 group-hover:opacity-100">"{r}"</p>
               </button>
            ))}
         </div>
      </div>
    </div>
  );
};

const formatValue = (val: any) => {
  if (val === null || val === undefined) return "-";
  if (typeof val === "number") {
    return val > 1000 ? (val / 1000).toFixed(1) + "k" : val.toLocaleString();
  }
  if (typeof val === "string" && val.match(/^\d{4}-\d{2}-\d{2}T/)) {
    try {
      const date = new Date(val);
      return date.toLocaleDateString("en-US", { month: "short", year: "numeric" });
    } catch {
      return val;
    }
  }
  return String(val);
};

const formatAxisLabel = (val: any) => {
  const formatted = formatValue(val);
  return typeof formatted === "string" && formatted.length > 15 
    ? formatted.substring(0, 15) + "..." 
    : formatted;
};

const DynamicChart = ({ spec }: { spec: any }) => {
  const data = spec.data || [];
  const xKey = spec.x_axis || "x";
  const yKey = spec.y_axis || "y";

  const commonProps = { 
    data, 
    margin: { top: 20, right: 30, bottom: 60, left: 60 } 
  };
  const color = "#3b82f6";

  if (data.length === 0) return <div className="h-full flex items-center justify-center text-xs text-muted-foreground">No data records available</div>

  if (spec.chart_type === "table" || spec.chart_type === "raw" || data.length > 120) {
    return <SimpleDataTable data={data} />;
  }

  const renderXAxis = () => (
    <XAxis 
      dataKey={xKey} 
      tick={{ fontSize: 11, fill: "rgba(255,255,255,0.7)", fontWeight: 500 }} 
      tickFormatter={formatAxisLabel}
      axisLine={{ stroke: "rgba(255,255,255,0.15)" }}
      tickLine={false}
      interval={0}
      angle={data.length > 5 ? -45 : 0}
      textAnchor={data.length > 5 ? "end" : "middle"}
      height={data.length > 5 ? 80 : 30}
    />
  );

  const renderYAxis = () => (
    <YAxis 
      tick={{ fontSize: 11, fill: "rgba(255,255,255,0.6)", fontWeight: 500 }} 
      tickFormatter={formatValue}
      axisLine={{ stroke: "rgba(255,255,255,0.15)" }}
      tickLine={false}
      dx={-10}
    />
  );

  return (
    <ResponsiveContainer width="100%" height="100%">
      {spec.chart_type === "line" ? (
        <LineChart {...commonProps}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" vertical={false} />
          {renderXAxis()}
          {renderYAxis()}
          <Tooltip 
            contentStyle={{ background: "rgba(10,12,20,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12, fontSize: 11, backdropFilter: 'blur(10px)' }} 
            itemStyle={{ color: '#fff' }}
            labelStyle={{ color: '#fff', fontWeight: 600, marginBottom: '2px' }}
            labelFormatter={formatValue} 
          />
          <Line type="monotone" dataKey={yKey} stroke={color} strokeWidth={2} dot={{ r: 4, fill: color, strokeWidth: 0 }} activeDot={{ r: 6, strokeWidth: 0 }} />
        </LineChart>
      ) : spec.chart_type === "area" ? (
        <AreaChart {...commonProps}>
          <defs>
            <linearGradient id="colorArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor={color} stopOpacity={0.2}/>
              <stop offset="95%" stopColor={color} stopOpacity={0}/>
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" vertical={false} />
          {renderXAxis()}
          {renderYAxis()}
          <Tooltip 
             contentStyle={{ background: "rgba(10,12,20,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12, fontSize: 11, backdropFilter: 'blur(10px)' }} 
             itemStyle={{ color: '#fff' }}
             labelStyle={{ color: '#fff', fontWeight: 600, marginBottom: '2px' }}
             labelFormatter={formatValue} 
          />
          <Area type="monotone" dataKey={yKey} stroke={color} strokeWidth={2} fillOpacity={1} fill="url(#colorArea)" />
        </AreaChart>
      ) : spec.chart_type === "pie" ? (
        <PieChart>
          <Pie data={data} dataKey={yKey} nameKey={xKey} cx="50%" cy="50%" innerRadius={70} outerRadius={100} paddingAngle={4}>
            {data.map((_, i) => <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} stroke="rgba(0,0,0,0.2)" strokeWidth={1} />)}
          </Pie>
          <Tooltip 
            contentStyle={{ background: "rgba(10,12,20,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12, fontSize: 11, backdropFilter: 'blur(10px)' }} 
            itemStyle={{ color: '#fff' }}
            labelStyle={{ color: '#fff', fontWeight: 600, marginBottom: '2px' }}
          />
        </PieChart>
      ) : (
        <BarChart {...commonProps}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" vertical={false} />
          {renderXAxis()}
          {renderYAxis()}
          <Tooltip 
            contentStyle={{ background: "rgba(10,12,20,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12, fontSize: 11, backdropFilter: 'blur(10px)' }} 
            itemStyle={{ color: '#fff' }}
            labelStyle={{ color: '#fff', fontWeight: 600, marginBottom: '2px' }}
            cursor={{ fill: 'rgba(255,255,255,0.03)' }} 
            labelFormatter={formatValue} 
          />
          <Bar dataKey={yKey} fill={color} radius={[4, 4, 0, 0]} barSize={40} />
        </BarChart>
      )}
    </ResponsiveContainer>
  );
};

const SimpleDataTable = ({ data }: { data: any[] }) => {
  if (!data || data.length === 0) return null;
  const cols = Object.keys(data[0]);

  return (
    <div className="h-full overflow-auto border border-border/50 rounded-lg bg-card/20">
      <table className="w-full text-left border-collapse">
        <thead className="sticky top-0 bg-background/80 backdrop-blur pb-2">
          <tr>
            {cols.map(c => (
              <th key={c} className="px-3 py-2 text-[10px] font-bold text-muted-foreground uppercase border-b border-border/50">{c.replace(/_/g, ' ')}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.slice(0, 100).map((row, i) => (
            <tr key={i} className="border-b border-border/20 last:border-0 hover:bg-primary/5 transition-colors">
              {cols.map(c => (
                <td key={c} className="px-3 py-2 text-xs font-medium text-foreground">{formatValue(row[c])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

export default AskAI;
