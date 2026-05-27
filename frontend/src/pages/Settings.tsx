import { useState } from "react";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { useAuthStore } from "@/store/authStore";
import { useSettingsStore } from "@/store/settingsStore";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { toast } from "sonner";
import {
  Building2,
  User,
  Palette,
  Key,
  Bell,
  SlidersHorizontal,
  AlertTriangle,
  Copy,
  RefreshCw,
  Upload,
  Check,
} from "lucide-react";
import { cn } from "@/lib/utils";

type Section = "org" | "profile" | "theme" | "api" | "notifications" | "preferences" | "danger";

const sections: { id: Section; label: string; icon: React.ElementType }[] = [
  { id: "org", label: "Organization", icon: Building2 },
  { id: "profile", label: "Profile", icon: User },
  { id: "theme", label: "Theme", icon: Palette },
  { id: "api", label: "API", icon: Key },
  { id: "notifications", label: "Notifications", icon: Bell },
  { id: "preferences", label: "Preferences", icon: SlidersHorizontal },
  { id: "danger", label: "Danger Zone", icon: AlertTriangle },
];

const Settings = () => {
  const [active, setActive] = useState<Section>("org");
  const { user, organization, updateUser, updateOrganization } = useAuthStore();
  const settings = useSettingsStore();

  return (
    <DashboardLayout>
      <div className="max-w-5xl mx-auto animate-fade-in">
        <h1 className="text-xl font-bold text-foreground mb-6">Settings</h1>

        <div className="flex gap-6">
          {/* Sidebar nav */}
          <nav className="w-48 shrink-0 space-y-1">
            {sections.map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                onClick={() => setActive(id)}
                className={cn(
                  "flex items-center gap-2.5 w-full px-3 py-2 rounded-lg text-sm transition-colors",
                  active === id
                    ? "bg-primary/10 text-primary font-medium"
                    : "text-muted-foreground hover:text-foreground hover:bg-muted/50"
                )}
              >
                <Icon className="h-4 w-4" />
                {label}
              </button>
            ))}
          </nav>

          {/* Content */}
          <div className="flex-1 min-w-0">
            {active === "org" && <OrgSettings />}
            {active === "profile" && <ProfileSettings />}
            {active === "theme" && <ThemeSettings />}
            {active === "api" && <ApiSettings />}
            {active === "notifications" && <NotificationSettings />}
            {active === "preferences" && <PreferencesSettings />}
            {active === "danger" && <DangerZone />}
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};

const OrgSettings = () => {
  const { organization, updateOrganization } = useAuthStore();
  const [name, setName] = useState(organization?.name || "");

  return (
    <div className="glass-card p-6 space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-foreground">Organization Settings</h2>
        <p className="text-sm text-muted-foreground mt-1">Manage your organization details</p>
      </div>
      <Separator className="bg-border" />
      <div className="space-y-4 max-w-md">
        <div className="space-y-2">
          <Label>Organization Name</Label>
          <Input value={name} onChange={(e) => setName(e.target.value)} className="bg-muted/50 border-border" />
        </div>
        <div className="space-y-2">
          <Label>Slug</Label>
          <Input value={organization?.slug || ""} disabled className="bg-muted/30 border-border text-muted-foreground" />
        </div>
        <div className="space-y-2">
          <Label>Organization ID</Label>
          <Input value={organization?.id || ""} disabled className="bg-muted/30 border-border text-muted-foreground font-mono text-xs" />
        </div>
        <div className="space-y-2">
          <Label>Plan</Label>
          <Input value={organization?.plan?.toUpperCase() || "FREE"} disabled className="bg-muted/30 border-border text-muted-foreground" />
        </div>
        <Button
          className="bg-primary text-primary-foreground hover:bg-primary/90"
          onClick={() => {
            updateOrganization({ name });
            toast.success("Organization updated");
          }}
        >
          Save Changes
        </Button>
      </div>
    </div>
  );
};

