import { useState, useEffect } from "react";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusBadge } from "@/components/StatusBadge";
import { EmptyState } from "@/components/LoadingStates";
import { Plus, Database, Eye, EyeOff, Loader2, Trash2, RefreshCw, CheckCircle2, Table } from "lucide-react";
import { toast } from "sonner";
import { dataSourcesApi } from "@/services/api";

const DataSources = () => {
  const [sources, setSources] = useState<any[]>([]);
  const [open, setOpen] = useState(false);
  const [schemaOpen, setSchemaOpen] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [form, setForm] = useState({ name: "", type: "postgresql" as any, connection_string: "" });

  const fetchSources = async () => {
    try {
      const res = await dataSourcesApi.list();
      setSources(res.data || []);
    } catch (e) {
      console.error(e);
      toast.error("Failed to load data sources");
    }
  };

  useEffect(() => {
    fetchSources();
  }, []);

  const handleAdd = async () => {
    if (!form.name || !form.connection_string) {
      toast.error("Please fill in all fields");
      return;
    }
    setIsSubmitting(true);
    try {
      await dataSourcesApi.create({
        name: form.name,
        source_type: form.type,
        connection_string: form.connection_string
      });
      toast.success("Data source added successfully");
      setForm({ name: "", type: "postgresql", connection_string: "" });
      setOpen(false);
      fetchSources();
    } catch (e: any) {
       toast.error(e.response?.data?.detail || "Failed to add data source");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleValidate = async (id: string) => {
    try {
      await dataSourcesApi.validate(id);
      toast.success("Data source validated");
      fetchSources();
    } catch (e: any) {
      toast.error(e.response?.data?.detail || "Validation failed");
    }
  };

  const handleIngest = async (id: string) => {
    setSources((s) => s.map((ds) => (ds.id === id ? { ...ds, is_valid: false, status: "ingesting" } : ds)));
    try {
      await dataSourcesApi.ingest(id);
      toast.success("Metadata ingestion complete");
      fetchSources();
    } catch (e: any) {
      toast.error(e.response?.data?.detail || "Ingestion failed");
      fetchSources();
    }
  };

  const handleDelete = (id: string) => {
    // dataSourcesApi.delete(id).then(fetchSources); 
    // Commented out since DELETE is missing on backend currently.
    toast.error("Delete not yet implemented on backend");
  };

  const maskConnectionString = (cs: string) => {
    return cs.replace(/:([^@]+)@/, ":****@");
  };

  return (
    <DashboardLayout>
      <div className="space-y-6 max-w-6xl animate-fade-in">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-foreground">Data Sources</h1>
            <p className="text-sm text-muted-foreground mt-1">Manage your database connections</p>
          </div>
          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger asChild>
              <Button size="sm" className="bg-primary text-primary-foreground hover:bg-primary/90">
                <Plus className="h-4 w-4 mr-2" /> Add Source
              </Button>
            </DialogTrigger>
            <DialogContent className="bg-card border-border">
              <DialogHeader>
                <DialogTitle className="text-foreground">Add Data Source</DialogTitle>
              </DialogHeader>
              <div className="space-y-4 pt-4">
                <div className="space-y-2">
                  <Label>Name</Label>
                  <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Production DB" className="bg-muted/50 border-border" />
                </div>
                <div className="space-y-2">
                  <Label>Type</Label>
                  <Select value={form.type} onValueChange={(v: any) => setForm({ ...form, type: v })}>
                    <SelectTrigger className="bg-muted/50 border-border">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="postgresql">PostgreSQL</SelectItem>
                      <SelectItem value="mysql">MySQL</SelectItem>
                      <SelectItem value="sqlite">SQLite</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label>Connection String</Label>
                  <div className="relative">
                    <Input
                      type={showPassword ? "text" : "password"}
                      value={form.connection_string}
                      onChange={(e) => setForm({ ...form, connection_string: e.target.value })}
                      placeholder="postgresql://user:pass@host:5432/db"
                      className="bg-muted/50 border-border pr-10"
                    />
                    <button type="button" onClick={() => setShowPassword(!showPassword)} className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground">
                      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                </div>
                <div className="flex gap-3 pt-2">
                  <Button variant="outline" className="flex-1 border-border text-foreground" onClick={() => toast.info("Connection test simulated")}>
                    Test Connection
                  </Button>
                  <Button className="flex-1 bg-primary text-primary-foreground hover:bg-primary/90" onClick={handleAdd} disabled={isSubmitting}>
                    {isSubmitting ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : null}
                    Save
                  </Button>
                </div>
              </div>
            </DialogContent>
          </Dialog>
        </div>

        {sources.length === 0 ? (
          <EmptyState
            icon={<Database className="h-8 w-8" />}
            title="No data sources yet"
            description="Connect your first database to start querying with AI"
            action={
              <Button size="sm" onClick={() => setOpen(true)} className="bg-primary text-primary-foreground hover:bg-primary/90">
                <Plus className="h-4 w-4 mr-2" /> Add Data Source
              </Button>
            }
          />
        ) : (
          <div className="glass-card overflow-hidden">
            <table className="w-full">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left text-xs font-medium text-muted-foreground p-4">Name</th>
                  <th className="text-left text-xs font-medium text-muted-foreground p-4">Type</th>
                  <th className="text-left text-xs font-medium text-muted-foreground p-4">Status</th>
                  <th className="text-left text-xs font-medium text-muted-foreground p-4">Last Validated</th>
                  <th className="text-right text-xs font-medium text-muted-foreground p-4">Actions</th>
                </tr>
              </thead>
              <tbody>
                {sources.map((source) => (
                  <tr key={source.id} className="border-b border-border last:border-0 hover:bg-muted/30 transition-colors">
                    <td className="p-4">
                      <div className="flex items-center gap-2">
                        <Database className="h-4 w-4 text-muted-foreground" />
                        <span className="text-sm font-medium text-foreground">{source.name}</span>
                      </div>
                    </td>
                    <td className="p-4 text-sm text-muted-foreground uppercase">{source.source_type}</td>
                    <td className="p-4"><StatusBadge status={source.status || (source.is_valid ? "valid" : "pending")} /></td>
                    <td className="p-4 text-sm text-muted-foreground">
                      {source.last_validated_at ? new Date(source.last_validated_at).toLocaleDateString() : "—"}
                    </td>
                    <td className="p-4">
                      <div className="flex items-center justify-end gap-1">
                        <Button variant="ghost" size="sm" className="text-muted-foreground hover:text-foreground h-8 w-8 p-0" onClick={() => handleValidate(source.id)}>
                          <CheckCircle2 className="h-3.5 w-3.5" />
                        </Button>
                        <Button variant="ghost" size="sm" className="text-muted-foreground hover:text-foreground h-8 w-8 p-0" onClick={() => handleIngest(source.id)}>
                          <RefreshCw className="h-3.5 w-3.5" />
                        </Button>
                        <Button variant="ghost" size="sm" className="text-muted-foreground hover:text-foreground h-8 w-8 p-0" onClick={() => setSchemaOpen(true)}>
                          <Table className="h-3.5 w-3.5" />
                        </Button>
                        <Button variant="ghost" size="sm" className="text-muted-foreground hover:text-destructive h-8 w-8 p-0" onClick={() => handleDelete(source.id)}>
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Schema Modal */}
        <Dialog open={schemaOpen} onOpenChange={setSchemaOpen}>
          <DialogContent className="bg-card border-border max-w-lg">
            <DialogHeader>
              <DialogTitle className="text-foreground">Database Schema</DialogTitle>
            </DialogHeader>
            <div className="space-y-3 pt-2">
              {["users", "orders", "products"].map((table) => (
                <div key={table} className="bg-muted/30 rounded-lg p-3 space-y-2">
                  <p className="text-sm font-medium text-foreground">{table}</p>
                  <div className="grid grid-cols-3 gap-1 text-[11px] text-muted-foreground">
                    <span>id (uuid)</span>
                    <span>name (text)</span>
                    <span>created_at (timestamp)</span>
                  </div>
                </div>
              ))}
            </div>
          </DialogContent>
        </Dialog>
      </div>
    </DashboardLayout>
  );
};

export default DataSources;
