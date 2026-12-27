import { ImageResponse } from "next/og";

import { styleForAqi } from "@/lib/aqi";
import { fetchCurrent } from "@/lib/server-api";

export const alt = "Current air quality";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default async function Image({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const cur = await fetchCurrent(slug);
  const name = slug.charAt(0).toUpperCase() + slug.slice(1);
  const style = cur ? styleForAqi(cur.aqi) : null;
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: 64,
          background: style?.surface ?? "#151a21",
          color: style?.onSurface ?? "#ffffff",
          fontFamily: "sans-serif",
        }}
      >
        <div style={{ fontSize: 40, fontWeight: 700, display: "flex" }}>Saans · {name}</div>
        {cur && style ? (
          <div style={{ display: "flex", flexDirection: "column" }}>
            <div style={{ fontSize: 200, fontWeight: 800, lineHeight: 1, display: "flex" }}>{`AQI ${cur.aqi}`}</div>
            <div style={{ fontSize: 64, fontWeight: 600, display: "flex" }}>{style.name}</div>
          </div>
        ) : (
          <div style={{ fontSize: 80, fontWeight: 700, display: "flex" }}>Air quality forecast</div>
        )}
        <div style={{ fontSize: 30, display: "flex" }}>
          {cur ? `PM2.5 ${Math.round(cur.pm25)} µg/m³ · 48-hour forecast` : "PM2.5 forecasts for Punjab"}
        </div>
      </div>
    ),
    size,
  );
}
