import { afterEach, describe, expect, it, vi } from "vitest";
import * as api from "./api";

function mockFetch(status: number, body: unknown, raw = false) {
  const fn = vi
    .fn()
    .mockResolvedValue(
      new Response(raw ? (body as string) : JSON.stringify(body), { status }),
    );
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("api", () => {
  it("lists rooms", async () => {
    mockFetch(200, { rooms: [{ id: "a1", name: "A", capacity: 2 }] });
    expect(await api.listRooms()).toEqual([
      { id: "a1", name: "A", capacity: 2 },
    ]);
  });

  it("sends JSON when creating a room", async () => {
    const fn = mockFetch(201, { id: "a1", name: "A", capacity: 2 });
    await api.createRoom({ id: "a1", name: "A", capacity: 2 });
    const [path, init] = fn.mock.calls[0] as [string, RequestInit];
    expect(path).toBe("/api/rooms");
    expect(init.method).toBe("POST");
    expect(init.body).toBe('{"id":"a1","name":"A","capacity":2}');
  });

  it("encodes query parameters", async () => {
    const fn = mockFetch(200, { rooms: [] });
    await api.findRooms({
      date: "2027-03-15",
      start: "09:00",
      end: "10:00",
      attendees: "3",
    });
    expect(fn.mock.calls[0]?.[0]).toBe(
      "/api/availability?date=2027-03-15&start=09%3A00&end=10%3A00&attendees=3",
    );
  });

  it("lists reservations and cancels", async () => {
    mockFetch(200, { reservations: [] });
    expect(await api.listReservations("2027-03-15")).toEqual([]);
    const fn = mockFetch(200, { id: "r-1", status: "cancelled" });
    await api.cancelReservation("r-1");
    expect(fn.mock.calls[0]?.[0]).toBe("/api/reservations/r-1/cancel");
  });

  it("books", async () => {
    mockFetch(201, { id: "r-1" });
    await expect(
      api.createReservation({
        room_id: "a1",
        date: "2027-03-15",
        start: "09:00",
        end: "10:00",
        title: "t",
        attendees: 2,
      }),
    ).resolves.toEqual({ id: "r-1" });
  });

  it("turns error bodies into ApiError", async () => {
    mockFetch(409, {
      error: { code: "room_exists", message: "Already there.", field: "id" },
    });
    await expect(
      api.createRoom({ id: "a1", name: "A", capacity: 2 }),
    ).rejects.toMatchObject({
      code: "room_exists",
      message: "Already there.",
      field: "id",
    });
  });

  it("falls back for unexpected responses", async () => {
    mockFetch(500, "oops", true);
    await expect(api.listRooms()).rejects.toMatchObject({
      code: "unexpected_response",
    });
    mockFetch(200, "oops", true);
    await expect(api.listRooms()).rejects.toMatchObject({
      code: "unexpected_response",
    });
  });

  it("reports network failures", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("down")));
    await expect(api.listRooms()).rejects.toMatchObject({
      code: "network_error",
    });
  });
});