const ProfileSettings = () => {
  const { user, updateUser } = useAuthStore();
  const [fullName, setFullName] = useState(user?.full_name || "");

  return (
    <div className="glass-card p-6 space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-foreground">User Profile</h2>
        <p className="text-sm text-muted-foreground mt-1">Update your personal information</p>
      </div>
      <Separator className="bg-border" />
      <div className="space-y-4 max-w-md">
        <div className="space-y-2">
          <Label>Full Name</Label>
          <Input value={fullName} onChange={(e) => setFullName(e.target.value)} className="bg-muted/50 border-border" />
        </div>
        <div className="space-y-2">
          <Label>Email</Label>
          <Input value={user?.email || ""} disabled className="bg-muted/30 border-border text-muted-foreground" />
        </div>
        <div className="space-y-2">
          <Label>Avatar</Label>
          <div className="flex items-center gap-3">
            <div className="h-12 w-12 rounded-full bg-primary/10 flex items-center justify-center text-primary font-medium">
              {fullName.charAt(0).toUpperCase()}
            </div>
            <Button variant="outline" size="sm" className="border-border text-foreground">
              <Upload className="h-3.5 w-3.5 mr-2" /> Upload
            </Button>
          </div>
        </div>
        <div className="space-y-2">
          <Label>Change Password</Label>
          <Input type="password" placeholder="New password" className="bg-muted/50 border-border" />
          <Input type="password" placeholder="Confirm new password" className="bg-muted/50 border-border" />
        </div>
        <Button
          className="bg-primary text-primary-foreground hover:bg-primary/90"
          onClick={() => {
            updateUser({ full_name: fullName });
            toast.success("Profile updated");
          }}
        >
          Save Changes
        </Button>
      </div>
    </div>
  );
};

