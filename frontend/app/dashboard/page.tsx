"use client";

/**
 * DAF Cockpit — Tableau de bord NorthLedger.
 *
 * Layout (top → bottom):
 *   1. Page header (title + date + status badge)
 *   2. KPI grid — 4 cards (trésorerie, DSO, DPO, créances en souffrance)
 *   3. MetricsStrip — 6-cell Bloomberg secondary metrics
 *   4. Charts row — AR aging | AP aging
 *   5. Treasury accounts table
 */

import { KPICard } from "@/components/KPICard";
import { AgingChart } from "@/components/AgingChart";
import { TreasuryBalanceCard } from "@/components/TreasuryBalanceCard";
import { MetricsStrip } from "@/components/MetricsStrip";
import { useAuth } from "@/hooks/useAuth";
import { useKPIs } from "@/hooks/useKPIs";
import { computeDSO, formatCAD } from "@/lib/format";

export default function DashboardPage() {
  const { isSuccess: isAuthReady, isError: isAuthError } = useAuth();
  const { treasury, arAging, apAging, isLoading } = useKPIs(isAuthReady);

  // ── Derived KPIs ─────────────────────────────────────────────────────────────

  const treasuryCAD = treasury
    ? formatCAD(parseFloat(treasury.total_cad_balance))
    : "—";

  const dso = arAging
    ? computeDSO(
        parseFloat(arAging.current.total_amount),
        parseFloat(arAging.days_31_60.total_amount),
        parseFloat(arAging.days_61_90.total_amount),
        parseFloat(arAging.over_90.total_amount)
      )
    : null;

  const dpo = apAging
    ? computeDSO(
        parseFloat(apAging.current.total_amount),
        parseFloat(apAging.days_31_60.total_amount),
        parseFloat(apAging.days_61_90.total_amount),
        parseFloat(apAging.over_90.total_amount)
      )
    : null;

  const arOverdue = arAging
    ? parseFloat(arAging.days_31_60.total_amount) +
      parseFloat(arAging.days_61_90.total_amount) +
      parseFloat(arAging.over_90.total_amount)
    : null;

  const arTotalOutstanding = arAging
    ? parseFloat(arAging.total_outstanding)
    : null;

  const overdueRatio =
    arOverdue !== null && arTotalOutstanding && arTotalOutstanding > 0
      ? arOverdue / arTotalOutstanding
      : null;

  // ── Secondary metrics for MetricsStrip ───────────────────────────────────────

  const stripCells = [
    {
      label: "Comptes actifs",
      value: treasury
        ? `${treasury.accounts.filter((a) => a.is_active).length}`
        : "—",
      delta: undefined,
    },
    {
      label: "Total USD",
      value: treasury
        ? `${parseFloat(treasury.total_usd_balance).toLocaleString("fr-CA")} $US`
        : "—",
      delta: undefined,
    },
    {
      label: "AR total",
      value: arAging ? formatCAD(parseFloat(arAging.total_outstanding)) : "—",
      delta: undefined,
    },
    {
      label: "AP total",
      value: apAging ? formatCAD(parseFloat(apAging.total_outstanding)) : "—",
      delta: undefined,
    },
    {
      label: "AR >90 j",
      value: arAging
        ? formatCAD(parseFloat(arAging.over_90.total_amount))
        : "—",
      delta: arAging ? `${arAging.over_90.count} fact.` : undefined,
      deltaType: "negative" as const,
    },
    {
      label: "Non-rapprochées",
      value: treasury ? `${treasury.unreconciled_count}` : "—",
      delta: treasury && treasury.unreconciled_count > 0 ? "action requise" : undefined,
      deltaType:
        treasury && treasury.unreconciled_count > 0
          ? ("warning" as const)
          : ("neutral" as const),
    },
  ];

  const now = new Date();
  const dateLabel = now.toLocaleDateString("fr-CA", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });

  return (
    <div className="flex flex-col min-h-full">
      {/* ── Page header ─────────────────────────────────────────────────────── */}
      <div
        className="flex items-center justify-between px-6 py-4 border-b flex-shrink-0"
        style={{ borderColor: "#1C3050", background: "#0C1829" }}
      >
        <div>
          <h1
            className="text-sm font-bold tracking-[0.06em] uppercase"
            style={{ color: "#E4ECF7" }}
          >
            Tableau de bord DAF
          </h1>
          <p className="text-[10px] mt-0.5 capitalize" style={{ color: "#4A6B8A" }}>
            {dateLabel}
          </p>
        </div>

        <div className="flex items-center gap-3">
          {/* Backend status badge */}
          <div
            className="flex items-center gap-1.5 px-2.5 py-1"
            style={
              isAuthReady
                ? { background: "rgba(52,211,153,0.10)", border: "1px solid rgba(52,211,153,0.20)" }
                : { background: "rgba(248,113,113,0.10)", border: "1px solid rgba(248,113,113,0.20)" }
            }
          >
            <span
              className="w-1.5 h-1.5 rounded-full"
              style={{ background: isAuthReady ? "#34D399" : "#F87171" }}
            />
            <span
              className="text-[9px] font-semibold tracking-[0.12em] uppercase"
              style={{ color: isAuthReady ? "#34D399" : "#F87171" }}
            >
              {isAuthReady ? "API en ligne" : isAuthError ? "API hors ligne" : "Connexion…"}
            </span>
          </div>

          {/* Tenant context */}
          <div
            className="text-[9px] font-medium tracking-wide"
            style={{ color: "#4A6B8A" }}
          >
            Les Industries Roy inc. · QC
          </div>
        </div>
      </div>

      {/* ── Content area ────────────────────────────────────────────────────── */}
      <div className="flex-1 p-6 flex flex-col gap-5">

        {/* KPI grid — 4 cards */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-px" style={{ background: "#1C3050" }}>
          <KPICard
            title="Trésorerie (CAD)"
            value={isLoading ? "…" : treasuryCAD}
            subtitle={
              treasury
                ? `${treasury.accounts.filter((a) => a.is_active).length} comptes actifs`
                : undefined
            }
            trend="neutral"
            loading={isLoading}
          />
          <KPICard
            title="DSO"
            value={isLoading ? "…" : dso !== null ? `${dso} j` : "—"}
            subtitle="Délai moyen de recouvrement"
            trend={
              dso !== null ? (dso < 30 ? "down" : dso < 60 ? "neutral" : "up") : undefined
            }
            positiveIsUp={false}
            loading={isLoading}
          />
          <KPICard
            title="DPO"
            value={isLoading ? "…" : dpo !== null ? `${dpo} j` : "—"}
            subtitle="Délai paiement fournisseurs"
            trend={dpo !== null ? (dpo > 45 ? "up" : "down") : undefined}
            positiveIsUp={true}
            loading={isLoading}
          />
          <KPICard
            title="Créances en souffrance"
            value={
              isLoading ? "…" : arOverdue !== null ? formatCAD(arOverdue) : "—"
            }
            subtitle={
              overdueRatio !== null
                ? `${(overdueRatio * 100).toFixed(1)} % du total AR`
                : undefined
            }
            trend={
              overdueRatio !== null
                ? overdueRatio > 0.3
                  ? "up"
                  : overdueRatio > 0.1
                  ? "neutral"
                  : "down"
                : undefined
            }
            positiveIsUp={false}
            loading={isLoading}
          />
        </div>

        {/* MetricsStrip — 6 secondary metrics */}
        <MetricsStrip cells={stripCells} />

        {/* Charts row */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {isLoading ? (
            <>
              <ChartSkeleton />
              <ChartSkeleton />
            </>
          ) : (
            <>
              {arAging ? (
                <AgingChart data={arAging} title="Âge des créances (AR)" />
              ) : (
                <EmptyChart label="Âge des créances (AR)" />
              )}
              {apAging ? (
                <AgingChart data={apAging} title="Âge des dettes fournisseurs (AP)" />
              ) : (
                <EmptyChart label="Âge des dettes fournisseurs (AP)" />
              )}
            </>
          )}
        </div>

        {/* Treasury accounts */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {isLoading ? (
            <AccountsSkeleton />
          ) : treasury ? (
            <TreasuryBalanceCard data={treasury} />
          ) : (
            <EmptyChart label="Trésorerie — Comptes bancaires" />
          )}
        </div>
      </div>
    </div>
  );
}

// ── Local skeleton / empty-state helpers ─────────────────────────────────────

function ChartSkeleton() {
  return (
    <div
      className="p-5 animate-pulse"
      style={{ background: "#0C1829", border: "1px solid #1C3050" }}
    >
      <div className="h-2 w-1/3 mb-5" style={{ background: "#1C3050" }} />
      <div className="h-44" style={{ background: "#112236" }} />
    </div>
  );
}

function AccountsSkeleton() {
  return (
    <div
      className="animate-pulse"
      style={{ background: "#0C1829", border: "1px solid #1C3050" }}
    >
      <div className="px-5 py-3 border-b" style={{ borderColor: "#1C3050" }}>
        <div className="h-2 w-1/3" style={{ background: "#1C3050" }} />
      </div>
      {[1, 2, 3].map((i) => (
        <div
          key={i}
          className="flex items-center gap-3 px-5 py-3 border-b"
          style={{ borderColor: "#1C3050" }}
        >
          <div className="w-6 h-6" style={{ background: "#1C3050" }} />
          <div className="flex-1">
            <div className="h-2 w-1/2 mb-1.5" style={{ background: "#1C3050" }} />
            <div className="h-2 w-1/3" style={{ background: "#112236" }} />
          </div>
          <div className="h-2 w-20" style={{ background: "#1C3050" }} />
        </div>
      ))}
    </div>
  );
}

function EmptyChart({ label }: { label: string }) {
  return (
    <div
      className="p-5 flex flex-col"
      style={{ background: "#0C1829", border: "1px solid #1C3050" }}
    >
      <p
        className="text-[9px] font-semibold tracking-[0.14em] uppercase mb-4"
        style={{ color: "#4A6B8A" }}
      >
        {label}
      </p>
      <div
        className="flex-1 min-h-[140px] flex items-center justify-center"
        style={{ background: "#070F1E", border: "1px dashed #1C3050" }}
      >
        <span
          className="text-[10px] tracking-wide"
          style={{ color: "#2A4060" }}
        >
          API hors ligne — données indisponibles
        </span>
      </div>
    </div>
  );
}
