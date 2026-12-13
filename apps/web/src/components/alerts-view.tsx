"use client";

import { useQuery } from "@tanstack/react-query";
import { Bell, BellOff, Mail, Smartphone } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useCity } from "@/hooks/use-city";
import { api, ApiError } from "@/lib/api";
import { CATEGORY_STYLES, isCategoryName } from "@/lib/aqi";
import { pushSupported, registration, urlBase64ToUint8Array } from "@/lib/push";

const THRESHOLDS = CATEGORY_STYLES.slice(2).map((s) => ({ aqi: s.aqiLow, name: s.name }));
const noopSubscribe = () => () => {};
const selectCls = "h-9 w-full rounded-lg border bg-background px-3 text-sm focus-visible:outline-2 focus-visible:outline-ring";

export function AlertsView() {
  const t = useTranslations("alerts");
  const tc = useTranslations("categories");
  const tCity = useTranslations("city");
  const locale = useLocale();
  const [city, setCity] = useCity();
  const cities = useQuery({ queryKey: ["cities"], queryFn: api.cities });
  const [threshold, setThreshold] = useState(151);
  const [language, setLanguage] = useState<"en" | "ur">(locale === "ur" ? "ur" : "en");
  const [email, setEmail] = useState("");
  const [digest, setDigest] = useState(false);
  const [emailMsg, setEmailMsg] = useState<string | null>(null);
  const [pushMsg, setPushMsg] = useState<string | null>(null);
  const [pushEndpoint, setPushEndpoint] = useState<string | null>(null);
  const supported = useSyncExternalStore(noopSubscribe, pushSupported, () => true);

  useEffect(() => {
    if (!pushSupported()) return;
    void registration()
      .then((reg) => reg.pushManager.getSubscription())
      .then((sub) => setPushEndpoint(sub?.endpoint ?? null))
      .catch(() => {});
  }, []);

  const label = (name: string) => (isCategoryName(name) ? tc(name) : name);

  async function subscribeEmail(e: FormEvent) {
    e.preventDefault();
    setEmailMsg(null);
    try {
      await api.subscribe({ channel: "email", city, email, threshold_aqi: threshold, language, daily_digest: digest });
      setEmailMsg(t("checkInbox"));
    } catch (err) {
      setEmailMsg(err instanceof ApiError && err.status === 422 ? err.message : t("error"));
    }
  }

  async function enablePush() {
    setPushMsg(null);
    try {
      const { public_key } = await api.vapidKey();
      if (!public_key) return setPushMsg(t("noKey"));
      const permission = await Notification.requestPermission();
      if (permission !== "granted") return setPushMsg(t("denied"));
      const reg = await registration();
      await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(public_key) });
      const json = sub.toJSON() as { endpoint: string; keys: { p256dh: string; auth: string } };
      await api.subscribe({ channel: "webpush", city, threshold_aqi: threshold, language, daily_digest: false, subscription: { endpoint: json.endpoint, keys: json.keys } });
      setPushEndpoint(json.endpoint);
      setPushMsg(t("enabled"));
    } catch {
      setPushMsg(t("error"));
    }
  }

  async function disablePush() {
    const reg = await registration();
    const sub = await reg.pushManager.getSubscription();
    if (sub) {
      await api.pushUnsubscribe(sub.endpoint).catch(() => {});
      await sub.unsubscribe();
    }
    setPushEndpoint(null);
    setPushMsg(null);
  }

  async function testPush() {
    if (!pushEndpoint) return;
    try {
      await api.testPush(pushEndpoint);
      setPushMsg(t("testSent"));
    } catch {
      setPushMsg(t("error"));
    }
  }

  const sharedFields = (
    <div className="grid gap-3 sm:grid-cols-3">
      <div className="space-y-1">
        <Label htmlFor="city">{tCity("label")}</Label>
        <select id="city" className={selectCls} value={city} onChange={(e) => setCity(e.target.value)}>
          {cities.data?.map((c) => (
            <option key={c.slug} value={c.slug}>{c.name}</option>
          )) ?? <option value={city}>{city}</option>}
        </select>
      </div>
      <div className="space-y-1">
        <Label htmlFor="threshold">{t("threshold")}</Label>
        <select id="threshold" className={selectCls} value={threshold} onChange={(e) => setThreshold(Number(e.target.value))}>
          {THRESHOLDS.map((th) => (
            <option key={th.aqi} value={th.aqi}>{th.aqi} · {label(th.name)}</option>
          ))}
        </select>
      </div>
      <div className="space-y-1">
        <Label htmlFor="lang">{t("language")}</Label>
        <select id="lang" className={selectCls} value={language} onChange={(e) => setLanguage(e.target.value === "ur" ? "ur" : "en")}>
          <option value="en">English</option>
          <option value="ur">اردو</option>
        </select>
      </div>
    </div>
  );

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <p className="text-muted-foreground">{t("intro")}</p>
      </header>
      {sharedFields}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base"><Smartphone className="size-4 text-primary" aria-hidden />{t("pushTitle")}</CardTitle>
          <CardDescription>{t("pushIntro")}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          {!supported ? (
            <p>{t("notSupported")}</p>
          ) : pushEndpoint ? (
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => void testPush()} className="gap-1"><Bell className="size-4" aria-hidden />{t("test")}</Button>
              <Button variant="outline" onClick={() => void disablePush()} className="gap-1"><BellOff className="size-4" aria-hidden />{t("disable")}</Button>
            </div>
          ) : (
            <Button onClick={() => void enablePush()} className="gap-1"><Bell className="size-4" aria-hidden />{t("enable")}</Button>
          )}
          {pushMsg && <p role="status">{pushMsg}</p>}
          <p className="rounded-lg bg-muted px-3 py-2 text-xs text-muted-foreground">{t("ios")}</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base"><Mail className="size-4 text-primary" aria-hidden />{t("emailTitle")}</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={subscribeEmail} className="space-y-3">
            <div className="space-y-1">
              <Label htmlFor="email">{t("email")}</Label>
              <Input id="email" type="email" required autoComplete="email" dir="ltr" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={digest} onChange={(e) => setDigest(e.target.checked)} className="size-4" />
              {t("digest")}
            </label>
            <Button type="submit">{t("subscribe")}</Button>
            {emailMsg && <p role="status" className="text-sm">{emailMsg}</p>}
            <p className="text-xs text-muted-foreground">{t("privacy")}</p>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
