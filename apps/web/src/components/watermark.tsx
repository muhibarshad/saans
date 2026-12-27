/** Faint diagonal "© muhibarshad" watermark over every page. Purely visual: it ignores clicks
 *  and screen readers. */
const SVG = encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200">` +
    `<text x="160" y="100" fill="#888" fill-opacity="0.11" font-family="Inter, sans-serif" ` +
    `font-size="18" font-weight="600" text-anchor="middle" transform="rotate(-24 160 100)">` +
    `© muhibarshad</text></svg>`,
);

export function Watermark() {
  return (
    <div
      aria-hidden
      data-watermark
      className="pointer-events-none fixed inset-0 z-40 print:block"
      style={{ backgroundImage: `url("data:image/svg+xml,${SVG}")`, backgroundRepeat: "repeat" }}
    />
  );
}
