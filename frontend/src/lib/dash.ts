import type { Brief } from "../types";

// Client-side aggregates for the Dashboard (the API is read-mostly and returns no stats).

const DAY = "Sun Mon Tue Wed Thu Fri Sat".split(" ");

// Best available timestamp for a brief: when it was generated, else the event window end.
function briefDate(b: Brief): Date | null {
  const iso = b.created_at ?? b.window_end;
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

function dayKey(d: Date): string {
  return d.toISOString().slice(0, 10);
}

export type DaySeries = {
  xLabels: string[];
  total: number[];
  validated: number[];
  flagged: number[];
};

// Bucket briefs into the last `days` calendar days (ending today).
export function dailySeries(briefs: Brief[], days = 7): DaySeries {
  const today = new Date();
  const buckets: { key: string; label: string }[] = [];
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(today);
    d.setDate(today.getDate() - i);
    buckets.push({ key: dayKey(d), label: DAY[d.getDay()] });
  }
  const idx = new Map(buckets.map((b, i) => [b.key, i]));
  const total = new Array(days).fill(0);
  const validated = new Array(days).fill(0);
  const flagged = new Array(days).fill(0);

  for (const b of briefs) {
    const d = briefDate(b);
    if (!d) continue;
    const i = idx.get(dayKey(d));
    if (i === undefined) continue;
    total[i] += 1;
    if (b.status === "validated") validated[i] += 1;
    else flagged[i] += 1;
  }
  return { xLabels: buckets.map((b) => b.label), total, validated, flagged };
}

// % change of briefs in the last 30 days vs the prior 30 days. Null when no baseline.
export function monthOverMonthDelta(briefs: Brief[]): number | null {
  const now = Date.now();
  const D30 = 30 * 24 * 3600 * 1000;
  let recent = 0;
  let prior = 0;
  for (const b of briefs) {
    const d = briefDate(b);
    if (!d) continue;
    const age = now - d.getTime();
    if (age <= D30) recent += 1;
    else if (age <= 2 * D30) prior += 1;
  }
  if (prior === 0) return null;
  return Math.round(((recent - prior) / prior) * 100);
}

// Upcoming/recent brief "events" placed onto a 7-day strip for the deadline calendar.
export type CalEvent = { day: number; month: string; topic: string; status: "validated" | "flagged" };

export function calendarWeek(briefs: Brief[], days = 7): { cols: { day: number; label: string; month: string }[]; events: (CalEvent & { col: number })[] } {
  const today = new Date();
  const cols: { day: number; label: string; month: string; key: string }[] = [];
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(today);
    d.setDate(today.getDate() - i);
    cols.push({
      day: d.getDate(),
      label: DAY[d.getDay()],
      month: d.toLocaleString("en", { month: "short" }),
      key: dayKey(d),
    });
  }
  const idx = new Map(cols.map((c, i) => [c.key, i]));
  const events: (CalEvent & { col: number })[] = [];
  for (const b of briefs) {
    const d = briefDate(b);
    if (!d) continue;
    const col = idx.get(dayKey(d));
    if (col === undefined) continue;
    events.push({ col, day: d.getDate(), month: cols[col].month, topic: b.primary_topic, status: b.status });
  }
  return { cols: cols.map(({ day, label, month }) => ({ day, label, month })), events };
}
