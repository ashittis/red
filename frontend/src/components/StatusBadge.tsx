import { cn } from "./ui/utils";

// RED brief status pill — validated (green) / flagged "needs review" (amber),
// using Ledger's status-token colors via the dot-style badge.
export default function StatusBadge({ status }: { status: "validated" | "flagged" }) {
  const validated = status === "validated";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2 h-5 text-[11px] font-medium whitespace-nowrap",
        validated
          ? "bg-status-approved-bg text-status-approved-text"
          : "bg-status-flagged-bg text-status-flagged-text",
      )}
    >
      <span className={cn("w-1.5 h-1.5 rounded-full", validated ? "bg-success" : "bg-warning")} />
      {validated ? "Validated" : "Needs Review"}
    </span>
  );
}
