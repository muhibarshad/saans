export const PKT = "Asia/Karachi";

export function formatHour(iso: string, locale: string): string {
  return new Intl.DateTimeFormat(locale === "ur" ? "ur-PK" : "en-PK", {
    hour: "numeric",
    timeZone: PKT,
  }).format(new Date(iso));
}

export function formatDayHour(iso: string, locale: string): string {
  return new Intl.DateTimeFormat(locale === "ur" ? "ur-PK" : "en-PK", {
    weekday: "short",
    hour: "numeric",
    timeZone: PKT,
  }).format(new Date(iso));
}

export function pktDateKey(iso: string | Date): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: PKT }).format(new Date(iso));
}

export function minutesAgo(iso: string, now: number = Date.now()): number {
  return Math.max(0, Math.round((now - new Date(iso).getTime()) / 60000));
}
