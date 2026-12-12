import { describe, expect, it } from "vitest";
import {
  ApiError,
  cancelReservation,
  createReservation,
  createRoom,
  findAvailableRooms,
  listReservations,
  getSchedule,
  listRooms,
  rescheduleReservation,
  saveException,
} from "./api";
import { apiError, seedRooms, stubApi } from "./test-server";

describe("api client", () => {
  it("lists rooms from the response envelope", async () => {
    stubApi({ "GET /api/rooms": [{ status: 200, body: seedRooms }] });

    expect(await listRooms()).toEqual(seedRooms.rooms);
  });

  it("encodes query parameters when searching availability", async () => {
    const { calls } = stubApi({
      "GET /api/availability?date=2027-03-15&start=09%3A00&end=10%3A00&attendees=a%26b":
        [{ status: 200, body: { rooms: [] } }],
    });

    await findAvailableRooms({
      date: "2027-03-15",
      start: "09:00",
      end: "10:00",
      attendees: "a&b",
    });

    expect(calls).toHaveLength(1);
  });

  it("encodes the date when listing reservations", async () => {
    stubApi({
      "GET /api/reservations?date=2027-03-15%26x%3D1": [
        { status: 200, body: { reservations: [] } },
      ],
    });

    expect(await listReservations("2027-03-15&x=1")).toEqual([]);
  });

  it("posts JSON bodies when creating rooms and reservations", async () => {
    const room = { id: "ab", name: "N", capacity: 3 };
    const { calls } = stubApi({
      "POST /api/rooms": [{ status: 201, body: room }],
      "POST /api/reservations": [{ status: 201, body: { id: "r-1" } }],
    });

    await createRoom(room);
    await createReservation({
      room_id: "ab",
      date: "2027-03-15",
      start: "09:00",
      end: "10:00",
      title: "t",
      attendees: 2,
    });

    expect(calls[0]).toEqual({
      method: "POST",
      path: "/api/rooms",
      body: room,
    });
    expect(calls[1]?.body).toMatchObject({ room_id: "ab", attendees: 2 });
  });

  it("cancels with an empty POST and an encoded id", async () => {
    const { calls } = stubApi({
      "POST /api/reservations/r%2F1/cancel": [
        { status: 200, body: { id: "r/1" } },
      ],
    });

    await cancelReservation("r/1");

    expect(calls[0]?.body).toBeUndefined();
  });

  it("turns a server error into an ApiError with code, message and field", async () => {
    stubApi({
      "POST /api/rooms": [apiError(409, "room_exists", "Taken.", "id")],
    });

    const failure = await createRoom({ id: "x", name: "n", capacity: 1 }).catch(
      (e: unknown) => e,
    );

    expect(failure).toBeInstanceOf(ApiError);
    expect(failure).toMatchObject({
      code: "room_exists",
      message: "Taken.",
      field: "id",
    });
  });

  it("reports an unreachable server with a readable message", async () => {
    stubApi({ "GET /api/rooms": ["network-failure"] });

    await expect(listRooms()).rejects.toMatchObject({ code: "unreachable" });
  });

  it("reports a non-JSON failure response as unexpected", async () => {
    stubApi({ "GET /api/rooms": [{ status: 500, body: "boom" }] });

    await expect(listRooms()).rejects.toMatchObject({
      code: "unexpected_response",
    });
  });

  it("patches a reservation with a JSON body", async () => {
    const { calls } = stubApi({
      "PATCH /api/reservations/r-001": [{ status: 200, body: { id: "r-001" } }],
    });

    await rescheduleReservation("r-001", {
      date: "2027-03-16",
      start: "09:00",
      end: "10:00",
    });

    expect(calls[0]).toEqual({
      method: "PATCH",
      path: "/api/reservations/r-001",
      body: { date: "2027-03-16", start: "09:00", end: "10:00" },
    });
  });

  it("reads a schedule and puts an exception with encoded path segments", async () => {
    const { calls } = stubApi({
      "GET /api/rooms/a%2Fb/schedule": [{ status: 200, body: { weekly: {} } }],
      "PUT /api/rooms/andes/exceptions/2027-03-15%2F1": [
        { status: 200, body: { date: "x", intervals: [] } },
      ],
    });

    await getSchedule("a/b");
    await saveException("andes", "2027-03-15/1", []);

    expect(calls.map((c) => c.method)).toEqual(["GET", "PUT"]);
    expect(calls[1]?.body).toEqual({ intervals: [] });
  });
});
