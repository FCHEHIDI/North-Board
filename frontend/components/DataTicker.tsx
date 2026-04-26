"use client";

/**
 * DataTicker — Bloomberg-style scrolling data strip at the top of the shell.
 *
 * Shows real-time market and financial context: FX rates, BdC policy rate,
 * provincial tax rates, upcoming remittance deadlines, and cash metrics.
 * Data is static/mock while the backend is offline.
 */

type TickerItemType = "positive" | "negative" | "warning" | "neutral";

interface TickerItem {
  label: string;
  value: string;
  delta: string;
  type: TickerItemType;
}

const TICKER_ITEMS: TickerItem[] = [
  { label: "USD/CAD", value: "1.3642", delta: "+0.0012", type: "positive" },
  { label: "EUR/CAD", value: "1.5201", delta: "-0.0034", type: "negative" },
  { label: "GBP/CAD", value: "1.7284", delta: "+0.0008", type: "positive" },
  { label: "TAUX BdC", value: "4.75 %", delta: "inchangé", type: "neutral" },
  { label: "TPS/GST", value: "5.0 %", delta: "Fédéral", type: "neutral" },
  { label: "TVQ/QST", value: "9.975 %", delta: "QC", type: "neutral" },
  { label: "HST", value: "13.0 %", delta: "ON", type: "neutral" },
  { label: "REMISE TPS", value: "15 fév", delta: "19 j restants", type: "warning" },
  { label: "REMISE TVQ", value: "28 fév", delta: "32 j restants", type: "neutral" },
  { label: "TRÉSORERIE 30J", value: "2 847 500 $", delta: "+4.2 %", type: "positive" },
  { label: "DSO", value: "42 j", delta: "+3 j m/m", type: "warning" },
  { label: "DPO", value: "38 j", delta: "-2 j m/m", type: "positive" },
];

const DELTA_COLOR: Record<TickerItemType, string> = {
  positive: "#34D399",
  negative: "#F87171",
  warning:  "#FBBF24",
  neutral:  "#4A6B8A",
};

export function DataTicker() {
  // Duplicate items to create a seamless infinite scroll
  const items = [...TICKER_ITEMS, ...TICKER_ITEMS];

  return (
    <div
      className="flex items-center h-7 border-b border-nl-border flex-shrink-0 overflow-hidden"
      style={{ background: "#040A14" }}
      role="marquee"
      aria-label="Données financières en temps réel"
    >
      {/* Static "LIVE" label */}
      <div
        className="flex items-center h-full px-3 border-r border-nl-border-strong flex-shrink-0 gap-1.5"
      >
        <span
          className="w-1.5 h-1.5 rounded-full flex-shrink-0 animate-pulse"
          style={{ background: "#34D399" }}
          aria-hidden="true"
        />
        <span
          className="text-[9px] font-bold tracking-[0.16em] uppercase"
          style={{ color: "#C8A84B" }}
        >
          LIVE
        </span>
      </div>

      {/* Scrolling track */}
      <div className="flex-1 overflow-hidden">
        <div className="ticker-track">
          {items.map((item, i) => (
            <div
              key={i}
              className="inline-flex items-center gap-2 px-4 h-7 border-r flex-shrink-0"
              style={{ borderColor: "#1C3050" }}
            >
              <span
                className="text-[9px] font-semibold tracking-[0.1em] uppercase"
                style={{ color: "#4A6B8A" }}
              >
                {item.label}
              </span>
              <span
                className="text-[10px] font-medium font-mono"
                style={{ color: "#E4ECF7" }}
              >
                {item.value}
              </span>
              {item.delta && (
                <span
                  className="text-[9px] font-mono"
                  style={{ color: DELTA_COLOR[item.type] }}
                >
                  {item.delta}
                </span>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
