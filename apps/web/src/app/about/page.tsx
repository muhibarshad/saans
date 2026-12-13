import { ExternalLink } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export const metadata: Metadata = { title: "About" };

const SOURCES = [
  {
    name: "CAMS global atmospheric composition forecasts",
    via: "via Open-Meteo Air Quality API",
    href: "https://atmosphere.copernicus.eu/",
    note: "Generated using Copernicus Atmosphere Monitoring Service information (2022–present). Neither the European Commission nor ECMWF is responsible for any use of this information.",
  },
  { name: "Open-Meteo", via: "weather forecast & historical weather (CC BY 4.0)", href: "https://open-meteo.com/" },
  { name: "OpenAQ", via: "ground PM2.5 measurements (CC BY 4.0, per-provider licences)", href: "https://openaq.org/" },
  {
    name: "NASA FIRMS",
    via: "active fire detections (VIIRS)",
    href: "https://firms.modaps.eosdis.nasa.gov/",
    note: "We acknowledge the use of data and imagery from LANCE FIRMS operated by NASA's Earth Science Data and Information System (ESDIS).",
  },
];

const GITHUB = process.env.NEXT_PUBLIC_GITHUB_URL ?? "https://github.com/muhibarshad/saans";

export default async function AboutPage() {
  const t = await getTranslations("about");
  return (
    <article className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="text-lg">{t("what")}</p>
      </header>
      <section className="space-y-2">
        <h2 className="text-lg font-semibold">{t("how")}</h2>
        <p className="text-muted-foreground">{t("howBody")}</p>
      </section>
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">{t("sources")}</h2>
        <ul className="grid gap-3 md:grid-cols-2">
          {SOURCES.map((s) => (
            <li key={s.name}>
              <Card className="h-full">
                <CardHeader>
                  <CardTitle className="font-latin text-base">
                    <a href={s.href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:underline">
                      {s.name} <ExternalLink className="size-3" aria-hidden />
                    </a>
                  </CardTitle>
                </CardHeader>
                <CardContent className="font-latin space-y-2 text-sm text-muted-foreground" dir="ltr">
                  <p>{s.via}</p>
                  {s.note && <p className="text-xs">{s.note}</p>}
                </CardContent>
              </Card>
            </li>
          ))}
        </ul>
      </section>
      <section className="space-y-2">
        <h2 className="text-lg font-semibold">{t("model")}</h2>
        <p className="font-latin text-sm text-muted-foreground" dir="ltr">
          Direct multi-horizon gradient-boosting models (1–48 h) trained on Lahore data since Aug 2022: CAMS forecast,
          weather, recent sensor values and fire counts as inputs; P10/P90 quantile models give the likely range.
          Validated with walk-forward cross-validation and a 60-day hold-out; compared against persistence and raw CAMS.{" "}
          <Link href="/accuracy" className="underline">See live accuracy →</Link>
        </p>
      </section>
      <section className="space-y-2">
        <h2 className="text-lg font-semibold">{t("limits")}</h2>
        <p className="text-muted-foreground">{t("limitsBody")}</p>
      </section>
      <p className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-sm">{t("disclaimer")}</p>
      <p>
        <a href={GITHUB} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 underline">
          {t("code")} <ExternalLink className="size-3" aria-hidden />
        </a>
      </p>
    </article>
  );
}
