/**
 * AgingChart — Recharts bar chart for AR or AP aging buckets.
 * Shows 4 time buckets with amounts in CAD.
 */
"use client";

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import type { AgingReport } from "@/lib/api";
import { formatCAD } from "@/lib/format";

interface AgingChartProps {
  data: AgingReport;
  title: string;
}

/** Green → amber → red → deep red — matches NL semantic palette */
const BUCKET_COLORS = ["#34D399", "#FBBF24", "#F87171", "#DC2626"];

export function AgingChart({ data, title }: AgingChartProps) {
  const chartData = [
    {
      name: "0–30 j",
      amount: parseFloat(data.current.total_amount),
      count: data.current.count,
    },
    {
      name: "31–60 j",
      amount: parseFloat(data.days_31_60.total_amount),
      count: data.days_31_60.count,
    },
    {
      name: "61–90 j",
      amount: parseFloat(data.days_61_90.total_amount),
      count: data.days_61_90.count,
    },
    {
      name: "+90 j",
      amount: parseFloat(data.over_90.total_amount),
      count: data.over_90.count,
    },
  ];

  return (
    <div
      className="p-5"
      style={{ background: "#0C1829", border: "1px solid #1C3050" }}
    >
      <p
        className="text-[9px] font-semibold tracking-[0.14em] uppercase mb-4"
        style={{ color: "#4A6B8A" }}
      >
        {title}
      </p>
      <ResponsiveContainer width="100%" height={180}>
        <BarChart data={chartData} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
          <CartesianGrid
            strokeDasharray="none"
            stroke="#1C3050"
            vertical={false}
          />
          <XAxis
            dataKey="name"
            tick={{ fontSize: 10, fill: "#4A6B8A", fontFamily: "var(--font-mono)" }}
            axisLine={{ stroke: "#1C3050" }}
            tickLine={false}
          />
          <YAxis
            tickFormatter={(v: number) => formatCAD(v, true)}
            tick={{ fontSize: 10, fill: "#4A6B8A", fontFamily: "var(--font-mono)" }}
            axisLine={false}
            tickLine={false}
            width={76}
          />
          <Tooltip
            formatter={(value: number) => [formatCAD(value), "Montant"]}
            labelStyle={{ color: "#E4ECF7", fontWeight: 600, fontSize: 11 }}
            contentStyle={{
              background: "#112236",
              border: "1px solid #243C60",
              borderRadius: 0,
              fontSize: 11,
            }}
            cursor={{ fill: "rgba(200,168,75,0.06)" }}
          />
          <Bar dataKey="amount" radius={0}>
            {chartData.map((_entry, index) => (
              <Cell key={`cell-${index}`} fill={BUCKET_COLORS[index]} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      <p
        className="text-[10px] font-mono mt-2 text-right"
        style={{ color: "#4A6B8A" }}
      >
        Total : {formatCAD(parseFloat(data.total_outstanding))}
      </p>
    </div>
  );
}
