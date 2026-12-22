/** Tiny API client. Token in localStorage (documented demo trade-off). */

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export function saveToken(token: string) {
  localStorage.setItem("oxieats_token", token);
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("oxieats_token");
}

export function clearToken() {
  localStorage.removeItem("oxieats_token");
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  const token = getToken();
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message =
      (data as { error?: { message?: string } })?.error?.message ??
      "Something went wrong. Please try again.";
    throw new Error(message);
  }
  return data as T;
}

export function apiPost<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: "POST", body: JSON.stringify(body) });
}

export function apiGet<T>(path: string): Promise<T> {
  return request<T>(path, { method: "GET" });
}

export function apiPatch<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: "PATCH", body: JSON.stringify(body) });
}

export interface Profile {
  id: string;
  email: string | null;
  name: string | null;
  address: string | null;
  city: string | null;
  diet: string;
  allergens: string[];
  budget_inr: number | null;
  is_eval: boolean;
}

export interface CartItem {
  dish_id: string;
  name: string;
  quantity: number;
  unit_price_inr: number;
  line_total_inr: number;
}

export interface Cart {
  cart_id: string | null;
  restaurant: { id: string; name: string } | null;
  items: CartItem[];
  subtotal_inr: number;
  item_count: number;
  warnings: string[];
}

export function apiDelete<T>(path: string): Promise<T> {
  return request<T>(path, { method: "DELETE" });
}
