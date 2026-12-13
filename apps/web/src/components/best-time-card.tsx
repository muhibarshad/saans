"use client";

import { Clock } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { ForecastHour } from "@/lib/api";
import { isCategoryName, styleForPm25 } from "@/lib/aqi";
import { formatHour, pktDateKey } from "@/lib/time";

/** Lowest-mean 2-hour window in the rest of today (PKT). */
export function bestWindowToday(hours: ForecastHour[], now: Date = new Date()) {
  const today = pktDateKey(now);
  const upcoming = hours.filter((h) => new Date(h.ts) >= new Date(now.getTime() - 3600_000) && pktDateKey(h.ts) === today);
  if (upcoming.length === 0) return null;
  const len = Math.min(2, upcoming.length);
  let best = 0;
  let bestMean = Infinity;
  for (let i = 0; i + len <= upcoming.length; i++) {
    const mean = upcoming.slice(i, i + len).reduce((a, h) => a + h.pm25, 0) / len;
    if (mean < bestMean) {
      bestMean = mean;
      best = i;
    }
  }
  const start = upcoming[best].ts;
  const end = new Date(new Date(upcoming[best + len - 1].ts).getTime() + 3600_000).toISOString();
  return { start, end, pm25: bestMean };
}

export function BestTimeCard({ hours }: { hours: ForecastHour[] }) {
  const t = useTranslations("home");
  const tc = useTranslations("categories");
  const locale = useLocale();
  const win = bestWindowToday(hours);
  const style = win ? styleForPm25(win.pm25) : null;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Clock className="size-4 text-primary" aria-hidden />
          {t("bestTime")}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        {win && style ? (
          <>
            <p>
              {t("bestTimeBody", {
                start: formatHour(win.start, locale),
                end: formatHour(win.end, locale),
                pm: Math.round(win.pm25),
                category: isCategoryName(style.name) ? tc(style.name) : style.name,
              })}
            </p>
            {win.pm25 >= 55.5 && <p className="text-muted-foreground">{t("bestTimeStillBad")}</p>}
          </>
        ) : (
          <p className="text-muted-foreground">{t("bestTimeNone")}</p>
        )}
      </CardContent>
    </Card>
  );
}
