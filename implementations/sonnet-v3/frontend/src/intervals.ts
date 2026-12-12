import type { Interval } from "./api";

/**
 * Turns text such as `09:00-12:00, 14:00-18:00` into opening intervals; empty text is an empty
 * list (closed). A piece that is not `start-end` is passed on as an interval with an empty end,
 * so that the server (not the UI) reports it.
 */
export function parseIntervals(value: string): Interval[] {
  if (value.trim() === "") {
    return [];
  }
  return value.split(",").map((piece) => {
    const [start = "", end = ""] = piece.split("-").map((part) => part.trim());
    return piece.split("-").length === 2
      ? { start, end }
      : { start: piece.trim(), end: "" };
  });
}

export function formatIntervals(intervals: Interval[]): string {
  return intervals.map(({ start, end }) => `${start}-${end}`).join(", ");
}
