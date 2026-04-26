/**
 * Formatting utilities for currency and numeric values.
 */

/**
 * Format a number as Canadian dollars (CAD).
 * @param amount - Numeric value to format
 * @param compact - If true, use compact notation (e.g. 1,2 k$)
 */
export function formatCAD(amount: number, compact = false): string {
  return new Intl.NumberFormat("fr-CA", {
    style: "currency",
    currency: "CAD",
    notation: compact ? "compact" : "standard",
    maximumFractionDigits: compact ? 1 : 2,
  }).format(amount);
}

/**
 * Format a number as US dollars (USD).
 * @param amount - Numeric value to format
 */
export function formatUSD(amount: number): string {
  return new Intl.NumberFormat("en-CA", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(amount);
}

/**
 * Format a percentage ratio (0.0–1.0 or -1.0–0.0) as a string.
 * @param ratio - Decimal ratio, e.g. 0.125 → "+12.5 %"
 */
export function formatPct(ratio: number): string {
  const sign = ratio > 0 ? "+" : "";
  return `${sign}${(ratio * 100).toFixed(1)} %`;
}

/**
 * Compute Days Sales Outstanding from AR aging data.
 * Approximation: weighted average of bucket midpoints over total outstanding.
 *
 * @param current - Amount in 0-30 bucket
 * @param b31_60 - Amount in 31-60 bucket
 * @param b61_90 - Amount in 61-90 bucket
 * @param over90 - Amount in 90+ bucket
 */
export function computeDSO(
  current: number,
  b31_60: number,
  b61_90: number,
  over90: number
): number {
  const total = current + b31_60 + b61_90 + over90;
  if (total === 0) return 0;
  const weighted = current * 15 + b31_60 * 45 + b61_90 * 75 + over90 * 105;
  return Math.round(weighted / total);
}
