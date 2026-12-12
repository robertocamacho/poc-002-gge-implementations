import { afterEach, expect, test, vi } from "vitest";
import { formValues, request } from "./api";

const fetchMock = vi.fn<typeof fetch>();
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

test("GET returns the server contract", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValue(new Response(JSON.stringify({ rooms: [] })));
  await expect(request("/rooms")).resolves.toEqual({ rooms: [] });
});

test("POST serializes the exact JSON fields", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValue(
    new Response(JSON.stringify({ id: "ab" }), { status: 201 }),
  );
  await expect(
    request("/rooms", { id: "ab", name: "AB", capacity: 1 }),
  ).resolves.toEqual({ id: "ab" });
  expect(fetchMock.mock.lastCall).toEqual([
    "/api/rooms",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: '{"id":"ab","name":"AB","capacity":1}',
    },
  ]);
});

test("API rejection preserves the server message", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValue(
    new Response(
      JSON.stringify({
        error: {
          code: "room_exists",
          message: "Room ID is already registered.",
          field: "id",
        },
      }),
      { status: 409 },
    ),
  );
  await expect(request("/rooms", {})).rejects.toThrow(
    "Room ID is already registered.",
  );
});

test("network failure is actionable", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
  await expect(request("/rooms")).rejects.toThrow(
    "Unable to reach the server. Please try again.",
  );
});

test("form values preserve text without numeric coercion", () => {
  const form = document.createElement("form");
  const input = document.createElement("input");
  input.name = "capacity";
  input.value = "12";
  form.append(input);
  expect(formValues(form)).toEqual({ capacity: "12" });
});
