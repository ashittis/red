import type { LucideIcon } from "lucide-react";
import { cn } from "./ui/utils";

export type Tone = "info" | "success" | "warning" | "danger" | "neutral";

const TONE: Record<Tone, { bg: string; border: string; accent: string; value: string; icon: string }> = {
  info: { bg: "bg-primary/10", border: "border-primary/20", accent: "bg-primary", value: "text-foreground", icon: "text-primary" },
  success: { bg: "bg-success/10", border: "border-success/20", accent: "bg-success", value: "text-success", icon: "text-success" },
  warning: { bg: "bg-warning/10", border: "border-warning/20", accent: "bg-warning", value: "text-warning", icon: "text-warning" },
  danger: { bg: "bg-danger/10", border: "border-danger/20", accent: "bg-danger", value: "text-danger", icon: "text-danger" },
  neutral: { bg: "bg-card", border: "border-border", accent: "bg-foreground/40", value: "text-foreground", icon: "text-muted-foreground" },
};

// KPI stat card — ported from Ledger's ProducerDashboard tone-cards.
export default function StatCard({
  label,
  value,
  sub,
  tone = "neutral",
  icon: Icon,
}: {
  label: string;
  value: string | number;
  sub?: string;
  tone?: Tone;
  icon: LucideIcon;
}) {
  const t = TONE[tone];
  return (
    <div className={cn("relative overflow-hidden rounded-lg border p-4 flex flex-col gap-2", t.bg, t.border)}>
      <div className="flex items-center justify-between">
        <p className="text-[11px] uppercase tracking-[0.04em] text-muted-foreground font-medium">{label}</p>
        <Icon size={13} strokeWidth={1.5} className={t.icon} />
      </div>
      <p
        className={cn(
          "text-[20px] sm:text-[24px] md:text-[26px] font-semibold font-mono tabular-nums tracking-[-0.02em] leading-none truncate",
          t.value,
        )}
      >
        {value}
      </p>
      {sub && <p className="text-[11px] text-muted-foreground truncate">{sub}</p>}
    </div>
  );
}

// A simple page header band (title + optional subtitle + actions) used by pages.
export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div>
        <h1>{title}</h1>
        {subtitle && <p className="text-[12px] text-muted-foreground mt-0.5">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}
