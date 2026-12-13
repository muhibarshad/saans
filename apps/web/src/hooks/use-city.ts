"use client";

import { useCallback, useSyncExternalStore } from "react";

const KEY = "saans.city";
const EVENT = "saans-city-change";
export const DEFAULT_CITY = "lahore";

function subscribe(cb: () => void) {
  window.addEventListener("storage", cb);
  window.addEventListener(EVENT, cb);
  return () => {
    window.removeEventListener("storage", cb);
    window.removeEventListener(EVENT, cb);
  };
}

function read(): string {
  try {
    return localStorage.getItem(KEY) ?? DEFAULT_CITY;
  } catch {
    return DEFAULT_CITY;
  }
}

/** Selected city slug, remembered in localStorage and shared across components. */
export function useCity(initial?: string): [string, (slug: string) => void] {
  const stored = useSyncExternalStore(subscribe, read, () => initial ?? DEFAULT_CITY);
  const city = initial ?? stored;
  const setCity = useCallback((slug: string) => {
    try {
      localStorage.setItem(KEY, slug);
    } catch {
      /* private mode */
    }
    window.dispatchEvent(new Event(EVENT));
  }, []);
  return [city, setCity];
}
