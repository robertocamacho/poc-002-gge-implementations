import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

type Handler = (url: string, init?: RequestInit) => { status?: number; body: unknown };

function mockFetch(handler: Handler) {
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    const { status = 200, body } = handler(url, init);
    return new Response(JSON.stringify(body), { status });
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

const rooms = [
  { id: "andes", name: "Andes", capacity: 8 },
  { id: "atacama", name: "Atacama", capacity: 4 },
];

beforeEach(() => vi.unstubAllGlobals());
afterEach(() => vi.unstubAllGlobals());

describe("App", () => {
  it("lists rooms and registers a new one", async () => {
    const user = userEvent.setup();
    mockFetch((url, init) => {
      if (url === "/api/rooms" && init?.method === "POST") {
        return { status: 201, body: JSON.parse(init.body as string) };
      }
      return { body: { rooms } };
    });
    render(<App />);
    expect(await screen.findByRole("cell", { name: "Atacama" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Room ID"), "zeta");
    await user.type(screen.getByLabelText("Name"), "Zeta");
    await user.type(screen.getByLabelText("Capacity"), "5");
    await user.click(screen.getByRole("button", { name: "Register room" }));
    expect(await screen.findByRole("cell", { name: "Zeta" })).toBeInTheDocument();
  });

  it("shows server errors in an alert and stays usable", async () => {
    const user = userEvent.setup();
    mockFetch((url) =>
      url === "/api/rooms"
        ? { body: { rooms } }
        : { status: 422, body: { error: { code: "invalid_request", message: "Bad date.", field: "date" } } },
    );
    render(<App />);
    await screen.findByRole("cell", { name: "Atacama" });
    await user.click(screen.getByRole("button", { name: "Find rooms" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Bad date.");
    expect(screen.getByRole("button", { name: "Find rooms" })).toBeEnabled();
  });

  it("finds, books and reports Booked; reports No rooms", async () => {
    const user = userEvent.setup();
    let available = [rooms[0]];
    mockFetch((url, init) => {
      if (url.startsWith("/api/availability")) return { body: { rooms: available } };
      if (url === "/api/reservations" && init?.method === "POST") {
        return { status: 201, body: { id: "r-010", ...JSON.parse(init.body as string), status: "active" } };
      }
      return { body: { rooms } };
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Atacama" });
    await user.type(screen.getByLabelText("Date"), "2027-03-15");
    await user.type(screen.getByLabelText("Start time"), "09:00");
    await user.type(screen.getByLabelText("End time"), "10:00");
    await user.type(screen.getByLabelText("Attendees"), "3");
    await user.click(screen.getByRole("button", { name: "Find rooms" }));
    await user.click(await screen.findByRole("button", { name: "Book Andes" }));
    await user.type(screen.getByLabelText("Title"), "Sync");
    available = [];
    await user.click(screen.getByRole("button", { name: "Confirm booking" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Booked");

    await user.click(screen.getByRole("button", { name: "Find rooms" }));
    expect(await screen.findByRole("status")).toHaveTextContent("No rooms");
  });

  it("shows reservations and cancels one", async () => {
    const user = userEvent.setup();
    const res = {
      id: "r-001", room_id: "andes", date: "2027-03-15", start: "09:00", end: "10:00",
      title: "Weekly sync", attendees: 6, status: "active",
    };
    mockFetch((url, init) => {
      if (url.endsWith("/cancel")) return { body: { ...res, status: "cancelled" } };
      if (url.startsWith("/api/reservations")) return { body: { reservations: [res] } };
      void init;
      return { body: { rooms } };
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Atacama" });
    await user.type(screen.getByLabelText("Reservations date"), "2027-03-15");
    await user.click(screen.getByRole("button", { name: "Show reservations" }));
    await user.click(await screen.findByRole("button", { name: "Cancel Weekly sync" }));
    const row = (await screen.findByText("Weekly sync")).closest("tr")!;
    expect(within(row).getByText("cancelled")).toBeInTheDocument();
    expect(within(row).queryByRole("button")).toBeNull();
  });

  it("shows a room schedule with Closed days and saves an exception", async () => {
    const user = userEvent.setup();
    const weekly = Object.fromEntries(
      ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"].map((d) => [
        d,
        d === "sunday" ? [] : [{ start: "08:00", end: "20:00" }],
      ]),
    );
    const calls: string[] = [];
    mockFetch((url, init) => {
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (url.endsWith("/schedule")) return { body: { room_id: "andes", weekly } };
      if (url.endsWith("/exceptions")) return { body: { room_id: "andes", exceptions: [] } };
      if (url.includes("/exceptions/") && init?.method === "PUT") {
        return { body: { date: "2027-05-01", ...JSON.parse(init.body as string) } };
      }
      return { body: { rooms } };
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Atacama" });
    await user.selectOptions(screen.getByLabelText("Schedule room"), "andes");
    await user.click(screen.getByRole("button", { name: "Show schedule" }));
    const sunday = (await screen.findByText("Sunday")).closest("tr")!;
    expect(within(sunday).getByText("Closed")).toBeInTheDocument();
    expect(screen.getByText("Monday").closest("tr")).toHaveTextContent("08:00-20:00");
    await user.type(screen.getByLabelText("Exception date"), "2027-05-01");
    await user.type(screen.getByLabelText("Exception opening"), "09:00-12:00, 14:00-18:00");
    await user.click(screen.getByRole("button", { name: "Save exception" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Saved exception");
    expect(calls).toContain("PUT /api/rooms/andes/exceptions/2027-05-01");
  });

  it("reschedules an active reservation", async () => {
    const user = userEvent.setup();
    const res = {
      id: "r-001", room_id: "andes", date: "2027-03-15", start: "09:00", end: "10:00",
      title: "Weekly sync", attendees: 6, status: "active",
    };
    let patched: unknown = null;
    mockFetch((url, init) => {
      if (init?.method === "PATCH") {
        patched = JSON.parse(init.body as string);
        return { body: { ...res, ...(patched as object) } };
      }
      if (url.startsWith("/api/reservations")) return { body: { reservations: [res] } };
      return { body: { rooms } };
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Atacama" });
    await user.type(screen.getByLabelText("Reservations date"), "2027-03-15");
    await user.click(screen.getByRole("button", { name: "Show reservations" }));
    await user.click(await screen.findByRole("button", { name: "Reschedule Weekly sync" }));
    const start = screen.getByLabelText("New start time");
    await user.clear(start);
    await user.type(start, "11:00");
    const end = screen.getByLabelText("New end time");
    await user.clear(end);
    await user.type(end, "12:00");
    await user.click(screen.getByRole("button", { name: "Confirm reschedule" }));
    expect(await screen.findByText("Rescheduled", { exact: false })).toBeInTheDocument();
    expect(patched).toEqual({ date: "2027-03-15", start: "11:00", end: "12:00" });
    const row = screen.getByText("Weekly sync").closest("tr")!;
    expect(within(row).getByText("11:00")).toBeInTheDocument();
    expect(screen.queryByLabelText("New date")).toBeNull();
  });
});
