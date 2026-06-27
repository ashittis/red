// Small presentation helpers shared across screens.

export function sourceInitials(name: string): string {
  const words = name.replace(/[^\p{L}\s]/gu, "").trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return "?";
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}

export function firstSentence(text: string, max = 120): string {
  const t = (text ?? "").trim();
  if (!t) return "(no summary)";
  const m = t.match(/^.*?[.!?](\s|$)/);
  const s = (m ? m[0] : t).trim();
  return s.length > max ? s.slice(0, max - 1).trimEnd() + "…" : s;
}

export function windowLabel(start: string | null, end: string | null): string | null {
  if (!start || !end) return null;
  const a = new Date(start).getTime();
  const b = new Date(end).getTime();
  if (Number.isNaN(a) || Number.isNaN(b)) return null;
  const hours = Math.max(0, Math.round((b - a) / 3_600_000));
  if (hours < 1) return "<1h";
  if (hours < 48) return `${hours}h`;
  return `${Math.round(hours / 24)}d`;
}

export function shortDate(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

// Opposition entities, minus the "none" sentinel.
export function realOpposition(list: string[]): string[] {
  return (list ?? []).filter((x) => x && x.toLowerCase() !== "none");
}

export function topicLabel(t: string): string {
  return (t ?? "").replace(/_/g, " ").toUpperCase();
}
