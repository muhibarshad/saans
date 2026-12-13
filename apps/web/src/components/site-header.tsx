"use client";

import { Languages, Moon, Sun, Wind } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useTheme } from "next-themes";
import { useTransition } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const LINKS = [
  ["/", "home"],
  ["/map", "map"],
  ["/chat", "chat"],
  ["/accuracy", "accuracy"],
  ["/alerts", "alerts"],
  ["/about", "about"],
] as const;

export function SiteHeader() {
  const t = useTranslations("nav");
  const tApp = useTranslations("app");
  const locale = useLocale();
  const pathname = usePathname();
  const router = useRouter();
  const { resolvedTheme, setTheme } = useTheme();
  const [pending, startTransition] = useTransition();

  function toggleLocale() {
    const next = locale === "ur" ? "en" : "ur";
    document.cookie = `NEXT_LOCALE=${next}; path=/; max-age=31536000; samesite=lax`;
    startTransition(() => router.refresh());
  }

  return (
    <header className="sticky top-0 z-40 border-b bg-background/90 backdrop-blur supports-[backdrop-filter]:bg-background/70">
      <div className="mx-auto flex max-w-5xl items-center gap-2 px-4 py-2">
        <Link href="/" className="flex items-center gap-2 font-semibold" aria-label={tApp("name")}>
          <Wind className="size-5 text-primary" aria-hidden />
          <span className="text-lg">{tApp("name")}</span>
        </Link>
        <div className="ms-auto flex items-center gap-1">
          <Button
            variant="ghost"
            size="sm"
            onClick={toggleLocale}
            disabled={pending}
            aria-label={t("languageLabel")}
            className="gap-1"
          >
            <Languages className="size-4" aria-hidden />
            <span>{t("language")}</span>
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label={t("theme")}
            onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
          >
            <Sun className="hidden size-4 dark:block" aria-hidden />
            <Moon className="size-4 dark:hidden" aria-hidden />
          </Button>
        </div>
      </div>
      <nav aria-label={t("menu")} className="mx-auto max-w-5xl overflow-x-auto px-2">
        <ul className="flex gap-1 pb-2 text-sm">
          {LINKS.map(([href, key]) => {
            const active = href === "/" ? pathname === "/" || pathname.startsWith("/city") : pathname.startsWith(href);
            return (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "block whitespace-nowrap rounded-md px-3 py-1.5 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring",
                    active && "bg-muted font-medium text-foreground",
                  )}
                >
                  {t(key)}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </header>
  );
}
