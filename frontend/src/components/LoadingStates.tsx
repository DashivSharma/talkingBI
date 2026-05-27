export const LoadingSpinner = ({ size = "md" }: { size?: "sm" | "md" | "lg" }) => {
  const sizeClasses = { sm: "h-4 w-4", md: "h-8 w-8", lg: "h-12 w-12" };
  return (
    <div className="flex items-center justify-center">
      <div
        className={`${sizeClasses[size]} animate-spin rounded-full border-2 border-muted border-t-primary`}
      />
    </div>
  );
};

export const ThinkingIndicator = () => (
  <div className="flex items-center gap-2 text-muted-foreground text-sm">
    <span>Thinking</span>
    <div className="thinking-dots flex gap-1">
      <span />
      <span />
      <span />
    </div>
  </div>
);

export const SkeletonCard = () => (
  <div className="glass-card p-6 space-y-4 animate-pulse">
    <div className="h-4 bg-muted rounded w-3/4" />
    <div className="h-4 bg-muted rounded w-1/2" />
    <div className="h-20 bg-muted rounded" />
  </div>
);

export const EmptyState = ({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) => (
  <div className="flex flex-col items-center justify-center py-16 text-center space-y-4">
    <div className="text-4xl text-muted-foreground">{icon}</div>
    <h3 className="text-lg font-medium text-foreground">{title}</h3>
    <p className="text-muted-foreground text-sm max-w-sm">{description}</p>
    {action}
  </div>
);
