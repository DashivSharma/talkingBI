import { Link } from "react-router-dom";
import { Sparkles, BarChart3, Brain, Zap, LineChart, ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";

const features = [
  {
    icon: Brain,
    title: "Natural Language Analytics",
    description: "Ask questions in plain English and get instant answers from your data.",
  },
  {
    icon: Sparkles,
    title: "AI Insights Engine",
    description: "Automatically discover trends, anomalies, and key drivers in your datasets.",
  },
  {
    icon: Zap,
    title: "Autonomous Query Planning",
    description: "AI breaks down complex questions into optimized multi-step SQL execution.",
  },
  {
    icon: LineChart,
    title: "Real-time Dashboards",
    description: "Dynamic visualizations that update as your data changes in real time.",
  },
];

const Landing = () => {
  return (
    <div className="min-h-screen bg-background">
      {/* Navbar */}
      <nav className="fixed top-0 w-full z-50 border-b border-border bg-background/80 backdrop-blur-xl">
        <div className="max-w-7xl mx-auto flex items-center justify-between h-16 px-6">
          <div className="flex items-center gap-2.5">
            <Sparkles className="h-6 w-6 text-primary" />
            <span className="font-bold text-lg tracking-tight text-foreground">Talking BI</span>
          </div>
          <div className="hidden md:flex items-center gap-8 text-sm text-muted-foreground">
            <a href="#features" className="hover:text-foreground transition-colors">Features</a>
            <a href="#" className="hover:text-foreground transition-colors">Pricing</a>
            <a href="#" className="hover:text-foreground transition-colors">Docs</a>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/login">
              <Button variant="ghost" size="sm" className="text-muted-foreground">
                Sign in
              </Button>
            </Link>
            <Link to="/register">
              <Button size="sm" className="bg-primary text-primary-foreground hover:bg-primary/90">
                Get Started
              </Button>
            </Link>
          </div>
        </div>
      </nav>

      {/* Hero */}
      <section className="pt-32 pb-20 px-6">
        <div className="max-w-4xl mx-auto text-center space-y-8">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-border bg-card/50 text-xs text-muted-foreground">
            <Sparkles className="h-3 w-3 text-primary" />
            Powered by advanced AI models
          </div>

          <h1 className="text-5xl md:text-7xl font-bold tracking-tight text-foreground leading-[1.1]">
            Ask your data{" "}
            <span className="text-gradient">anything</span>
          </h1>

          <p className="text-lg md:text-xl text-muted-foreground max-w-2xl mx-auto leading-relaxed">
            Transform natural language into powerful business insights. Connect your databases, ask
            questions in plain English, and let AI do the heavy lifting.
          </p>

          <div className="flex items-center justify-center gap-4 pt-4">
            <Link to="/register">
              <Button size="lg" className="bg-primary text-primary-foreground hover:bg-primary/90 px-8 glow-primary">
                Get Started
                <ArrowRight className="h-4 w-4 ml-2" />
              </Button>
            </Link>
            <Link to="/login">
              <Button size="lg" variant="outline" className="border-border text-foreground hover:bg-muted">
                View Demo
              </Button>
            </Link>
          </div>

          {/* Hero visual */}
          <div className="pt-12 max-w-3xl mx-auto">
            <div className="glass-card p-6 glow-primary">
              <div className="flex items-center gap-3 mb-4">
                <div className="h-3 w-3 rounded-full bg-destructive/60" />
                <div className="h-3 w-3 rounded-full bg-warning/60" />
                <div className="h-3 w-3 rounded-full bg-success/60" />
              </div>
              <div className="space-y-3">
                <div className="flex items-start gap-3">
                  <span className="text-primary text-xs font-mono mt-0.5">❯</span>
                  <p className="text-sm text-foreground">
                    What were our top 5 products by revenue last quarter?
                  </p>
                </div>
                <div className="bg-muted/50 rounded-lg p-4 space-y-2">
                  <p className="text-sm text-muted-foreground">
                    Based on Q4 2024 data, here are your top products by revenue:
                  </p>
                  <div className="grid grid-cols-5 gap-2 pt-2">
                    {[85, 72, 60, 45, 38].map((h, i) => (
                      <div key={i} className="flex flex-col items-center gap-1">
                        <div
                          className="w-full rounded-t bg-primary/70"
                          style={{ height: `${h}px` }}
                        />
                        <span className="text-[10px] text-muted-foreground">P{i + 1}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="py-20 px-6 border-t border-border">
        <div className="max-w-6xl mx-auto">
          <div className="text-center mb-16 space-y-4">
            <h2 className="text-3xl md:text-4xl font-bold text-foreground">
              Everything you need for data intelligence
            </h2>
            <p className="text-muted-foreground max-w-xl mx-auto">
              A complete platform to understand your business data using the power of AI.
            </p>
          </div>

          <div className="grid md:grid-cols-2 gap-6">
            {features.map(({ icon: Icon, title, description }) => (
              <div
                key={title}
                className="glass-card p-6 space-y-4 hover:border-primary/30 transition-colors group"
              >
                <div className="h-10 w-10 rounded-lg bg-primary/10 flex items-center justify-center group-hover:bg-primary/20 transition-colors">
                  <Icon className="h-5 w-5 text-primary" />
                </div>
                <h3 className="text-lg font-semibold text-foreground">{title}</h3>
                <p className="text-muted-foreground text-sm leading-relaxed">{description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-border py-12 px-6">
        <div className="max-w-6xl mx-auto flex flex-col md:flex-row justify-between items-center gap-6">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-primary" />
            <span className="font-semibold text-foreground">Talking BI</span>
          </div>
          <div className="flex gap-6 text-sm text-muted-foreground">
            <a href="#" className="hover:text-foreground transition-colors">Privacy</a>
            <a href="#" className="hover:text-foreground transition-colors">Terms</a>
            <a href="#" className="hover:text-foreground transition-colors">Docs</a>
            <a href="#" className="hover:text-foreground transition-colors">Support</a>
          </div>
          <p className="text-xs text-muted-foreground">© 2026 Talking BI. All rights reserved.</p>
        </div>
      </footer>
    </div>
  );
};

export default Landing;
