import type { Metadata } from "next";

import { HomeView } from "@/components/home-view";
import { fetchCurrent } from "@/lib/server-api";

export async function generateMetadata({ params }: PageProps<"/city/[slug]">): Promise<Metadata> {
  const { slug } = await params;
  const cur = await fetchCurrent(slug);
  const name = slug.charAt(0).toUpperCase() + slug.slice(1);
  const title = cur ? `${name} AQI ${cur.aqi} – ${cur.category}` : `${name} air quality`;
  return {
    title,
    description: "Live PM2.5 and 48-hour air-quality forecast with advice in Urdu and English.",
    openGraph: { title, url: `/city/${slug}` },
    twitter: { card: "summary_large_image", title },
  };
}

export default async function CityPage({ params }: PageProps<"/city/[slug]">) {
  const { slug } = await params;
  return <HomeView initialCity={slug.toLowerCase()} />;
}
