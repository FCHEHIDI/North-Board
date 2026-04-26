/**
 * NorthLedger API client — typed wrappers for all backend endpoints.
 * Uses axios with interceptors for auth headers and tenant context.
 */
import axios, { AxiosInstance } from "axios";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "/api/v1";

let _token: string | null = null;
let _tenantId: string | null = null;

export function setAuthContext(token: string, tenantId: string): void {
  _token = token;
  _tenantId = tenantId;
}

const api: AxiosInstance = axios.create({ baseURL: BASE_URL });

api.interceptors.request.use((config) => {
  if (_token) config.headers["Authorization"] = `Bearer ${_token}`;
  if (_tenantId) config.headers["X-Tenant-ID"] = _tenantId;
  return config;
});

// ── Types ─────────────────────────────────────────────────────────────────────

export interface AgingBucket {
  label: string;
  count: number;
  total_amount: string;
}

export interface AgingReport {
  invoice_type: "receivable" | "payable";
  as_of_date: string;
  current: AgingBucket;
  days_31_60: AgingBucket;
  days_61_90: AgingBucket;
  over_90: AgingBucket;
  total_outstanding: string;
}

export interface TreasurySummary {
  total_cad_balance: string;
  total_usd_balance: string;
  unreconciled_count: number;
  accounts: BankAccount[];
}

export interface BankAccount {
  id: string;
  name: string;
  institution: string;
  currency: string;
  current_balance: string;
  is_active: boolean;
  account_type: string;
}

export interface VarianceLine {
  category: string;
  planned_total: string;
  actual_total: string;
  variance: string;
  variance_pct: string | null;
}

export interface VarianceReport {
  budget_id: string;
  budget_name: string;
  fiscal_year: number;
  lines: VarianceLine[];
  total_planned: string;
  total_actual: string;
  total_variance: string;
}

export interface TaxResult {
  subtotal: string;
  gst_amount: string;
  qst_amount: string;
  hst_amount: string;
  total_tax: string;
  total: string;
  province: string;
}

// ── API Calls ─────────────────────────────────────────────────────────────────

export const fetchAgingReport = async (
  type: "receivable" | "payable"
): Promise<AgingReport> => {
  const { data } = await api.get<AgingReport>("/invoices/reports/aging", {
    params: { invoice_type: type },
  });
  return data;
};

export const fetchTreasurySummary = async (): Promise<TreasurySummary> => {
  const { data } = await api.get<TreasurySummary>("/treasury/summary");
  return data;
};

export const fetchLatestVarianceReport = async (
  budgetId: string
): Promise<VarianceReport> => {
  const { data } = await api.get<VarianceReport>(`/budgets/${budgetId}/variance`);
  return data;
};

export const fetchBudgets = async (fiscalYear?: number) => {
  const { data } = await api.get("/budgets", {
    params: fiscalYear ? { fiscal_year: fiscalYear } : {},
  });
  return data;
};

export default api;
