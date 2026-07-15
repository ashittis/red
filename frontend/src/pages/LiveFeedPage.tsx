import type { IngestionItem } from "../types";
import { useApi } from "../hooks/useApi";
import { PageHeader } from "../components/StatCard";
import { Card, CardContent } from "../components/ui/card";
import { Progress } from "../components/ui/progress";
import { Skeleton } from "../components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { shortDate } from "../lib/format";

export default function LiveFeedPage() {
  const { data, loading, error } = useApi<IngestionItem[]>("/api/ingestion/items?limit=100", [], { intervalMs: 30000 });

  return (
    <div className="p-4 sm:p-6 space-y-5">
      <PageHeader title="Live Feed" subtitle="Layer 1 — ingested, DMK-relevant articles that cleared the gate." />

      {loading && <Skeleton className="h-64 w-full rounded-lg" />}
      {error && <div className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-[13px] text-danger">{error}</div>}
      {data && data.length === 0 && (
        <div className="rounded-xl border border-dashed border-border bg-card/50 px-6 py-12 text-center text-[14px] text-foreground">No ingested items yet</div>
      )}

      {data && data.length > 0 && (
        <Card>
          <CardContent className="px-0 py-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="pl-5">Title</TableHead>
                  <TableHead>Source</TableHead>
                  <TableHead>Published</TableHead>
                  <TableHead className="pr-5">Relevance</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.map((it) => {
                  const rel = Math.round((it.dmk_relevance_score ?? 0) * 100);
                  return (
                    <TableRow key={it.id}>
                      <TableCell className="pl-5 max-w-lg whitespace-normal text-foreground">{it.title}</TableCell>
                      <TableCell className="text-muted-foreground">{it.source_name}</TableCell>
                      <TableCell className="text-muted-foreground">{shortDate(it.published_at)}</TableCell>
                      <TableCell className="pr-5">
                        <div className="flex items-center gap-2 w-28">
                          <Progress value={rel} className="h-1.5" />
                          <span className="text-[11px] font-mono tabular-nums text-muted-foreground">{rel}%</span>
                        </div>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
