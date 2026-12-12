import { describe, expect, it } from "vitest";
import { formatIntervals, parseIntervals } from "./intervals";

describe("parseIntervals", () => {
  it("parses comma separated ranges and ignores surrounding spaces", () => {
    expect(parseIntervals(" 09:00-12:00 ,14:00 - 18:00")).toEqual([
      { start: "09:00", end: "12:00" },
      { start: "14:00", end: "18:00" },
    ]);
  });

  it("treats empty or blank text as closed", () => {
    expect(parseIntervals("")).toEqual([]);
    expect(parseIntervals("   ")).toEqual([]);
  });

  it("passes malformed pieces on with an empty end so the server rejects them", () => {
    expect(parseIntervals("09:00")).toEqual([{ start: "09:00", end: "" }]);
    expect(parseIntervals("09:00-10:00-11:00")).toEqual([
      { start: "09:00-10:00-11:00", end: "" },
    ]);
    expect(parseIntervals("09:00-10:00,")).toEqual([
      { start: "09:00", end: "10:00" },
      { start: "", end: "" },
    ]);
  });
});

describe("formatIntervals", () => {
  it("joins intervals as start-end ranges", () => {
    expect(
      formatIntervals([
        { start: "08:00", end: "12:00" },
        { start: "13:00", end: "19:00" },
      ]),
    ).toBe("08:00-12:00, 13:00-19:00");
  });
});
