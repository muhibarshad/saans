import "server-only";

import type { CurrentAQI } from "./api";

const API = (process.env.API_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

/** Current AQI for metadata / OG images; cached 10 min; null when unavailable. */
export async function fetchCurrent(slug: string): Promise<CurrentAQI | null> {
  try {
    const res = await fetch(`${API}/v1/cities/${encodeURIComponent(slug)}/current`, {
      next: { revalidate: 600 },
      signal: AbortSignal.timeout(4000),
    });
    return res.ok ? ((await res.json()) as CurrentAQI) : null;
  } catch {
    return null;
  }
}
