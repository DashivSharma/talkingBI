export interface User {
  id: string;
  email: string;
  full_name: string;
  avatar_url?: string;
  created_at: string;
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  plan: "free" | "pro" | "enterprise";
  created_at: string;
}

export interface AuthState {
  user: User | null;
  organization: Organization | null;
  token: string | null;
  isAuthenticated: boolean;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  company_name: string;
  company_slug: string;
  admin_full_name: string;
  admin_email: string;
  password: string;
}

export interface DataSource {
  id: string;
  name: string;
  type: "postgresql" | "mysql" | "sqlite";
  status: "pending" | "valid" | "invalid" | "ingesting" | "ready";
  connection_string: string;
  last_validated?: string;
  created_at: string;
  schema?: DataSourceSchema;
}

export interface DataSourceSchema {
  tables: Array<{
    name: string;
    columns: Array<{
      name: string;
      type: string;
      nullable: boolean;
    }>;
    relationships: Array<{
      from_column: string;
      to_table: string;
      to_column: string;
    }>;
  }>;
}

export interface BIInsight {
  type: "trend" | "comparison" | "anomaly" | "top_contributors";
  title: string;
  description?: string;
  metrics?: Record<string, number | string>;
}

export interface ChartSpec {
  chart_type: "line" | "bar" | "pie" | "area" | "scatter";
  x_axis?: string;
  y_axis?: string;
  data?: Array<Record<string, unknown>>;
  confidence: number;
  reason: string;
}

export interface SQLStep {
  step_id: string;
  sql?: string;
  error?: string;
  confidence?: number;
  result?: unknown;
}

export interface BIResponse {
  id: string;
  question: string;
  intent_type: string;
  intent_confidence: number;
  answer: string;
  insights: BIInsight[];
  chart_spec: ChartSpec | null;
  recommendations: string[];
  sql_used: SQLStep[];
  created_at: string;
  is_favorite?: boolean;
}

export interface QueryHistoryItem {
  id: string;
  question: string;
  intent_type: string;
  intent_confidence: number;
  status: "success" | "error" | "pending";
  created_at: string;
  response?: BIResponse;
}

export interface ChatSession {
  id: string;
  title: string;
  messages: ChatMessage[];
  created_at: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  response?: BIResponse;
  created_at: string;
}

export interface ThemeConfig {
  name: string;
  background: string;
  card: string;
  accent: string;
}

export interface AppSettings {
  theme: "dark" | "light" | "system";
  customTheme?: ThemeConfig;
  compactMode: boolean;
  sidebarCollapsed: boolean;
  animations: boolean;
  defaultChartType: string;
  queryTimeout: number;
  resultRowLimit: number;
  notifications: {
    email: boolean;
    queryCompletion: boolean;
    systemAlerts: boolean;
    weeklySummary: boolean;
  };
}
