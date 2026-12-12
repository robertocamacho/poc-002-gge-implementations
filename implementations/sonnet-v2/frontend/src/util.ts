/** Convert form text to a number when it is a whole number; otherwise keep the text so the server can reject it. */
export function numberOrText(text: string): number | string {
  const trimmed = text.trim();
  return /^-?\d+$/.test(trimmed) ? Number(trimmed) : trimmed;
}

/**
 * Parse text such as `09:00-12:00, 14:00-18:00` into intervals (empty text means closed).
 * Returns null when a part is not of the form `START-END`.
 */
export function parseOpening(
  text: string,
): { start: string; end: string }[] | null {
  const trimmed = text.trim();
  if (trimmed === "") return [];
  const intervals: { start: string; end: string }[] = [];
  for (const part of trimmed.split(",")) {
    const match = /^\s*(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\s*$/.exec(part);
    if (match === null) return null;
    intervals.push({ start: match[1] ?? "", end: match[2] ?? "" });
  }
  return intervals;
}

export function describeIntervals(
  intervals: { start: string; end: string }[],
): string {
  return intervals.length === 0
    ? "Closed"
    : intervals.map((i) => `${i.start}–${i.end}`).join(", ");
}
