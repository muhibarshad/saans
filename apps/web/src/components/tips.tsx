"use client";

import { useQuery } from "@tanstack/react-query";
import { Baby, HardHat, HeartPulse } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";

const GROUPS = [
  ["children_elderly", "kids", Baby],
  ["asthma_heart", "asthma", HeartPulse],
  ["outdoor_workers", "workers", HardHat],
] as const;

export function useGuidance(category: string | undefined) {
  const locale = useLocale();
  return useQuery({
    queryKey: ["guidance", category, locale],
    queryFn: () => api.guidance(category!, locale),
    enabled: Boolean(category),
    staleTime: Infinity,
    refetchInterval: false,
  });
}

export function Tips({ category }: { category: string }) {
  const t = useTranslations("home");
  const { data, isLoading } = useGuidance(category);
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{t("tipsTitle")}</CardTitle>
      </CardHeader>
      <CardContent>
        {isLoading || !data ? (
          <Skeleton className="h-24 w-full" />
        ) : (
          <ul className="space-y-3 text-sm">
            {GROUPS.map(([key, label, Icon]) => (
              <li key={key} className="flex gap-3">
                <Icon className="mt-1 size-4 shrink-0 text-primary" aria-hidden />
                <div>
                  <p className="font-medium">{t(label)}</p>
                  <p className="text-muted-foreground">{data.groups[key]}</p>
                </div>
              </li>
            ))}
            <li className="text-xs text-muted-foreground">{data.disclaimer}</li>
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
