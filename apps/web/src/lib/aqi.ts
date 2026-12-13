/**
 * US EPA AQI for PM2.5 (2024 breakpoints), mirrored from ml/src/saans_ml/aqi.py.
 * `swatch` is the official EPA colour (chart zones, map markers); `surface`/`onSurface`
 * is an accessible pair for text on a coloured background (WCAG AA for large text and
 * body text alike).
 */

export const CATEGORIES = [
  "Good",
  "Moderate",
  "Unhealthy for Sensitive Groups",
  "Unhealthy",
  "Very Unhealthy",
  "Hazardous",
] as const;
export type CategoryName = (typeof CATEGORIES)[number];

export interface CategoryStyle {
  name: CategoryName;
  aqiLow: number;
  aqiHigh: number;
  pmLow: number;
  pmHigh: number;
  swatch: string;
  surface: string;
  onSurface: string;
}

export const CATEGORY_STYLES: readonly CategoryStyle[] = [
  { name: "Good", aqiLow: 0, aqiHigh: 50, pmLow: 0, pmHigh: 9.0, swatch: "#00e400", surface: "#00c853", onSurface: "#052e12" },
  { name: "Moderate", aqiLow: 51, aqiHigh: 100, pmLow: 9.1, pmHigh: 35.4, swatch: "#ffff00", surface: "#ffe14d", onSurface: "#332b00" },
  { name: "Unhealthy for Sensitive Groups", aqiLow: 101, aqiHigh: 150, pmLow: 35.5, pmHigh: 55.4, swatch: "#ff7e00", surface: "#ff8a1f", onSurface: "#2b1400" },
  { name: "Unhealthy", aqiLow: 151, aqiHigh: 200, pmLow: 55.5, pmHigh: 125.4, swatch: "#ff0000", surface: "#c8102e", onSurface: "#ffffff" },
  { name: "Very Unhealthy", aqiLow: 201, aqiHigh: 300, pmLow: 125.5, pmHigh: 225.4, swatch: "#8f3f97", surface: "#7b2f84", onSurface: "#ffffff" },
  { name: "Hazardous", aqiLow: 301, aqiHigh: 500, pmLow: 225.5, pmHigh: 325.4, swatch: "#7e0023", surface: "#6b001e", onSurface: "#ffffff" },
];

export function pm25ToAqi(pm25: number): number {
  if (Number.isNaN(pm25)) throw new Error("pm25 is NaN");
  const c = Math.max(0, Math.floor(pm25 * 10) / 10);
  for (const s of CATEGORY_STYLES) {
    if (c <= s.pmHigh) {
      return Math.round(((s.aqiHigh - s.aqiLow) / (s.pmHigh - s.pmLow)) * (c - s.pmLow) + s.aqiLow);
    }
  }
  return 500;
}

export function styleForAqi(aqi: number): CategoryStyle {
  for (const s of CATEGORY_STYLES) {
    if (aqi <= s.aqiHigh) return s;
  }
  return CATEGORY_STYLES[CATEGORY_STYLES.length - 1];
}

export function styleForPm25(pm25: number): CategoryStyle {
  return styleForAqi(pm25ToAqi(pm25));
}

export function styleForName(name: string): CategoryStyle {
  return CATEGORY_STYLES.find((s) => s.name.toLowerCase() === name.toLowerCase()) ?? styleForAqi(0);
}

export function isCategoryName(name: string): name is CategoryName {
  return (CATEGORIES as readonly string[]).includes(name);
}
