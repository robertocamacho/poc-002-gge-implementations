import type {
  CalendarException,
  Criteria,
  Interval,
  Reservation,
  Room,
  WeeklySchedule,
} from "./types";

export class ApiError extends Error {
  readonly code: string;
  readonly field: string | null;

  constructor(code: string, message: string, field: string | null) {
    super(message);
    this.code = code;
    this.field = field;
  }
}

interface ErrorBody {
  error?: { code?: unknown; message?: unknown; field?: unknown };
}

const FALLBACK =
  "The server could not be reached or sent an unexpected response.";

function toApiError(body: unknown): ApiError {
  const info = (body as ErrorBody | null)?.error;
  if (info && typeof info.message === "string" && info.message !== "") {
    const code = typeof info.code === "string" ? info.code : "unknown";
    const field = typeof info.field === "string" ? info.field : null;
    return new ApiError(code, info.message, field);
  }
  return new ApiError("unexpected_response", FALLBACK, null);
}

async function parseBody(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

async function request<T>(
  method: "GET" | "POST" | "PUT" | "PATCH",
  path: string,
  body?: unknown,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers:
        body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("network_error", FALLBACK, null);
  }
  const data = await parseBody(response);
  if (!response.ok) throw toApiError(data);
  if (data === null) throw new ApiError("unexpected_response", FALLBACK, null);
  return data as T;
}

function queryString(params: Record<string, string>): string {
  return new URLSearchParams(params).toString();
}

export async function listRooms(): Promise<Room[]> {
  const data = await request<{ rooms: Room[] }>("GET", "/api/rooms");
  return data.rooms;
}

export function createRoom(room: {
  id: string;
  name: string;
  capacity: number | string;
}): Promise<Room> {
  return request<Room>("POST", "/api/rooms", room);
}

export async function findRooms(criteria: Criteria): Promise<Room[]> {
  const query = queryString({ ...criteria });
  const data = await request<{ rooms: Room[] }>(
    "GET",
    `/api/availability?${query}`,
  );
  return data.rooms;
}

export async function listReservations(date: string): Promise<Reservation[]> {
  const query = queryString({ date });
  const data = await request<{ reservations: Reservation[] }>(
    "GET",
    `/api/reservations?${query}`,
  );
  return data.reservations;
}

export function createReservation(input: {
  room_id: string;
  date: string;
  start: string;
  end: string;
  title: string;
  attendees: number | string;
}): Promise<Reservation> {
  return request<Reservation>("POST", "/api/reservations", input);
}

export function cancelReservation(id: string): Promise<Reservation> {
  return request<Reservation>(
    "POST",
    `/api/reservations/${encodeURIComponent(id)}/cancel`,
  );
}

export function rescheduleReservation(
  id: string,
  changes: { date: string; start: string; end: string },
): Promise<Reservation> {
  return request<Reservation>(
    "PATCH",
    `/api/reservations/${encodeURIComponent(id)}`,
    changes,
  );
}

export async function getSchedule(roomId: string): Promise<WeeklySchedule> {
  const data = await request<{ weekly: WeeklySchedule }>(
    "GET",
    `/api/rooms/${encodeURIComponent(roomId)}/schedule`,
  );
  return data.weekly;
}

export async function listExceptions(
  roomId: string,
): Promise<CalendarException[]> {
  const data = await request<{ exceptions: CalendarException[] }>(
    "GET",
    `/api/rooms/${encodeURIComponent(roomId)}/exceptions`,
  );
  return data.exceptions;
}

export function saveException(
  roomId: string,
  date: string,
  intervals: Interval[],
): Promise<CalendarException> {
  return request<CalendarException>(
    "PUT",
    `/api/rooms/${encodeURIComponent(roomId)}/exceptions/${encodeURIComponent(date)}`,
    { intervals },
  );
}
