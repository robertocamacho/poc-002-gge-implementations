/** Typed client for the JSON API. The shapes below are the public exchange contract. */
import { text } from "./i18n";

export interface Room {
  id: string;
  name: string;
  capacity: number;
}

export type ReservationStatus = "active" | "cancelled";

export interface Reservation {
  id: string;
  room_id: string;
  date: string;
  start: string;
  end: string;
  title: string;
  attendees: number;
  status: ReservationStatus;
}

export interface NewRoom {
  id: string;
  name: string;
  capacity: number | string;
}

export interface NewReservation {
  room_id: string;
  date: string;
  start: string;
  end: string;
  title: string;
  attendees: number | string;
}

export interface Interval {
  start: string;
  end: string;
}

export const WEEKDAYS = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
] as const;

export type Weekday = (typeof WEEKDAYS)[number];

export interface Schedule {
  room_id: string;
  weekly: Record<Weekday, Interval[]>;
}

export interface CalendarException {
  date: string;
  intervals: Interval[];
}

/** The fields of a reschedule; the server validates them and applies every booking rule. */
export interface ReservationChange {
  date: string;
  start: string;
  end: string;
}

/** Search parameters are sent as typed; the server is the one that validates them. */
export interface AvailabilityQuery {
  date: string;
  start: string;
  end: string;
  attendees: string;
}

/** A failure reported by the server (`code` is stable) or by the transport (`unreachable`). */
export class ApiError extends Error {
  readonly code: string;
  readonly field: string | null;

  constructor(code: string, message: string, field: string | null = null) {
    super(message);
    this.code = code;
    this.field = field;
  }
}

interface ErrorBody {
  error: { code: string; message: string; field: string | null };
}

function isErrorBody(value: unknown): value is ErrorBody {
  if (typeof value !== "object" || value === null || !("error" in value)) {
    return false;
  }
  const { error } = value;
  return (
    typeof error === "object" &&
    error !== null &&
    "code" in error &&
    typeof error.code === "string" &&
    "message" in error &&
    typeof error.message === "string"
  );
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return (await response.json()) as unknown;
  } catch {
    return undefined;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers: { Accept: "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError("unreachable", text.unreachable);
  }
  const body = await readJson(response);
  if (response.ok && body !== undefined) {
    return body as T;
  }
  if (isErrorBody(body)) {
    throw new ApiError(
      body.error.code,
      body.error.message,
      body.error.field ?? null,
    );
  }
  throw new ApiError("unexpected_response", text.unexpectedResponse);
}

function send<T>(
  method: "POST" | "PUT" | "PATCH",
  path: string,
  body?: unknown,
): Promise<T> {
  if (body === undefined) {
    return request<T>(path, { method });
  }
  return request<T>(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

function post<T>(path: string, body?: unknown): Promise<T> {
  return send<T>("POST", path, body);
}

export async function listRooms(): Promise<Room[]> {
  return (await request<{ rooms: Room[] }>("/api/rooms")).rooms;
}

export function createRoom(room: NewRoom): Promise<Room> {
  return post<Room>("/api/rooms", room);
}

export async function findAvailableRooms(
  query: AvailabilityQuery,
): Promise<Room[]> {
  const params = new URLSearchParams({ ...query });
  return (
    await request<{ rooms: Room[] }>(`/api/availability?${params.toString()}`)
  ).rooms;
}

export async function listReservations(date: string): Promise<Reservation[]> {
  const params = new URLSearchParams({ date });
  const body = await request<{ reservations: Reservation[] }>(
    `/api/reservations?${params.toString()}`,
  );
  return body.reservations;
}

export function createReservation(
  reservation: NewReservation,
): Promise<Reservation> {
  return post<Reservation>("/api/reservations", reservation);
}

export function cancelReservation(id: string): Promise<Reservation> {
  return post<Reservation>(
    `/api/reservations/${encodeURIComponent(id)}/cancel`,
  );
}

export function rescheduleReservation(
  id: string,
  change: ReservationChange,
): Promise<Reservation> {
  return send<Reservation>(
    "PATCH",
    `/api/reservations/${encodeURIComponent(id)}`,
    change,
  );
}

export function getSchedule(roomId: string): Promise<Schedule> {
  return request<Schedule>(`/api/rooms/${encodeURIComponent(roomId)}/schedule`);
}

export function saveException(
  roomId: string,
  date: string,
  intervals: Interval[],
): Promise<CalendarException> {
  return send<CalendarException>(
    "PUT",
    `/api/rooms/${encodeURIComponent(roomId)}/exceptions/${encodeURIComponent(date)}`,
    { intervals },
  );
}
