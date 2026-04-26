/**
 * MetricsStrip — 6-cell horizontal Bloomberg-style metrics bar.
 *
 * Each cell shows a 9px uppercase label, a 14px monospace value,
 * and an optional colored delta indicator.
 * Cells are separated by 1px vertical dividers.
 */

type DeltaType = "positive" | "negative" | "warning" | "neutral";

export interface MetricCell {
  label: string;
  value: string;
  delta?: string;
  deltaType?: DeltaType;
}

interface MetricsStripProps {
  cells: MetricCell[];
}

const DELTA_COLORS: Record<DeltaType, string> = {
  positive: "#34D399",
  negative: "#F87171",
  warning:  "#FBBF24",
  neutral:  "#4A6B8A",
};

export function MetricsStrip({ cells }: MetricsStripProps) {
  return (
    <div
      className="flex border-b border-nl-border w-full"
      style={{ background: "#0C1829" }}
      role="region"
      aria-label="Métriques clés"
    >
      {cells.map((cell, i) => (
        <div
          key={i}
          className="flex-1 flex flex-col justify-center px-4 py-2.5 min-w-0"
          style={{
            borderRight: i < cells.length - 1 ? "1px solid #1C3050" : undefined,
          }}
        >
          <span
            className="text-[9px] font-semibold tracking-[0.12em] uppercase block truncate mb-0.5"
            style={{ color: "#4A6B8A" }}
          >
            {cell.label}
          </span>
          <div className="flex items-baseline gap-2">
            <span
              className="text-sm font-medium font-mono"
              style={{ color: "#E4ECF7" }}
            >
              {cell.value}
            </span>
            {cell.delta && (
              <span
                className="text-[10px] font-mono shrink-0"
                style={{ color: DELTA_COLORS[cell.deltaType ?? "neutral"] }}
              >
                {cell.delta}
              </span>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
