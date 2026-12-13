import { describe, expect, it } from "vitest";

import { CATEGORY_STYLES, pm25ToAqi, styleForAqi, styleForPm25 } from "./aqi";

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a: string, b: string) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

describe("pm25ToAqi (EPA 2024, same as the Python implementation)", () => {
  it.each([
    [0, 0],
    [9.0, 50],
    [9.1, 51],
    [35.4, 100],
    [35.5, 101],
    [55.5, 151],
    [125.4, 200],
    [125.5, 201],
    [225.5, 301],
    [325.4, 500],
    [600, 500],
  ])("pm %f -> aqi %i", (pm, aqi) => {
    expect(pm25ToAqi(pm)).toBe(aqi);
  });

  it("truncates to one decimal like EPA", () => {
    expect(pm25ToAqi(9.05)).toBe(50);
  });
});

describe("category colour mapping", () => {
  it("maps AQI to the right EPA category", () => {
    expect(styleForAqi(42).name).toBe("Good");
    expect(styleForAqi(120).name).toBe("Unhealthy for Sensitive Groups");
    expect(styleForAqi(245).name).toBe("Very Unhealthy");
    expect(styleForAqi(480).name).toBe("Hazardous");
    expect(styleForPm25(60).swatch).toBe("#ff0000");
  });

  it("text on every category surface meets WCAG AA (4.5:1)", () => {
    for (const s of CATEGORY_STYLES) {
      expect(contrast(s.surface, s.onSurface), s.name).toBeGreaterThanOrEqual(4.5);
    }
  });
});
