import { describe, expect, it } from "vitest";
import { integerOrText } from "./integers";

describe("integerOrText", () => {
  it("converts integer text to a number", () => {
    expect(integerOrText(" 12 ")).toBe(12);
    expect(integerOrText("-3")).toBe(-3);
  });

  it("keeps anything else verbatim so the server can reject it", () => {
    expect(integerOrText("2.5")).toBe("2.5");
    expect(integerOrText("abc")).toBe("abc");
    expect(integerOrText("")).toBe("");
    expect(integerOrText("1".repeat(20))).toBe("1".repeat(20));
  });
});
