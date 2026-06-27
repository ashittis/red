import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import type { LeaderRosterItem } from "../types";
import { useApi } from "../hooks/useApi";
import { PageHeader } from "../components/StatCard";
import { Skeleton } from "../components/ui/skeleton";

function initials(name: string): string {
  const parts = name.replace(/[^\p{L}\s.]/gu, "").trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

// Leader headshot with graceful fallback: shows the Wikipedia/ECI photo when present and
// it loads; otherwise (no photo_url, or a broken/blocked image) renders an initials avatar.
function LeaderAvatar({ name, photoUrl }: { name: string; photoUrl: string | null }) {
  const [failed, setFailed] = useState(false);
  if (photoUrl && !failed) {
    return (
      <img
        src={photoUrl}
        alt={name}
        loading="lazy"
        onError={() => setFailed(true)}
        className="h-11 w-11 shrink-0 rounded-full border border-primary/20 object-cover"
      />
    );
  }
  return (
    <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full border border-primary/20 bg-primary/10 text-[13px] font-semibold text-primary">
      {initials(name)}
    </span>
  );
}

export default function LeaderRosterPage() {
  const { data, loading, error } = useApi<LeaderRosterItem[]>("/api/leaders");

  return (
    <div className="p-4 sm:p-6 space-y-5">
      <PageHeader title="Leaders" subtitle="DMK leaders — Layer 3 routes briefs to each and drafts their speeches." />

      {loading && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-28 rounded-lg" />)}
        </div>
      )}
      {error && <div className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-[13px] text-danger">{error}</div>}

      {data && data.length > 0 && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.map((l) => (
            <Link
              key={l.id}
              to={`/leaders/${l.id}`}
              style={{
                backgroundImage:
                  "linear-gradient(135deg, #b3000014 0%, #b300000a 40%, transparent 70%), radial-gradient(120% 90% at 100% 0%, #b3000010 0%, transparent 55%)",
              }}
              className="relative rounded-2xl border border-border bg-card shadow-sm hover:shadow-lg transition-all group p-4 flex items-start gap-3 overflow-hidden"
            >
              <LeaderAvatar name={l.name} photoUrl={l.photo_url} />
              <div className="min-w-0 flex-1">
                <p className="text-[14px] font-semibold text-foreground truncate tracking-[-0.01em]">{l.name}</p>
                <p className="text-[12px] text-muted-foreground line-clamp-2">{l.role}</p>
                <span className="mt-2 inline-flex items-center rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary tabular-nums">
                  {l.brief_count_30d} brief{l.brief_count_30d === 1 ? "" : "s"} · 30d
                </span>
              </div>
              <ChevronRight size={14} strokeWidth={1.5} className="text-muted-foreground group-hover:text-foreground transition-colors shrink-0 mt-1" />
            </Link>
          ))}
        </div>
      )}

      {data && data.length === 0 && (
        <div className="rounded-xl border border-dashed border-border bg-card/50 px-6 py-12 text-center text-[14px] text-foreground">
          No leader profiles found
        </div>
      )}
    </div>
  );
}
