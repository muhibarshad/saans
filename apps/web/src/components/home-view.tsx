"use client";

import { useQuery } from "@tanstack/react-query";
import { Share2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { AqiCard } from "@/components/aqi-card";
import { BestTimeCard } from "@/components/best-time-card";
import { CitySelect } from "@/components/city-select";
import { ForecastChart } from "@/components/forecast-chart";
import { ErrorState, HomeSkeleton, StaleNotice } from "@/components/states";
import { Tips, useGuidance } from "@/components/tips";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useCity } from "@/hooks/use-city";
import { api } from "@/lib/api";
import { styleForAqi } from "@/lib/aqi";

export function HomeView({ initialCity }: { initialCity?: string }) {
  const t = useTranslations("home");
  const [city, setCity] = useCity(initialCity);
  const [copied, setCopied] = useState(false);

  const cities = useQuery({ queryKey: ["cities"], queryFn: api.cities, staleTime: 60 * 60 * 1000 });
  const current = useQuery({ queryKey: ["current", city], queryFn: () => api.current(city) });
  const forecast = useQuery({ queryKey: ["forecast", city], queryFn: () => api.forecast(city, 48) });
  const category = current.data ? styleForAqi(current.data.aqi).name : undefined;
  const guidance = useGuidance(category);

  const cityName = cities.data?.find((c) => c.slug === city)?.name ?? city;

  async function share() {
    const url = `${window.location.origin}/city/${city}`;
    const text = current.data ? `${cityName} AQI ${current.data.aqi} – ${category}` : cityName;
    try {
      if (navigator.share) await navigator.share({ title: "Saans", text, url });
      else {
        await navigator.clipboard.writeText(url);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }
    } catch {
      /* user cancelled */
    }
  }

  if (current.isLoading && forecast.isLoading) return <HomeSkeleton />;
  const failed = current.isError && forecast.isError && !current.data && !forecast.data;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {cities.data && (
          <CitySelect
            cities={cities.data}
            value={city}
            onChange={(slug) => {
              setCity(slug);
              if (initialCity) window.history.replaceState(null, "", `/city/${slug}`);
            }}
          />
        )}
        <Button variant="outline" size="sm" onClick={share} className="gap-1">
          <Share2 className="size-4" aria-hidden />
          {copied ? t("shared") : t("share")}
        </Button>
      </div>

      {failed ? (
        <ErrorState onRetry={() => { void current.refetch(); void forecast.refetch(); }} />
      ) : (
        <>
          {((current.isError && current.data) || (forecast.isError && forecast.data)) && <StaleNotice />}
          {current.data ? (
            <AqiCard current={current.data} cityName={cityName} advice={guidance.data?.groups.general} />
          ) : (
            <ErrorState message={t("noData")} />
          )}
          {forecast.data && forecast.data.hours.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">{t("forecastTitle")}</CardTitle>
                <CardDescription>{t("forecastHint")}</CardDescription>
              </CardHeader>
              <CardContent className="px-2">
                <ForecastChart hours={forecast.data.hours} />
              </CardContent>
            </Card>
          )}
          <div className="grid gap-4 md:grid-cols-2">
            {forecast.data && <BestTimeCard hours={forecast.data.hours} />}
            {category && <Tips category={category} />}
          </div>
        </>
      )}
    </div>
  );
}
