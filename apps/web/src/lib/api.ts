import type { components } from "./api-types";

export type Schemas = components["schemas"];
export type City = Schemas["CityOut"];
export type CurrentAQI = Schemas["CurrentAQI"];
export type Forecast = Schemas["ForecastOut"];
export type ForecastHour = Schemas["ForecastHour"];
export type History = Schemas["HistoryOut"];
export type ModelMetrics = Schemas["ModelMetricsOut"];
export type Health = Schemas["Health"];
export type SubscribeIn = Schemas["SubscribeIn"];
export type SubscribeOut = Schemas["SubscribeOut"];
export type Guidance = Schemas["GuidanceOut"];

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(0, "network_error", "API unreachable");
  }
  if (!res.ok) {
    let code = "http_error";
    let message = res.statusText;
    try {
      const body = (await res.json()) as { error?: { code: string; message: string } };
      if (body.error) ({ code, message } = body.error);
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, code, message);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<Health>("/v1/health"),
  cities: () => request<City[]>("/v1/cities"),
  current: (city: string) => request<CurrentAQI>(`/v1/cities/${encodeURIComponent(city)}/current`),
  forecast: (city: string, hours = 48) =>
    request<Forecast>(`/v1/cities/${encodeURIComponent(city)}/forecast?hours=${hours}`),
  history: (city: string, days = 7) =>
    request<History>(`/v1/cities/${encodeURIComponent(city)}/history?days=${days}`),
  metrics: (city = "lahore") => request<ModelMetrics>(`/v1/model/metrics?city=${encodeURIComponent(city)}`),
  guidance: (category: string, language: string) =>
    request<Guidance>(`/v1/guidance?category=${encodeURIComponent(category)}&language=${language}`),
  subscribe: (body: SubscribeIn) =>
    request<SubscribeOut>("/v1/alerts/subscribe", { method: "POST", body: JSON.stringify(body) }),
  vapidKey: () => request<{ public_key: string | null }>("/v1/alerts/vapid-public-key"),
  testPush: (endpoint: string) =>
    request<{ status: string }>("/v1/alerts/test-push", { method: "POST", body: JSON.stringify({ endpoint }) }),
  pushUnsubscribe: (endpoint: string) =>
    request<{ ok: boolean }>("/v1/alerts/push/unsubscribe", { method: "POST", body: JSON.stringify({ endpoint }) }),
};

export const REFRESH_MS = 10 * 60 * 1000;
