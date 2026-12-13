"use client";

import { useTranslations } from "next-intl";

import type { City } from "@/lib/api";

export function CitySelect({ cities, value, onChange }: { cities: City[]; value: string; onChange: (s: string) => void }) {
  const t = useTranslations("city");
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="text-muted-foreground">{t("label")}</span>
      <select
        className="h-9 rounded-lg border bg-background px-3 text-sm focus-visible:outline-2 focus-visible:outline-ring"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {cities.map((c) => (
          <option key={c.slug} value={c.slug}>
            {c.name}
            {c.has_forecast ? "" : ` (${t("noForecast")})`}
          </option>
        ))}
      </select>
    </label>
  );
}
