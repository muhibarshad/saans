import { describe, expect, it } from "vitest";

import { readSse, type ChatEvent } from "./sse";

describe("readSse", () => {
  it("parses events split across chunks", async () => {
    const enc = new TextEncoder();
    const parts = ['data: {"type":"token","text":"Sa', 'l"}\n\ndata: {"type":"done","session_id":"x","grounded":true}\n\n'];
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        parts.forEach((p) => c.enqueue(enc.encode(p)));
        c.close();
      },
    });
    const events: ChatEvent[] = [];
    for await (const e of readSse(body)) events.push(e);
    expect(events).toEqual([
      { type: "token", text: "Sal" },
      { type: "done", session_id: "x", grounded: true },
    ]);
  });
});
