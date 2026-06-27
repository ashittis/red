"use client";

/**
 * Recharts theming tokens. Recharts doesn't read CSS variables via Tailwind
 * classes, so every <XAxis>, <YAxis>, <CartesianGrid>, <Tooltip>, <Bar>, <Line>
 * needs explicit style props. Spread these into chart components for a
 * consistent Linear-style look across the app.
 */

export const chartTokens = {
  axisTick: {
    fontSize: 11,
    fill: "var(--chart-axis)",
    fontFamily: "var(--font-mono)",
  } as const,

  grid: {
    stroke: "var(--chart-grid)",
    strokeDasharray: "2 4",
  } as const,

  tooltip: {
    contentStyle: {
      background: "var(--card)",
      border: "1px solid var(--border)",
      borderRadius: 6,
      fontSize: 12,
      padding: "8px 10px",
      boxShadow: "0 4px 12px rgba(10,14,26,0.08)",
    },
    labelStyle: {
      color: "var(--muted-foreground)",
      fontSize: 11,
      marginBottom: 2,
      fontWeight: 500,
    },
    itemStyle: {
      color: "var(--foreground)",
      fontSize: 12,
      fontFamily: "var(--font-mono)",
    },
    cursor: { fill: "var(--secondary)", opacity: 0.4 },
  } as const,

  legend: {
    wrapperStyle: { fontSize: 11, color: "var(--muted-foreground)" },
  } as const,

  series: {
    primary: "var(--chart-1)",
    muted: "var(--chart-2)",
    success: "var(--chart-3)",
    warning: "var(--chart-4)",
    accent: "var(--chart-5)",
  } as const,
};
