"use client";

import { KeyRound, ShieldCheck } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PROVIDERS, type LlmKey, type LlmProvider } from "@/hooks/use-llm-key";

const KEY_PAGES: Record<LlmProvider, string> = {
  gemini: "https://aistudio.google.com/apikey",
  openai: "https://platform.openai.com/api-keys",
  anthropic: "https://console.anthropic.com/settings/keys",
};

/** Form where a visitor adds their own AI key. The key never leaves this browser except with
 *  their own chat requests. */
export function LlmKeyPanel({
  current,
  onSave,
  onCancel,
}: {
  current: LlmKey | null;
  onSave: (value: LlmKey | null) => void;
  onCancel?: () => void;
}) {
  const t = useTranslations("chat.key");
  const [provider, setProvider] = useState<LlmProvider>(current?.provider ?? "gemini");
  const [key, setKey] = useState("");

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    const k = key.trim();
    if (k) onSave({ provider, key: k });
  }

  return (
    <form
      onSubmit={onSubmit}
      aria-labelledby="llm-key-title"
      className="space-y-3 rounded-2xl border bg-muted/40 p-4 text-sm"
    >
      <h2 id="llm-key-title" className="flex items-center gap-2 text-base font-semibold">
        <KeyRound className="size-4" aria-hidden />
        {t("title")}
      </h2>
      <p className="text-muted-foreground">{t("why")}</p>
      <p className="flex items-start gap-2 text-muted-foreground">
        <ShieldCheck className="mt-0.5 size-4 shrink-0 text-emerald-600" aria-hidden />
        {t("privacy")}
      </p>

      <fieldset className="space-y-1">
        <legend className="font-medium">{t("provider")}</legend>
        <div className="flex flex-wrap gap-2">
          {PROVIDERS.map((p) => (
            <label
              key={p}
              className="flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1 has-[:checked]:border-primary has-[:checked]:bg-primary/10"
            >
              <input
                type="radio"
                name="llm-provider"
                value={p}
                checked={provider === p}
                onChange={() => setProvider(p)}
                className="accent-primary"
              />
              {t(`providers.${p}`)}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="space-y-1">
        <label htmlFor="llm-key" className="font-medium">
          {t("label")}
        </label>
        <Input
          id="llm-key"
          type="password"
          value={key}
          onChange={(e) => setKey(e.target.value)}
          placeholder={t("placeholder")}
          autoComplete="off"
          spellCheck={false}
          maxLength={300}
          dir="ltr"
          className="h-10"
        />
        <a
          href={KEY_PAGES[provider]}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-block text-xs text-primary underline-offset-2 hover:underline"
        >
          {t("getKey", { provider: t(`providers.${provider}`) })}
        </a>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={!key.trim()}>
          {t("save")}
        </Button>
        {current && (
          <Button type="button" variant="outline" onClick={() => onSave(null)}>
            {t("remove")}
          </Button>
        )}
        {onCancel && (
          <Button type="button" variant="ghost" onClick={onCancel}>
            {t("cancel")}
          </Button>
        )}
      </div>
      <p className="text-xs text-muted-foreground">{t("rest")}</p>
    </form>
  );
}