const ThemeSettings = () => {
  const { theme, setTheme, availableThemes, customTheme, setCustomTheme, compactMode, toggleCompactMode, sidebarCollapsed, toggleSidebarCollapsed, animations, toggleAnimations } = useSettingsStore();
  const [selectedTheme, setSelectedTheme] = useState(customTheme?.name.toLowerCase() || "default");

  return (
    <div className="space-y-6">
      <div className="glass-card p-6 space-y-6">
        <div>
          <h2 className="text-lg font-semibold text-foreground">Theme Settings</h2>
          <p className="text-sm text-muted-foreground mt-1">Customize the look and feel</p>
        </div>
        <Separator className="bg-border" />

        <div className="space-y-4">
          <Label>Mode</Label>
          <div className="flex gap-3">
            {(["dark", "light", "system"] as const).map((t) => (
              <button
                key={t}
                onClick={() => setTheme(t)}
                className={cn(
                  "px-4 py-2 rounded-lg text-sm capitalize border transition-colors",
                  theme === t
                    ? "bg-primary/10 text-primary border-primary/30"
                    : "bg-muted/30 text-muted-foreground border-border hover:text-foreground"
                )}
              >
                {t}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-4">
          <Label>Color Theme</Label>
          <div className="grid grid-cols-2 gap-3">
            {Object.entries(availableThemes).map(([key, config]) => (
              <button
                key={key}
                onClick={() => {
                  setSelectedTheme(key);
                  setCustomTheme(config);
                  toast.success(`${config.name} theme applied`);
                }}
                className={cn(
                  "p-3 rounded-lg border text-left transition-all",
                  selectedTheme === key ? "border-primary" : "border-border hover:border-primary/30"
                )}
              >
                <div className="flex items-center gap-2 mb-2">
                  <div className="flex gap-1">
                    <div className="h-4 w-4 rounded-full" style={{ backgroundColor: config.background }} />
                    <div className="h-4 w-4 rounded-full" style={{ backgroundColor: config.card }} />
                    <div className="h-4 w-4 rounded-full" style={{ backgroundColor: config.accent }} />
                  </div>
                  {selectedTheme === key && <Check className="h-3 w-3 text-primary ml-auto" />}
                </div>
                <p className="text-xs font-medium text-foreground">{config.name}</p>
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="glass-card p-6 space-y-4">
        <h3 className="text-sm font-semibold text-foreground">Layout Preferences</h3>
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-foreground">Compact Mode</p>
              <p className="text-xs text-muted-foreground">Reduce spacing and padding</p>
            </div>
            <Switch checked={compactMode} onCheckedChange={toggleCompactMode} />
          </div>
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-foreground">Sidebar Collapsed</p>
              <p className="text-xs text-muted-foreground">Start with sidebar collapsed</p>
            </div>
            <Switch checked={sidebarCollapsed} onCheckedChange={toggleSidebarCollapsed} />
          </div>
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-foreground">Animations</p>
              <p className="text-xs text-muted-foreground">Enable UI animations</p>
            </div>
            <Switch checked={animations} onCheckedChange={toggleAnimations} />
          </div>
        </div>
      </div>
    </div>
  );
};

const ApiSettings = () => {
  const [masked, setMasked] = useState(true);
  const token = "tbk_live_a1b2c3d4e5f6g7h8i9j0";

  return (
    <div className="glass-card p-6 space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-foreground">API Settings</h2>
        <p className="text-sm text-muted-foreground mt-1">Manage your API credentials</p>
      </div>
      <Separator className="bg-border" />
      <div className="space-y-4 max-w-md">
        <div className="space-y-2">
          <Label>API Token</Label>
          <div className="flex gap-2">
            <Input
              value={masked ? "tbk_live_****************************" : token}
              disabled
              className="bg-muted/30 border-border text-muted-foreground font-mono text-xs"
            />
            <Button
              variant="outline"
              size="sm"
              className="border-border text-foreground shrink-0"
              onClick={() => {
                navigator.clipboard.writeText(token);
                toast.success("API token copied");
              }}
            >
              <Copy className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
        <Button variant="outline" size="sm" className="border-border text-foreground" onClick={() => toast.info("Token regeneration coming soon")}>
          <RefreshCw className="h-3.5 w-3.5 mr-2" /> Regenerate Token
        </Button>

        <Separator className="bg-border" />
        <div className="space-y-2">
          <Label>Webhook URL</Label>
          <Input placeholder="https://your-app.com/webhook" className="bg-muted/50 border-border" />
        </div>
        <Button className="bg-primary text-primary-foreground hover:bg-primary/90">Save</Button>
      </div>
    </div>
  );
};

const NotificationSettings = () => {
  const { notifications, updateNotifications } = useSettingsStore();

  const toggles = [
    { key: "email" as const, label: "Email Notifications", desc: "Receive email notifications" },
    { key: "queryCompletion" as const, label: "Query Completion", desc: "Alert when queries complete" },
    { key: "systemAlerts" as const, label: "System Alerts", desc: "Important system notifications" },
    { key: "weeklySummary" as const, label: "Weekly Summary", desc: "Weekly activity digest" },
  ];

  return (
    <div className="glass-card p-6 space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-foreground">Notifications</h2>
        <p className="text-sm text-muted-foreground mt-1">Configure your notification preferences</p>
      </div>
      <Separator className="bg-border" />
      <div className="space-y-4">
        {toggles.map(({ key, label, desc }) => (
          <div key={key} className="flex items-center justify-between">
            <div>
              <p className="text-sm text-foreground">{label}</p>
              <p className="text-xs text-muted-foreground">{desc}</p>
            </div>
            <Switch
              checked={notifications[key]}
              onCheckedChange={(v) => updateNotifications({ [key]: v })}
            />
          </div>
        ))}
      </div>
    </div>
  );
};

const PreferencesSettings = () => {
  const { defaultChartType, setDefaultChartType, queryTimeout, setQueryTimeout, resultRowLimit, setResultRowLimit } = useSettingsStore();

  return (
    <div className="glass-card p-6 space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-foreground">Preferences</h2>
        <p className="text-sm text-muted-foreground mt-1">Set your default preferences</p>
      </div>
      <Separator className="bg-border" />
      <div className="space-y-4 max-w-md">
        <div className="space-y-2">
          <Label>Default Chart Type</Label>
          <Select value={defaultChartType} onValueChange={setDefaultChartType}>
            <SelectTrigger className="bg-muted/50 border-border"><SelectValue /></SelectTrigger>
            <SelectContent>
              {["bar", "line", "pie", "area", "scatter"].map((t) => (
                <SelectItem key={t} value={t} className="capitalize">{t}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-2">
          <Label>Query Timeout (seconds)</Label>
          <Select value={String(queryTimeout)} onValueChange={(v) => setQueryTimeout(Number(v))}>
            <SelectTrigger className="bg-muted/50 border-border"><SelectValue /></SelectTrigger>
            <SelectContent>
              {[15, 30, 60, 120].map((t) => (
                <SelectItem key={t} value={String(t)}>{t}s</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-2">
          <Label>Result Row Limit</Label>
          <Select value={String(resultRowLimit)} onValueChange={(v) => setResultRowLimit(Number(v))}>
            <SelectTrigger className="bg-muted/50 border-border"><SelectValue /></SelectTrigger>
            <SelectContent>
              {[50, 100, 250, 500, 1000].map((t) => (
                <SelectItem key={t} value={String(t)}>{t} rows</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>
    </div>
  );
};

const DangerZone = () => (
  <div className="glass-card p-6 space-y-6 border-destructive/20">
    <div>
      <h2 className="text-lg font-semibold text-destructive">Danger Zone</h2>
      <p className="text-sm text-muted-foreground mt-1">Irreversible actions</p>
    </div>
    <Separator className="bg-border" />
    <div className="flex items-center justify-between p-4 rounded-lg border border-destructive/20">
      <div>
        <p className="text-sm font-medium text-foreground">Delete Organization</p>
        <p className="text-xs text-muted-foreground">This will permanently delete all data</p>
      </div>
      <Button
        variant="outline"
        size="sm"
        className="border-destructive/30 text-destructive hover:bg-destructive/10"
        onClick={() => toast.error("This action is disabled in demo mode")}
      >
        Delete Organization
      </Button>
    </div>
  </div>
);

export default Settings;
