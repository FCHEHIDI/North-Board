/**
 * useAuth — React Query hook for dev auto-login.
 *
 * POSTs to /api/v1/auth/login with the demo credentials once on mount.
 * On success, calls setAuthContext() to inject the Bearer token into the
 * shared axios instance used by all API calls.
 *
 * staleTime: Infinity — the token is fetched once and never refetched
 * (token rotation is handled by the backend TTL, not this hook).
 */
"use client";

import { useQuery } from "@tanstack/react-query";
import axios from "axios";
import { setAuthContext } from "@/lib/api";

/** UUID of the demo tenant seeded in init.sql */
const DEMO_TENANT_ID = "00000000-0000-0000-0000-000000000099";

interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export function useAuth() {
  return useQuery<string>({
    queryKey: ["auth", "token"],
    queryFn: async (): Promise<string> => {
      const form = new URLSearchParams();
      form.set("username", "demo@northledger.ca");
      form.set("password", "demo");

      const { data } = await axios.post<LoginResponse>(
        "/api/v1/auth/login",
        form,
        { headers: { "Content-Type": "application/x-www-form-urlencoded" } }
      );

      setAuthContext(data.access_token, DEMO_TENANT_ID);
      return data.access_token;
    },
    staleTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  });
}
