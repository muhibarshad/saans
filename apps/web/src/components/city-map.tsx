"use client";

import "maplibre-gl/dist/maplibre-gl.css";

import { useQueries, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { setWorkerUrl } from "maplibre-gl";
import Map, { Marker, NavigationControl, Popup } from "react-map-gl/maplibre";

import { api, type City } from "@/lib/api";
import { isCategoryName, styleForAqi } from "@/lib/aqi";
import { formatHour } from "@/lib/time";

setWorkerUrl("/maplibre-gl-worker.mjs");

// Free vector style, no API key needed (OpenFreeMap).
const MAP_STYLE = "https://tiles.openfreemap.org/styles/positron";

function MiniForecast({ slug }: { slug: string }) {
  const t = useTranslations("map");
  const locale = useLocale();
  const { data } = useQuery({ queryKey: ["forecast", slug], queryFn: () => api.forecast(slug, 24) });
  if (!data || data.hours.length === 0) return null;
  const pts = data.hours.filter((_, i) => i % 3 === 0);
  const max = Math.max(...pts.map((h) => h.aqi), 1);
  return (
    <div className="mt-2">
      <p className="mb-1 text-xs text-neutral-600">{t("next24")}</p>
      <div className="flex h-14 items-end gap-0.5" dir="ltr" aria-hidden>
        {pts.map((h) => (
          <div key={h.ts} className="flex flex-1 flex-col items-center">
            <div className="w-full rounded-sm" style={{ height: `${(h.aqi / max) * 40}px`, background: styleForAqi(h.aqi).swatch }} />
            <span className="text-[9px] text-neutral-600">{formatHour(h.ts, locale)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function CityMap({ cities }: { cities: City[] }) {
  const t = useTranslations("map");
  const tc = useTranslations("categories");
  const [selected, setSelected] = useState<City | null>(null);
  const currents = useQueries({
    queries: cities.map((c) => ({ queryKey: ["current", c.slug], queryFn: () => api.current(c.slug), retry: 0 })),
  });
  const bySlug = Object.fromEntries(cities.map((c, i) => [c.slug, currents[i]?.data]));
  return (
    <div className="h-[70vh] overflow-hidden rounded-2xl border" dir="ltr">
      <Map initialViewState={{ latitude: 31.9, longitude: 73.4, zoom: 6.3 }} mapStyle={MAP_STYLE} style={{ width: "100%", height: "100%" }}>
        <NavigationControl position="top-right" />
        {cities.map((c) => {
          const cur = bySlug[c.slug];
          const style = cur ? styleForAqi(cur.aqi) : null;
          return (
            <Marker key={c.slug} latitude={c.lat} longitude={c.lon} anchor="center">
              <button
                type="button"
                onClick={() => setSelected(c)}
                aria-label={`${c.name}: ${cur ? `AQI ${cur.aqi}` : t("noData")}`}
                className="flex size-12 items-center justify-center rounded-full border-2 border-white text-sm font-bold shadow-lg focus-visible:outline-3 focus-visible:outline-black"
                style={{ background: style?.surface ?? "#6b7280", color: style?.onSurface ?? "#fff" }}
              >
                {cur ? cur.aqi : "–"}
              </button>
            </Marker>
          );
        })}
        {selected && (
          <Popup latitude={selected.lat} longitude={selected.lon} anchor="top" onClose={() => setSelected(null)} closeOnClick={false} maxWidth="260px">
            <div className="min-w-48 text-neutral-900">
              <p className="font-semibold">{selected.name}</p>
              {bySlug[selected.slug] ? (
                <p className="text-sm">
                  AQI {bySlug[selected.slug]!.aqi} ·{" "}
                  {(() => {
                    const n = styleForAqi(bySlug[selected.slug]!.aqi).name;
                    return isCategoryName(n) ? tc(n) : n;
                  })()}
                </p>
              ) : (
                <p className="text-sm">{t("noData")}</p>
              )}
              <MiniForecast slug={selected.slug} />
              <Link href={`/city/${selected.slug}`} className="mt-2 inline-block text-sm text-blue-700 underline">
                {t("open")}
              </Link>
            </div>
          </Popup>
        )}
      </Map>
    </div>
  );
}
