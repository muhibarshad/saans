import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Saans – Air quality forecast",
    short_name: "Saans",
    description: "PM2.5 and AQI forecasts for Lahore and Punjab, in Urdu and English.",
    start_url: "/",
    display: "standalone",
    background_color: "#151a21",
    theme_color: "#151a21",
    lang: "en",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
