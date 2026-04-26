/**
 * KPICard — Bloomberg-style KPI tile for the DAF Cockpit.
 *
 * Visual spec:
 *  - 0px border-radius (sharp corners)
 *  - 2px bottom accent bar (gold = neutral, green = good, red = bad)
 *  - Uppercase 9px label, 24px monospace value
 *  - Optional subtitle / delta line
 */

interface KPICardProps {
  /** Card label (uppercase, 9px) */
  title: string;
  /** Primary metric value — rendered in monospace */
  value: string;
  /** Secondary line (subtitle or delta description) */
  subtitle?: string;
  /** Trend direction for accent bar colour */
  trend?: "up" | "down" | "neutral";
  /** Whether "up" is a positive signal (e.g. revenue = true, overdue = false) */
  positiveIsUp?: boolean;
  /** Skeleton loading state */
  loading?: boolean;
}

/** Maps trend + polarity to a semantic colour */
function accentColor(
  trend: KPICardProps["trend"],
  positiveIsUp: boolean
): string {
  if (!trend || trend === "neutral") return "#C8A84B"; // gold
  const good =
    (trend === "up" && positiveIsUp) || (trend === "down" && !positiveIsUp);
  return good ? "#34D399" : "#F87171";
}

export function KPICard({
  title,
  value,
  subtitle,
  trend,
  positiveIsUp = true,
  loading = false,
}: KPICardProps) {
  if (loading) {
    return (
      <div
        className="relative p-4 animate-pulse"
        style={{ background: "#0C1829", border: "1px solid #1C3050" }}
      >
        <div
          className="h-2 w-2/3 mb-4"
          style={{ background: "#2A4570" }}
        />
        <div
          className="h-7 w-3/4 mb-2"
          style={{ background: "#243C60" }}
        />
        <div
          className="h-2 w-1/2"
          style={{ background: "#1C3050" }}
        />
        {/* Accent bar placeholder */}
        <div
          className="absolute bottom-0 left-0 right-0 h-[2px]"
          style={{ background: "#1C3050" }}
        />
      </div>
    );
  }

  const barColor = accentColor(trend, positiveIsUp);

  return (
    <div
      className="relative flex flex-col p-4"
      style={{ background: "#0C1829", border: "1px solid #1C3050" }}
    >
      {/* Label */}
      <p
        className="text-[9px] font-semibold tracking-[0.14em] uppercase mb-1.5"
        style={{ color: "#4A6B8A" }}
      >
        {title}
      </p>

      {/* Value */}
      <p
        className="text-2xl font-medium font-mono leading-none mb-2"
        style={{ color: "#E4ECF7" }}
      >
        {value}
      </p>

      {/* Subtitle */}
      {subtitle && (
        <p
          className="text-[10px] font-mono mt-auto"
          style={{ color: "#8BAAC8" }}
        >
          {subtitle}
        </p>
      )}

      {/* Bottom accent bar */}
      <div
        className="absolute bottom-0 left-0 right-0 h-[2px]"
        style={{ background: barColor }}
      />
    </div>
  );
}
