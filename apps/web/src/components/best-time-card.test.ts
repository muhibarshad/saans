import { describe, expect, it } from "vitest";

import { bestWindowToday } from "./best-time-card";

const hour = (iso: string, pm25: number) => ({ ts: iso, horizon: 1, pm25, p10: null, p90: null, aqi: 0, category: "" });

describe("bestWindowToday", () => {
  it("picks the cleanest 2-hour window left today (PKT)", () => {
    const now = new Date("2026-12-13T04:00:00Z"); // 09:00 PKT
    const hours = [
      hour("2026-12-13T04:00:00Z", 200),
      hour("2026-12-13T05:00:00Z", 120),
      hour("2026-12-13T06:00:00Z", 110),
      hour("2026-12-13T07:00:00Z", 180),
      hour("2026-12-13T20:00:00Z", 10), // 01:00 PKT next day: excluded
    ];
    const win = bestWindowToday(hours, now);
    expect(win?.start).toBe("2026-12-13T05:00:00Z");
    expect(win?.pm25).toBe(115);
  });

  it("returns null when nothing is left today", () => {
    expect(bestWindowToday([], new Date())).toBeNull();
  });
});
