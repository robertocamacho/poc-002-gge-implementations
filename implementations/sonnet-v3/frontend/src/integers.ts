/**
 * Form values are sent as numbers when they are written as an integer, and verbatim otherwise,
 * so that the server (not the UI) decides whether a value such as "abc" or "2.5" is acceptable.
 */
export function integerOrText(value: string): number | string {
  const trimmed = value.trim();
  return /^-?\d{1,15}$/.test(trimmed) ? Number(trimmed) : value;
}
