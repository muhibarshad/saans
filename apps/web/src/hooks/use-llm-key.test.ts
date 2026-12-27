import { describe, expect, it } from "vitest";

import { parseLlmKey } from "./use-llm-key";

describe("parseLlmKey", () => {
  it("reads a saved key", () => {
    expect(parseLlmKey(JSON.stringify({ provider: "gemini", key: "abc" }))).toEqual({
      provider: "gemini",
      key: "abc",
    });
  });

  it("ignores missing, broken or unknown values", () => {
    expect(parseLlmKey(null)).toBeNull();
    expect(parseLlmKey("{oops")).toBeNull();
    expect(parseLlmKey(JSON.stringify({ provider: "other", key: "abc" }))).toBeNull();
    expect(parseLlmKey(JSON.stringify({ provider: "openai", key: "" }))).toBeNull();
  });
});
