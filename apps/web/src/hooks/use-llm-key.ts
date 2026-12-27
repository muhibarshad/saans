"use client";

import { useCallback, useSyncExternalStore } from "react";

/**
 * The visitor's own AI key for the chat assistant ("bring your own key").
 * Saans has no key of its own. This one lives only in this browser's localStorage and is
 * sent with each question (X-LLM-Key header); the server uses it for that request only.
 */
export type LlmProvider = "openai" | "gemini" | "anthropic";
export interface LlmKey {
  provider: LlmProvider;
  key: string;
}

const STORAGE_KEY = "saans.llmKey";
const EVENT = "saans-llm-key-change";
export const PROVIDERS: LlmProvider[] = ["gemini", "openai", "anthropic"];

function subscribe(cb: () => void) {
  window.addEventListener("storage", cb);
  window.addEventListener(EVENT, cb);
  return () => {
    window.removeEventListener("storage", cb);
    window.removeEventListener(EVENT, cb);
  };
}

function readRaw(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export function parseLlmKey(raw: string | null): LlmKey | null {
  if (!raw) return null;
  try {
    const v = JSON.parse(raw) as Partial<LlmKey>;
    if (typeof v.key === "string" && v.key && PROVIDERS.includes(v.provider as LlmProvider)) {
      return { provider: v.provider as LlmProvider, key: v.key };
    }
  } catch {
    /* ignore a broken value */
  }
  return null;
}

/** [saved key or null, save (null removes it)] shared across components. */
export function useLlmKey(): [LlmKey | null, (value: LlmKey | null) => void] {
  const raw = useSyncExternalStore(subscribe, readRaw, () => null);
  const save = useCallback((value: LlmKey | null) => {
    try {
      if (value) localStorage.setItem(STORAGE_KEY, JSON.stringify(value));
      else localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* private mode */
    }
    window.dispatchEvent(new Event(EVENT));
  }, []);
  return [parseLlmKey(raw), save];
}
