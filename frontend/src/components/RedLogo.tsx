// RED brand mark — two overlapping rounded squares; the overlap darkens via a
// multiply blend, matching the brand logo. Pure SVG, no asset file needed.
export default function RedLogo({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 64 64"
      className={className}
      role="img"
      aria-label="RED"
      style={{ isolation: "isolate" }}
      xmlns="http://www.w3.org/2000/svg"
    >
      <rect x="26" y="6" width="32" height="32" rx="9" fill="#b30000" />
      <rect x="6" y="26" width="32" height="32" rx="9" fill="#b30000" style={{ mixBlendMode: "multiply" }} />
    </svg>
  );
}
