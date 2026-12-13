"use client";

import { useLocale, useTranslations } from "next-intl";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ForecastHour } from "@/lib/api";
import { CATEGORY_STYLES } from "@/lib/aqi";
import { formatDayHour, formatHour } from "@/lib/time";

export function ForecastChart({ hours }: { hours: ForecastHour[] }) {
  const t = useTranslations("chart");
  const locale = useLocale();
  const data = hours.map((h) => ({
    ts: h.ts,
    pm25: Math.round(h.pm25),
    band: [Math.round(h.p10 ?? h.pm25), Math.round(h.p90 ?? h.pm25)] as [number, number],
  }));
  const maxY = Math.max(60, ...data.map((d) => d.band[1])) * 1.1;
  const peak = data.reduce((a, b) => (b.pm25 > a.pm25 ? b : a), data[0]);
  const summary = peak
    ? `${t("label")}. Peak ${peak.pm25} µg/m³ at ${formatDayHour(peak.ts, "en")}.`
    : t("label");
  return (
    <figure role="img" aria-label={summary} className="h-72 w-full" dir="ltr">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
          {CATEGORY_STYLES.filter((s) => s.pmLow < maxY).map((s) => (
            <ReferenceArea
              key={s.name}
              y1={s.pmLow}
              y2={Math.min(s.pmHigh, maxY)}
              fill={s.swatch}
              fillOpacity={0.12}
              ifOverflow="hidden"
            />
          ))}
          <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} vertical={false} />
          <XAxis
            dataKey="ts"
            tickFormatter={(v: string) => formatHour(v, locale)}
            interval={5}
            tick={{ fontSize: 11 }}
            stroke="currentColor"
            strokeOpacity={0.5}
          />
          <YAxis domain={[0, Math.ceil(maxY)]} tick={{ fontSize: 11 }} stroke="currentColor" strokeOpacity={0.5} />
          <Tooltip
            labelFormatter={(v) => formatDayHour(String(v), locale)}
            formatter={(value, name) =>
              Array.isArray(value) ? [`${value[0]}–${value[1]} µg/m³`, t("range")] : [`${value} µg/m³`, String(name)]
            }
            contentStyle={{ background: "var(--popover)", color: "var(--popover-foreground)", borderRadius: 8, border: "1px solid var(--border)" }}
          />
          <Area dataKey="band" name={t("range")} stroke="none" fill="var(--primary)" fillOpacity={0.25} isAnimationActive={false} />
          <Line dataKey="pm25" name={t("pm25")} stroke="var(--primary)" strokeWidth={2.5} dot={false} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </figure>
  );
}
