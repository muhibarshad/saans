import CityImage, { alt as cityAlt, contentType as ct, size as sz } from "./city/[slug]/opengraph-image";

export const alt = cityAlt;
export const size = sz;
export const contentType = ct;

export default async function Image() {
  return CityImage({ params: Promise.resolve({ slug: "lahore" }) });
}
