export type ChatEvent =
  | { type: "token"; text: string }
  | { type: "done"; session_id: string; grounded: boolean }
  | { type: "error"; code?: "key_required" | "key_invalid" | "unavailable"; message: string };

/** Parse a Server-Sent Events byte stream into JSON events (one per `data:` line). */
export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<ChatEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) >= 0) {
      const chunk = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      for (const line of chunk.split("\n")) {
        if (line.startsWith("data: ")) yield JSON.parse(line.slice(6)) as ChatEvent;
      }
    }
  }
}
