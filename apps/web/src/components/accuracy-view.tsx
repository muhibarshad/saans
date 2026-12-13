"use client";

import { useQuery } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ErrorState } from "@/components/states";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useCity } from "@/hooks/use-city";
import { api } from "@/lib/api";
import { formatDayHour } from "@/lib/time";

const pct = (v: number | null | undefined) => (v == null ? "–" : `${Math.round(v * 100)}%`);
const num = (v: number | null | undefined) => (v == null || Number.isNaN(v) ? "–" : v.toFixed(1));

export function AccuracyView() {
  const t = useTranslations("accuracy");
  const locale = useLocale();
  const [city] = useCity();
  const history = useQuery({ queryKey: ["history", city], queryFn: () => api.history(city, 7) });
  const metrics = useQuery({ queryKey: ["metrics", "lahore"], queryFn: () => api.metrics("lahore") });

  const bars =
    metrics.data?.horizons.map((h) => ({
      horizon: `${h.horizon}h`,
      ours: Number(h.mae.toFixed(1)),
      cams: h.cams_mae == null ? null : Number(h.cams_mae.toFixed(1)),
      persistence: h.persistence_mae == null ? null : Number(h.persistence_mae.toFixed(1)),
    })) ?? [];

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="text-muted-foreground">{t("intro")}</p>
      </header>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">{t("observedVsForecast")}</CardTitle>
          <CardDescription>
            {history.data?.mae_24h != null ? t("liveMae", { mae: history.data.mae_24h }) : t("liveMaeNone")}
          </CardDescription>
        </CardHeader>
        <CardContent className="px-2">
          {history.isError ? (
            <ErrorState onRetry={() => void history.refetch()} />
          ) : !history.data ? (
            <Skeleton className="h-72 w-full" />
          ) : (
            <figure role="img" aria-label={t("observedVsForecast")} className="h-72 w-full" dir="ltr">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={history.data.points} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
                  <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} vertical={false} />
                  <XAxis dataKey="ts" tickFormatter={(v: string) => formatDayHour(v, locale)} minTickGap={40} tick={{ fontSize: 11 }} stroke="currentColor" strokeOpacity={0.5} />
                  <YAxis tick={{ fontSize: 11 }} stroke="currentColor" strokeOpacity={0.5} />
                  <Tooltip labelFormatter={(v) => formatDayHour(String(v), locale)} contentStyle={{ background: "var(--popover)", color: "var(--popover-foreground)", borderRadius: 8, border: "1px solid var(--border)" }} />
                  <Legend />
                  <Line dataKey="observed" name={t("observed")} stroke="#94a3b8" dot={false} strokeWidth={2} isAnimationActive={false} connectNulls={false} />
                  <Line dataKey="forecast_24h" name={t("forecast")} stroke="var(--primary)" dot={false} strokeWidth={2} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </figure>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">{t("byHorizon")}</CardTitle>
          <CardDescription>{t("explain")}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 px-2">
          {metrics.isError ? (
            <ErrorState onRetry={() => void metrics.refetch()} />
          ) : !metrics.data ? (
            <Skeleton className="h-72 w-full" />
          ) : (
            <>
              <figure role="img" aria-label={t("byHorizon")} className="h-72 w-full" dir="ltr">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={bars} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} vertical={false} />
                    <XAxis dataKey="horizon" tick={{ fontSize: 11 }} stroke="currentColor" strokeOpacity={0.5} />
                    <YAxis tick={{ fontSize: 11 }} stroke="currentColor" strokeOpacity={0.5} />
                    <Tooltip contentStyle={{ background: "var(--popover)", color: "var(--popover-foreground)", borderRadius: 8, border: "1px solid var(--border)" }} />
                    <Legend />
                    <Bar dataKey="ours" name={t("ours")} fill="var(--primary)" />
                    <Bar dataKey="persistence" name={t("persistence")} fill="#94a3b8" />
                    <Bar dataKey="cams" name={t("cams")} fill="#f59e0b" />
                  </BarChart>
                </ResponsiveContainer>
              </figure>
              <div className="overflow-x-auto px-4">
                <table className="w-full text-sm">
                  <caption className="mb-2 text-start font-medium">
                    {t("table")} · <span className="font-latin">{t("model", { version: metrics.data.version })}</span>
                  </caption>
                  <thead className="text-muted-foreground">
                    <tr className="border-b">
                      <th scope="col" className="py-2 text-start">{t("horizon")}</th>
                      <th scope="col" className="text-end">{t("ours")} {t("mae")}</th>
                      <th scope="col" className="text-end">{t("persistence")}</th>
                      <th scope="col" className="text-end">{t("cams")}</th>
                      <th scope="col" className="text-end">{t("catAcc")}</th>
                      <th scope="col" className="text-end">{t("recall")}</th>
                    </tr>
                  </thead>
                  <tbody className="font-latin tabular-nums">
                    {metrics.data.horizons.map((h) => (
                      <tr key={h.horizon} className="border-b last:border-0">
                        <th scope="row" className="py-2 text-start font-normal">{h.horizon}h</th>
                        <td className="text-end font-semibold">{num(h.mae)}</td>
                        <td className="text-end">{num(h.persistence_mae)}</td>
                        <td className="text-end">{num(h.cams_mae)}</td>
                        <td className="text-end">{pct(h.aqi_category_accuracy)}</td>
                        <td className="text-end">{pct(h.unhealthy_recall)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
