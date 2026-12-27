"use client";

import { AlertTriangle, KeyRound, RotateCcw, Send } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { LlmKeyPanel } from "@/components/llm-key-panel";
import { Button } from "@/components/ui/button";
import { useCity } from "@/hooks/use-city";
import { useLlmKey } from "@/hooks/use-llm-key";
import { API_URL } from "@/lib/api";
import { readSse } from "@/lib/sse";
import { cn } from "@/lib/utils";

interface Msg {
  role: "user" | "bot";
  text: string;
  grounded?: boolean;
  error?: boolean;
}

/** Urdu-script text gets RTL + Nastaliq even inside the English UI. */
function dirFor(text: string): "rtl" | "ltr" {
  return /[؀-ۿ]/.test(text) ? "rtl" : "ltr";
}

export function ChatView() {
  const t = useTranslations("chat");
  const [city] = useCity();
  const [llmKey, setLlmKey] = useLlmKey();
  const [editingKey, setEditingKey] = useState(false);
  const showKeyForm = !llmKey || editingKey;
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const sessionId = useRef<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Newer browsers return a Promise from scrollIntoView; an effect must return nothing.
    void endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  async function ask(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    if (!llmKey) {
      setEditingKey(true);
      return;
    }
    setInput("");
    setBusy(true);
    setMessages((m) => [...m, { role: "user", text: q }, { role: "bot", text: "" }]);
    const update = (fn: (m: Msg) => Msg) =>
      setMessages((all) => [...all.slice(0, -1), fn(all[all.length - 1])]);
    try {
      const res = await fetch(`${API_URL}/v1/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-LLM-Key": llmKey.key,
          "X-LLM-Provider": llmKey.provider,
        },
        body: JSON.stringify({ message: q, session_id: sessionId.current, city }),
      });
      if (!res.ok || !res.body) throw new Error(String(res.status));
      for await (const ev of readSse(res.body)) {
        if (ev.type === "token") update((m) => ({ ...m, text: m.text + ev.text }));
        else if (ev.type === "done") {
          sessionId.current = ev.session_id;
          update((m) => ({ ...m, grounded: ev.grounded }));
        } else {
          const msg =
            ev.code === "key_invalid" ? t("keyInvalid") : ev.code === "key_required" ? t("keyRequired") : t("error");
          update((m) => ({ ...m, text: msg, error: true }));
        }
      }
    } catch {
      update((m) => ({ ...m, text: t("error"), error: true }));
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void ask(input);
  }

  return (
    <div className="flex min-h-[70vh] flex-col gap-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold">{t("title")}</h1>
          <p className="text-sm text-muted-foreground">{t("intro")}</p>
        </div>
        <div className="flex shrink-0 gap-1">
          {llmKey && !editingKey && (
            <Button variant="ghost" size="sm" onClick={() => setEditingKey(true)} className="gap-1">
              <KeyRound className="size-4" aria-hidden />
              {t("key.change")}
            </Button>
          )}
          {messages.length > 0 && (
            <Button variant="ghost" size="sm" onClick={() => { setMessages([]); sessionId.current = null; }} className="gap-1">
              <RotateCcw className="size-4" aria-hidden />
              {t("new")}
            </Button>
          )}
        </div>
      </div>

      {showKeyForm && (
        <LlmKeyPanel
          current={llmKey}
          onSave={(v) => {
            setLlmKey(v);
            setEditingKey(false);
          }}
          onCancel={llmKey ? () => setEditingKey(false) : undefined}
        />
      )}

      <div className="flex-1 space-y-3" aria-live="polite" aria-busy={busy}>
        {messages.length === 0 && llmKey && (
          <div>
            <p className="mb-2 text-sm text-muted-foreground">{t("suggestions")}</p>
            <div className="flex flex-wrap gap-2">
              {(["s1", "s2", "s3", "s4"] as const).map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => void ask(t(k))}
                  dir={dirFor(t(k))}
                  className="rounded-full border px-3 py-1.5 text-sm hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
                >
                  {t(k)}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
            <div
              dir={dirFor(m.text)}
              className={cn(
                "max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2 text-sm leading-relaxed",
                m.role === "user" ? "bg-primary text-primary-foreground" : "bg-muted",
                m.error && "border border-destructive/50",
                dirFor(m.text) === "rtl" && "font-urdu leading-loose",
              )}
            >
              <span className="sr-only">{m.role === "user" ? t("you") : t("bot")}: </span>
              {m.text || <span className="animate-pulse text-muted-foreground">{t("thinking")}</span>}
              {m.grounded === false && (
                <p className="mt-2 flex items-center gap-1 text-xs text-amber-600 dark:text-amber-400">
                  <AlertTriangle className="size-3" aria-hidden />
                  {t("unverified")}
                </p>
              )}
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <form onSubmit={onSubmit} className="sticky bottom-2 flex gap-2 rounded-2xl border bg-background p-2 shadow-sm">
        <label htmlFor="chat-input" className="sr-only">
          {t("placeholder")}
        </label>
        <input
          id="chat-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={llmKey ? t("placeholder") : t("keyRequired")}
          disabled={!llmKey}
          maxLength={1000}
          dir="auto"
          autoComplete="off"
          className="h-10 flex-1 bg-transparent px-2 text-base outline-none"
        />
        <Button type="submit" disabled={busy || !input.trim() || !llmKey} aria-label={t("send")} className="h-10 gap-1 px-4">
          <Send className="size-4 rtl:-scale-x-100" aria-hidden />
        </Button>
      </form>
    </div>
  );
}
