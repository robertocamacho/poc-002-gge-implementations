export interface Room {
  id: string;
  name: string;
  capacity: number;
}
export interface Reservation {
  id: string;
  room_id: string;
  date: string;
  start: string;
  end: string;
  title: string;
  attendees: number;
  status: "active" | "cancelled";
}
export interface Search {
  date: string;
  start: string;
  end: string;
  attendees: number;
}
export interface OpeningInterval {
  start: string;
  end: string;
}
export interface RoomSchedule {
  room_id: string;
  weekly: Record<string, OpeningInterval[]>;
}
export interface CalendarException {
  date: string;
  intervals: OpeningInterval[];
}
export async function api<T>(
  path: string,
  data?: object,
  method = data === undefined ? "GET" : "POST",
): Promise<T> {
  const response = await fetch(
    `/api${path}`,
    data === undefined && method === "GET"
      ? undefined
      : {
          method,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  if (response.status === 204) return undefined as T;
  const result: unknown = await response.json();
  if (!response.ok) {
    const error = result as { error: { message: string } };
    throw new Error(error.error.message);
  }
  return result as T;
}
export function searchQuery(search: Search): string {
  return new URLSearchParams({
    ...search,
    attendees: String(search.attendees),
  }).toString();
}
