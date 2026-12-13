"use client";

import { CloudOff } from "lucide-react";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

export function ErrorState({ onRetry, message }: { onRetry?: () => void; message?: string }) {
  const t = useTranslations("home");
  return (
    <div role="alert" className="flex flex-col items-center gap-3 rounded-2xl border border-dashed p-8 text-center">
      <CloudOff className="size-8 text-muted-foreground" aria-hidden />
      <p>{message ?? t("error")}</p>
      {onRetry && (
        <Button variant="outline" onClick={onRetry}>
          {t("retry")}
        </Button>
      )}
    </div>
  );
}

export function StaleNotice() {
  const t = useTranslations("home");
  return (
    <p role="status" className="rounded-lg bg-muted px-3 py-2 text-xs text-muted-foreground">
      {t("stale")}
    </p>
  );
}

export function HomeSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-live="polite">
      <Skeleton className="h-48 w-full rounded-2xl" />
      <Skeleton className="h-72 w-full rounded-2xl" />
      <div className="grid gap-4 md:grid-cols-2">
        <Skeleton className="h-32 rounded-xl" />
        <Skeleton className="h-32 rounded-xl" />
      </div>
    </div>
  );
}
