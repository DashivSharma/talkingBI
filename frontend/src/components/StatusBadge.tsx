import { cn } from "@/lib/utils";

interface StatusBadgeProps {
  status: string;
  className?: string;
}

const statusStyles: Record<string, string> = {
  pending: "bg-warning/10 text-warning border-warning/20",
  valid: "bg-success/10 text-success border-success/20",
  invalid: "bg-destructive/10 text-destructive border-destructive/20",
  ingesting: "bg-info/10 text-info border-info/20",
  ready: "bg-success/10 text-success border-success/20",
  success: "bg-success/10 text-success border-success/20",
  error: "bg-destructive/10 text-destructive border-destructive/20",
  active: "bg-success/10 text-success border-success/20",
};

export const StatusBadge = ({ status, className }: StatusBadgeProps) => (
  <span
    className={cn(
      "inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border capitalize",
      statusStyles[status] || "bg-muted text-muted-foreground border-border",
      className
    )}
  >
    {status}
  </span>
);
