"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useTranslations } from "next-intl";

import { ErrorState } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";

const CityMap = dynamic(() => import("@/components/city-map"), {
  ssr: false,
  loading: () => <Skeleton className="h-[70vh] w-full rounded-2xl" />,
});

export function MapView() {
  const t = useTranslations("map");
  const cities = useQuery({ queryKey: ["cities"], queryFn: api.cities });
  return (
    <div className="space-y-3">
      <h1 className="text-2xl font-semibold">{t("title")}</h1>
      <p className="text-sm text-muted-foreground">{t("hint")}</p>
      {cities.isError ? <ErrorState onRetry={() => void cities.refetch()} /> : cities.data ? <CityMap cities={cities.data} /> : <Skeleton className="h-[70vh] w-full rounded-2xl" />}
    </div>
  );
}
