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

export class ApiError extends Error {
  constructor(
    message: string,
    public code: string,
    public field: string | null,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError("The server could not be reached. Please try again.", "network_error", null);
  }
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    /* non-JSON body */
  }
  if (!res.ok) {
    const e = (data as { error?: { message?: string; code?: string; field?: string | null } } | null)
      ?.error;
    throw new ApiError(e?.message || `Request failed (${res.status}).`, e?.code || "error", e?.field ?? null);
  }
  return data as T;
}

const json = (body: unknown, method = "POST"): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

/** Whole numbers are sent as numbers; anything else is sent as typed so the server reports it. */
export function numberOrText(text: string): number | string {
  const t = text.trim();
  return /^-?\d+$/.test(t) ? Number(t) : text;
}

const qs = (params: Record<string, string>) => new URLSearchParams(params).toString();

export interface Interval {
  start: string;
  end: string;
}
export type Weekly = Record<string, Interval[]>;
export interface ExceptionEntry {
  date: string;
  intervals: Interval[];
}

export const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

const roomPath = (id: string) => `/api/rooms/${encodeURIComponent(id)}`;

export const api = {
  listRooms: () => request<{ rooms: Room[] }>("/api/rooms").then((r) => r.rooms),
  createRoom: (body: { id: string; name: string; capacity: number | string }) =>
    request<Room>("/api/rooms", json(body)),
  availability: (p: { date: string; start: string; end: string; attendees: string }) =>
    request<{ rooms: Room[] }>(`/api/availability?${qs(p)}`).then((r) => r.rooms),
  listReservations: (date: string) =>
    request<{ reservations: Reservation[] }>(`/api/reservations?${qs({ date })}`).then(
      (r) => r.reservations,
    ),
  createReservation: (body: {
    room_id: string;
    date: string;
    start: string;
    end: string;
    title: string;
    attendees: number | string;
  }) => request<Reservation>("/api/reservations", json(body)),
  cancel: (id: string) =>
    request<Reservation>(`/api/reservations/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  schedule: (roomId: string) =>
    request<{ room_id: string; weekly: Weekly }>(`${roomPath(roomId)}/schedule`).then((r) => r.weekly),
  exceptions: (roomId: string) =>
    request<{ exceptions: ExceptionEntry[] }>(`${roomPath(roomId)}/exceptions`).then(
      (r) => r.exceptions,
    ),
  saveException: (roomId: string, date: string, intervals: Interval[]) =>
    request<ExceptionEntry>(
      `${roomPath(roomId)}/exceptions/${encodeURIComponent(date)}`,
      json({ intervals }, "PUT"),
    ),
  deleteException: (roomId: string, date: string) =>
    request<null>(`${roomPath(roomId)}/exceptions/${encodeURIComponent(date)}`, {
      method: "DELETE",
    }),
  reschedule: (id: string, body: { date: string; start: string; end: string }) =>
    request<Reservation>(`/api/reservations/${encodeURIComponent(id)}`, json(body, "PATCH")),
};

/** Parses `09:00-12:00, 14:00-18:00`; unparsable parts are sent as typed so the server reports them. */
export function parseOpening(text: string): Interval[] {
  if (text.trim() === "") return [];
  return text.split(",").map((part) => {
    const m = /^\s*([^\s-]+)\s*-\s*([^\s-]+)\s*$/.exec(part);
    return m ? { start: m[1], end: m[2] } : { start: part.trim(), end: "" };
  });
}

export const formatIntervals = (list: Interval[]) =>
  list.length === 0 ? "Closed" : list.map((i) => `${i.start}-${i.end}`).join(", ");
