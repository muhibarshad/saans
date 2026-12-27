"use client";

import { useEffect } from "react";

/** Text the visitor types (chat, API key, email) must stay copyable and right-clickable. */
function isEditable(target: EventTarget | null): boolean {
  if (!(target instanceof Element)) return false;
  return Boolean(target.closest("input, textarea, select, [contenteditable='true']"));
}

/**
 * Light copy deterrent: blocks right-click, copy, cut and image dragging outside form fields.
 * It only slows casual copying; anyone can still read the page source or take a screenshot.
 */
export function CopyGuard() {
  useEffect(() => {
    const block = (e: Event) => {
      if (!isEditable(e.target)) e.preventDefault();
    };
    const events = ["contextmenu", "copy", "cut", "dragstart"] as const;
    for (const name of events) document.addEventListener(name, block);
    return () => {
      for (const name of events) document.removeEventListener(name, block);
    };
  }, []);
  return null;
}
