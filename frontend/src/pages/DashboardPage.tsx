import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CheckCircle2, FileText, Newspaper, Users, Workflow } from "lucide-react";
import type { Brief, LeaderRosterItem, PipelineRun } from "../types";
import { useApi } from "../hooks/useApi";
import { api, ApiError } from "../api/client";
import { chartTokens } from "../components/ChartTheme";
import StatCard, { PageHeader } from "../components/StatCard";
import StatusBadge from "../components/StatusBadge";
import { GradientCard } from "../components/ui/gradient-card";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Progress } from "../components/ui/progress";
import { Skeleton } from "../components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { dailySeries, monthOverMonthDelta } from "../lib/dash";
import { firstSentence, shortDate, topicLabel } from "../lib/format";

const HUES = ["#b30000", "#fd8973", "#ffbf65", "#137a55", "#5c6b77"];

export default function DashboardPage() {
  const briefs = useApi<Brief[]>("/api/briefs", [], { intervalMs: 60000 });
  const leaders = useApi<LeaderRosterItem[]>("/api/leaders", [], { intervalMs: 60000 });
  const runs = useApi<PipelineRun[]>("/api/pipeline-runs", [], { intervalMs: 60000 });
  const navigate = useNavigate();
  const [running, setRunning] = useState(false);

  const list = useMemo(() => briefs.data ?? [], [briefs.data]);
  const loading = briefs.loading || leaders.loading || runs.loading;

  const validated = list.filter((b) => b.status === "validated").length;
  const flagged = list.filter((b) => b.status === "flagged").length;
  const total = list.length;
  const leaderCount = (leaders.data ?? []).length;
  const pipelineItems = (runs.data ?? []).reduce((n, r) => n + (r.item_count ?? 0), 0);
  const delta = monthOverMonthDelta(list);
  const validatedPct = total ? Math.round((validated / total) * 100) : 0;

  const series = dailySeries(list, 7);
  const barData = series.xLabels.map((name, i) => ({
    name,
    validated: series.validated[i],
    flagged: series.flagged[i],
  }));

  const statusData = [
    { name: "Validated", value: validated, color: "var(--color-success)" },
    { name: "Needs review", value: flagged, color: "var(--color-warning)" },
  ].filter((d) => d.value > 0);

  const recent = useMemo(
    () => [...list].sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? "")),
    [list],
  );
  const highlight = recent.filter((b) => b.salience === "high").slice(0, 3);
  const cards = (highlight.length > 0 ? highlight : recent).slice(0, 3);

  async function runBriefs() {
    setRunning(true);
    try {
      await api.post("/api/briefs/run");
      briefs.reload();
      runs.reload();
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 409)) console.error(e);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="p-4 sm:p-6 space-y-5">
      <PageHeader
        title="Dashboard"
        subtitle="Where the strategy pipeline stands right now."
        actions={
          <Button onClick={runBriefs} disabled={running}>
            <Workflow /> {running ? "Running…" : "Run briefs"}
          </Button>
        }
      />

      {/* hero */}
      <div className="brand-gradient rounded-xl p-5 text-white">
        <p className="text-[12px] uppercase tracking-[0.08em] opacity-80">RED — DMK Strategy Desk</p>
        <h2 className="text-white text-[22px] font-semibold mt-1">
          {validatedPct}% of briefs validated against DMK ideology
        </h2>
        <p className="text-[12px] opacity-90 mt-1">
          {total} briefs · {flagged} awaiting human review · {leaderCount} leaders in roster
        </p>
      </div>

      {/* KPI cards */}
      {loading ? (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-[104px] rounded-lg" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-5 gap-3">
          <StatCard tone="info" icon={Newspaper} label="Active Briefs" value={total} sub={delta !== null ? `${delta >= 0 ? "+" : ""}${delta}% vs prev 30d` : "all time"} />
          <StatCard tone="success" icon={CheckCircle2} label="Validated" value={validated} sub={`${validatedPct}% of total`} />
          <StatCard tone="warning" icon={FileText} label="Needs Review" value={flagged} sub="human check" />
          <StatCard tone="neutral" icon={Users} label="Leaders" value={leaderCount} sub="in roster" />
          <StatCard tone="info" icon={Workflow} label="Pipeline Items" value={pipelineItems} sub="all layers" />
        </div>
      )}

      {/* gradient highlight cards */}
      {cards.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {cards.map((b, i) => {
            const conf = Math.round((b.ideology?.confidence ?? 0) * 100);
            return (
              <GradientCard
                key={b.id}
                accentColor={HUES[i % HUES.length]}
                badgeText={b.salience === "high" ? "High salience" : topicLabel(b.primary_topic)}
                title={topicLabel(b.primary_topic)}
                subtitle={`${b.n_articles} article${b.n_articles === 1 ? "" : "s"} · ${shortDate(b.created_at ?? b.window_end)}`}
                ctaText="Open brief"
                onClick={() => navigate(`/briefs?brief=${b.id}`)}
              >
                <p className="text-[12px] text-foreground/80 line-clamp-2 mb-3">{firstSentence(b.significance, 110)}</p>
                <div className="flex items-center justify-between mb-1 text-[11px] text-muted-foreground">
                  <span>Ideology confidence</span>
                  <span className="font-mono tabular-nums font-medium text-foreground">{conf}%</span>
                </div>
                <div className="h-1.5 rounded-full bg-muted overflow-hidden">
                  <div className={b.status === "validated" ? "sunset-bar-ok h-full" : "sunset-bar-amber h-full"} style={{ width: `${conf}%` }} />
                </div>
              </GradientCard>
            );
          })}
        </div>
      )}

      {/* charts */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="md:col-span-2">
          <CardHeader>
            <CardTitle className="text-[11px] uppercase tracking-wider text-muted-foreground">Briefs per day · last 7 days</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={barData} margin={{ left: 8, right: 8, top: 4, bottom: 4 }} barGap={2}>
                <CartesianGrid {...chartTokens.grid} vertical={false} />
                <XAxis dataKey="name" tick={chartTokens.axisTick} axisLine={false} tickLine={false} />
                <YAxis tick={chartTokens.axisTick} axisLine={false} tickLine={false} allowDecimals={false} />
                <Tooltip
                  contentStyle={chartTokens.tooltip.contentStyle}
                  labelStyle={chartTokens.tooltip.labelStyle}
                  itemStyle={chartTokens.tooltip.itemStyle}
                  cursor={chartTokens.tooltip.cursor}
                />
                <Bar dataKey="validated" stackId="a" fill="var(--color-success)" radius={[0, 0, 0, 0]} />
                <Bar dataKey="flagged" stackId="a" fill="var(--color-warning)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-[11px] uppercase tracking-wider text-muted-foreground">By status</CardTitle>
          </CardHeader>
          <CardContent>
            {statusData.length > 0 ? (
              <ResponsiveContainer width="100%" height={240}>
                <PieChart>
                  <Pie data={statusData} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={56} outerRadius={88} paddingAngle={2} stroke="var(--card)" strokeWidth={2}>
                    {statusData.map((d, i) => (
                      <Cell key={i} fill={d.color} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={chartTokens.tooltip.contentStyle} labelStyle={chartTokens.tooltip.labelStyle} itemStyle={chartTokens.tooltip.itemStyle} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <p className="text-[12px] text-muted-foreground py-12 text-center">No briefs yet.</p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* recent briefs table */}
      <Card>
        <CardHeader>
          <CardTitle className="text-[11px] uppercase tracking-wider text-muted-foreground">Recent Briefs</CardTitle>
        </CardHeader>
        <CardContent className="px-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-5">Brief</TableHead>
                <TableHead>Topic</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Confidence</TableHead>
                <TableHead className="pr-5">Updated</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {recent.slice(0, 8).map((b) => {
                const conf = Math.round((b.ideology?.confidence ?? 0) * 100);
                return (
                  <TableRow key={b.id} className="cursor-pointer" onClick={() => navigate(`/briefs?brief=${b.id}`)}>
                    <TableCell className="pl-5 max-w-md whitespace-normal">
                      <span className="font-medium text-foreground line-clamp-1">{firstSentence(b.significance, 90)}</span>
                    </TableCell>
                    <TableCell className="text-muted-foreground">{topicLabel(b.primary_topic)}</TableCell>
                    <TableCell>
                      <StatusBadge status={b.status} />
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-2 w-32">
                        <Progress value={conf} className="h-1.5" />
                        <span className="text-[11px] font-mono tabular-nums text-muted-foreground">{conf}%</span>
                      </div>
                    </TableCell>
                    <TableCell className="pr-5 text-muted-foreground">{shortDate(b.created_at ?? b.window_end)}</TableCell>
                  </TableRow>
                );
              })}
              {recent.length === 0 && (
                <TableRow>
                  <TableCell colSpan={5} className="text-center text-muted-foreground py-10">
                    No briefs yet. Run Layer 2 to generate the first briefs.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
