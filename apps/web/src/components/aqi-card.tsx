"use client";

import { useLocale, useTranslations } from "next-intl";

import type { CurrentAQI } from "@/lib/api";
import { isCategoryName, styleForAqi } from "@/lib/aqi";
import { minutesAgo } from "@/lib/time";

interface Props {
  current: CurrentAQI;
  cityName: string;
  advice?: string;
  now?: number;
}

/** Hero card: big AQI number in its EPA category colour, category, freshness, advice. */
export function AqiCard({ current, cityName, advice, now }: Props) {
  const t = useTranslations("home");
  const tc = useTranslations("categories");
  const locale = useLocale();
  const style = styleForAqi(current.aqi);
  const mins = minutesAgo(current.observed_at, now);
  const category = isCategoryName(style.name) ? tc(style.name) : style.name;
  return (
    <section
      aria-labelledby="aqi-now"
      data-testid="aqi-card"
      data-category={style.name}
      className="rounded-2xl p-6 shadow-sm"
      style={{ backgroundColor: style.surface, color: style.onSurface }}
    >
      <h2 id="aqi-now" className="text-sm font-medium opacity-90">
        {t("now")} · {cityName}
      </h2>
      <div className="mt-2 flex flex-wrap items-end gap-x-4 gap-y-1">
        <p className="font-latin text-7xl font-extrabold leading-none tabular-nums" aria-label={`AQI ${current.aqi}`}>
          {current.aqi}
        </p>
        <div className="pb-1">
          <p className="text-xl font-semibold" lang={locale}>
            {category}
          </p>
          <p className="font-latin text-sm tabular-nums opacity-90">
            PM2.5 {current.pm25.toFixed(0)} {t("unit")}
          </p>
        </div>
      </div>
      {advice && <p className="mt-4 text-base leading-relaxed">{advice}</p>}
      <p className="mt-3 text-xs opacity-80">
        {mins < 120 ? t("updated", { minutes: mins }) : t("updatedHours", { hours: Math.round(mins / 60) })}
        {" · "}
        {t("sensors", { count: current.n_sensors })}
      </p>
    </section>
  );
}
