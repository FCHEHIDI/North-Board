/**
 * TreasuryBalanceCard — bank accounts table with balances by currency.
 * Bloomberg dark theme: 0px radius, monospace figures, header + rows.
 */
import type { TreasurySummary } from "@/lib/api";
import { formatCAD, formatUSD } from "@/lib/format";

interface TreasuryBalanceCardProps {
  data: TreasurySummary;
}

export function TreasuryBalanceCard({ data }: TreasuryBalanceCardProps) {
  const activeAccounts = data.accounts.filter((a) => a.is_active);

  return (
    <div style={{ background: "#0C1829", border: "1px solid #1C3050" }}>
      {/* Card header */}
      <div
        className="flex items-center justify-between px-5 py-3 border-b"
        style={{ borderColor: "#1C3050" }}
      >
        <p
          className="text-[9px] font-semibold tracking-[0.14em] uppercase"
          style={{ color: "#4A6B8A" }}
        >
          Trésorerie — Comptes bancaires
        </p>
        {data.unreconciled_count > 0 && (
          <span
            className="text-[9px] font-bold px-2 py-0.5 tracking-wide uppercase"
            style={{
              background: "rgba(251,191,36,0.12)",
              color: "#FBBF24",
            }}
          >
            {data.unreconciled_count} non-rapprochées
          </span>
        )}
      </div>

      {/* Account rows */}
      <div>
        {activeAccounts.map((account, i) => (
          <div
            key={account.id}
            className="flex items-center gap-3 px-5 py-3"
            style={{
              borderBottom:
                i < activeAccounts.length - 1 ? "1px solid #1C3050" : undefined,
            }}
          >
            {/* Institution code */}
            <div
              className="w-6 h-6 flex items-center justify-center text-[9px] font-bold flex-shrink-0"
              style={{ background: "#1C3050", color: "#8BAAC8" }}
            >
              {account.institution?.slice(0, 2).toUpperCase() ?? "??"}
            </div>

            {/* Name + institution */}
            <div className="flex-1 min-w-0">
              <p
                className="text-xs font-medium truncate"
                style={{ color: "#E4ECF7" }}
              >
                {account.name}
              </p>
              <p className="text-[10px]" style={{ color: "#4A6B8A" }}>
                {account.institution} · {account.currency}
              </p>
            </div>

            {/* Balance */}
            <p
              className="text-sm font-medium font-mono flex-shrink-0"
              style={{ color: "#E4ECF7" }}
            >
              {account.currency === "CAD"
                ? formatCAD(parseFloat(account.current_balance))
                : formatUSD(parseFloat(account.current_balance))}
            </p>
          </div>
        ))}
      </div>

      {/* Totals footer */}
      <div
        className="px-5 py-3 border-t"
        style={{ borderColor: "#243C60", background: "#112236" }}
      >
        <div className="flex items-center justify-between">
          <span
            className="text-[9px] font-semibold tracking-[0.12em] uppercase"
            style={{ color: "#4A6B8A" }}
          >
            Total CAD
          </span>
          <span
            className="text-sm font-semibold font-mono"
            style={{ color: "#C8A84B" }}
          >
            {formatCAD(parseFloat(data.total_cad_balance))}
          </span>
        </div>
        {parseFloat(data.total_usd_balance) !== 0 && (
          <div className="flex items-center justify-between mt-1.5">
            <span
              className="text-[9px] font-semibold tracking-[0.12em] uppercase"
              style={{ color: "#4A6B8A" }}
            >
              Total USD
            </span>
            <span
              className="text-sm font-semibold font-mono"
              style={{ color: "#8BAAC8" }}
            >
              {formatUSD(parseFloat(data.total_usd_balance))}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}

