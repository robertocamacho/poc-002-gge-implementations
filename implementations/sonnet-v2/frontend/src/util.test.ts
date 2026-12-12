import { describe, expect, it } from "vitest";
import { describeIntervals, numberOrText, parseOpening } from "./util";

describe("numberOrText", () => {
  it("converts whole numbers", () => {
    expect(numberOrText(" 12 ")).toBe(12);
    expect(numberOrText("-3")).toBe(-3);
  });
  it("keeps other text for the server to reject", () => {
    expect(numberOrText("1.5")).toBe("1.5");
    expect(numberOrText("abc")).toBe("abc");
    expect(numberOrText("")).toBe("");
  });
});

describe("parseOpening", () => {
  it("parses comma separated intervals", () => {
    expect(parseOpening("09:00-12:00, 14:00 - 18:00")).toEqual([
      { start: "09:00", end: "12:00" },
      { start: "14:00", end: "18:00" },
    ]);
  });
  it("treats empty text as closed", () => {
    expect(parseOpening("  ")).toEqual([]);
  });
  it("rejects malformed text", () => {
    expect(parseOpening("9 to 12")).toBeNull();
    expect(parseOpening("09:00-12:00,")).toBeNull();
  });
});

describe("describeIntervals", () => {
  it("lists intervals or Closed", () => {
    expect(describeIntervals([])).toBe("Closed");
    expect(
      describeIntervals([
        { start: "08:00", end: "12:00" },
        { start: "13:00", end: "14:00" },
      ]),
    ).toBe("08:00–12:00, 13:00–14:00");
  });
});
