import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import type { Reservation, Room } from "./types";

const rooms: Room[] = [
  { id: "andes", name: "Andes", capacity: 8 },
  { id: "atacama", name: "Atacama", capacity: 4 },
];

let reservations: Reservation[];
let calls: { method: string; path: string; body: unknown }[];
let savedExceptions: { date: string; intervals: unknown[] }[];
let failNext: { status: number; code: string; message: string } | null;

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status });
}

function route(method: string, path: string, body: unknown): Response {
  const url = new URL(path, "http://x");
  if (method === "GET" && url.pathname === "/api/rooms")
    return json(200, { rooms });
  if (method === "POST" && url.pathname === "/api/rooms") {
    const room = body as Room;
    rooms.push(room);
    return json(201, room);
  }
  if (url.pathname === "/api/availability") {
    return json(200, {
      rooms: url.searchParams.get("attendees") === "0" ? [] : rooms,
    });
  }
  if (method === "GET" && url.pathname === "/api/reservations") {
    const date = url.searchParams.get("date");
    return json(200, {
      reservations: reservations.filter((r) => r.date === date),
    });
  }
  if (method === "POST" && url.pathname === "/api/reservations") {
    const input = body as Omit<Reservation, "id" | "status">;
    const created: Reservation = { ...input, id: "r-100", status: "active" };
    reservations.push(created);
    return json(201, created);
  }
  const weekly: Record<string, unknown> = {};
  for (const day of [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
  ])
    weekly[day] = day === "sunday" ? [] : [{ start: "08:00", end: "18:00" }];
  if (method === "GET" && url.pathname === "/api/rooms/andes/schedule")
    return json(200, { room_id: "andes", weekly });
  if (method === "GET" && url.pathname === "/api/rooms/andes/exceptions")
    return json(200, { room_id: "andes", exceptions: savedExceptions });
  const exception = /^\/api\/rooms\/andes\/exceptions\/(.+)$/.exec(
    url.pathname,
  );
  if (exception && method === "PUT") {
    const saved = {
      date: exception[1] ?? "",
      intervals: (body as { intervals: unknown[] }).intervals,
    };
    savedExceptions.push(saved);
    return json(200, saved);
  }
  const patch = /^\/api\/reservations\/([^/]+)$/.exec(url.pathname);
  if (patch && method === "PATCH") {
    const found = reservations.find((r) => r.id === patch[1]);
    if (found) Object.assign(found, body);
    return json(200, found);
  }
  const cancel = /^\/api\/reservations\/(.+)\/cancel$/.exec(url.pathname);
  if (cancel && method === "POST") {
    const found = reservations.find((r) => r.id === cancel[1]);
    if (found) found.status = "cancelled";
    return json(200, found);
  }
  return json(404, {
    error: { code: "not_found", message: "Nope.", field: null },
  });
}

beforeEach(() => {
  rooms.splice(2);
  failNext = null;
  savedExceptions = [];
  calls = [];
  reservations = [
    {
      id: "r-001",
      room_id: "andes",
      date: "2027-03-15",
      start: "09:00",
      end: "10:00",
      title: "Weekly sync",
      attendees: 6,
      status: "active",
    },
    {
      id: "r-002",
      room_id: "atacama",
      date: "2027-03-15",
      start: "09:00",
      end: "09:30",
      title: "Old standup",
      attendees: 2,
      status: "cancelled",
    },
  ];
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const body =
        typeof init?.body === "string"
          ? (JSON.parse(init.body) as unknown)
          : undefined;
      calls.push({ method, path, body });
      if (failNext && method !== "GET") {
        const { status, code, message } = failNext;
        failNext = null;
        return Promise.resolve(
          json(status, { error: { code, message, field: null } }),
        );
      }
      return Promise.resolve(route(method, path, body));
    }),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label, { exact: true }), {
    target: { value },
  });
}

async function loaded() {
  render(<App />);
  await screen.findByRole("cell", { name: "Andes" });
}

describe("App", () => {
  it("shows the rooms table", async () => {
    await loaded();
    const table = screen.getAllByRole("table")[0];
    expect(within(table).getByText("atacama")).toBeInTheDocument();
    expect(within(table).getByText("8")).toBeInTheDocument();
  });

  it("registers a room and lists it", async () => {
    await loaded();
    type("Room ID", "nuevo");
    type("Name", "Nuevo");
    type("Capacity", "6");
    fireEvent.click(screen.getByRole("button", { name: "Register room" }));
    expect(await screen.findByText("nuevo")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      id: "nuevo",
      name: "Nuevo",
      capacity: 6,
    });
    expect(screen.getByLabelText("Room ID")).toHaveValue("");
  });

  it("finds a room and books it", async () => {
    await loaded();
    type("Date", "2027-03-16");
    type("Start time", "09:00");
    type("End time", "10:00");
    type("Attendees", "3");
    fireEvent.click(screen.getByRole("button", { name: "Find rooms" }));
    const book = await screen.findByRole("button", { name: "Book Andes" });
    fireEvent.click(book);
    const title = screen.getByLabelText("Title");
    expect(title).toHaveFocus();
    fireEvent.change(title, { target: { value: "Kickoff" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm booking" }));
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent("Booked"),
    );
    expect(screen.queryByRole("button", { name: "Book Andes" })).toBeNull();
    expect(
      screen.getByRole("button", { name: "Book Atacama" }),
    ).toBeInTheDocument();
    expect(
      calls.find((c) => c.path === "/api/reservations" && c.method === "POST")
        ?.body,
    ).toEqual({
      room_id: "andes",
      date: "2027-03-16",
      start: "09:00",
      end: "10:00",
      title: "Kickoff",
      attendees: 3,
    });
  });

  it("reports when no rooms are available", async () => {
    await loaded();
    type("Attendees", "0");
    fireEvent.click(screen.getByRole("button", { name: "Find rooms" }));
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent("No rooms"),
    );
  });

  it("shows reservations, cancels one and reports empty days", async () => {
    await loaded();
    type("Reservations date", "2027-03-15");
    fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
    const cancel = await screen.findByRole("button", {
      name: "Cancel Weekly sync",
    });
    expect(
      screen.queryByRole("button", { name: /Cancel Old standup/ }),
    ).toBeNull();
    fireEvent.click(cancel);
    await waitFor(() =>
      expect(
        screen.queryByRole("button", { name: /Cancel Weekly/ }),
      ).toBeNull(),
    );
    expect(screen.getAllByText("cancelled")).toHaveLength(2);

    type("Reservations date", "2027-04-01");
    fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent("No reservations"),
    );
  });

  it("refreshes a displayed reservation list after booking", async () => {
    await loaded();
    type("Reservations date", "2027-03-15");
    fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
    await screen.findByText("Weekly sync");
    type("Date", "2027-03-15");
    type("Start time", "11:00");
    type("End time", "12:00");
    type("Attendees", "2");
    fireEvent.click(screen.getByRole("button", { name: "Find rooms" }));
    fireEvent.click(
      await screen.findByRole("button", { name: "Book Atacama" }),
    );
    fireEvent.change(screen.getByLabelText("Title"), {
      target: { value: "Late talk" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm booking" }));
    expect(await screen.findByText("Late talk")).toBeInTheDocument();
  });

  it("shows server errors in an alert and stays usable", async () => {
    await loaded();
    failNext = {
      status: 409,
      code: "room_exists",
      message: "That room id is taken.",
    };
    type("Room ID", "andes");
    type("Name", "Again");
    type("Capacity", "2");
    fireEvent.click(screen.getByRole("button", { name: "Register room" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "That room id is taken.",
    );
    expect(screen.getByRole("button", { name: "Register room" })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
    await waitFor(() =>
      expect(screen.queryByText("That room id is taken.")).toBeNull(),
    );
  });

  it("shows a failed booking error and keeps the form", async () => {
    await loaded();
    fireEvent.click(screen.getByRole("button", { name: "Find rooms" }));
    fireEvent.click(await screen.findByRole("button", { name: "Book Andes" }));
    failNext = {
      status: 409,
      code: "reservation_conflict",
      message: "Already booked.",
    };
    fireEvent.click(screen.getByRole("button", { name: "Confirm booking" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Already booked.",
    );
    expect(
      screen.getByRole("button", { name: "Confirm booking" }),
    ).toBeEnabled();
  });

  it("reports a failed cancellation", async () => {
    await loaded();
    type("Reservations date", "2027-03-15");
    fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
    const cancel = await screen.findByRole("button", {
      name: "Cancel Weekly sync",
    });
    failNext = { status: 404, code: "reservation_not_found", message: "Gone." };
    fireEvent.click(cancel);
    expect(await screen.findByRole("alert")).toHaveTextContent("Gone.");
    expect(
      screen.getByRole("button", { name: "Cancel Weekly sync" }),
    ).toBeInTheDocument();
  });

  it("shows loading while a request is pending", async () => {
    let release: (r: Response) => void = () => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>((resolve) => (release = resolve))),
    );
    render(<App />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading");
    release(json(200, { rooms }));
    await screen.findByRole("cell", { name: "Andes" });
    expect(screen.getByRole("status")).not.toHaveTextContent("Loading");
  });

  it("reports a failure while loading rooms", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("down")));
    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /could not be reached/,
    );
  });

  it("shows a room schedule with Closed days", async () => {
    await loaded();
    fireEvent.click(screen.getByRole("button", { name: "Show schedule" }));
    const monday = await screen.findByRole("row", { name: /Monday/ });
    expect(monday).toHaveTextContent("08:00–18:00");
    expect(screen.getByRole("row", { name: /Sunday/ })).toHaveTextContent(
      "Closed",
    );
    expect(calls.map((c) => c.path)).toContain("/api/rooms/andes/schedule");
  });

  it("saves an exception and lists it", async () => {
    await loaded();
    type("Exception date", "2027-03-20");
    type("Exception opening", "09:00-12:00, 14:00-18:00");
    fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent("Exception saved"),
    );
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({
      intervals: [
        { start: "09:00", end: "12:00" },
        { start: "14:00", end: "18:00" },
      ],
    });
    expect(screen.getByText("2027-03-20")).toBeInTheDocument();
    expect(screen.getByText("09:00–12:00, 14:00–18:00")).toBeInTheDocument();
  });

  it("saves an empty exception as closed", async () => {
    await loaded();
    type("Exception date", "2027-03-21");
    fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT")?.body).toEqual({
        intervals: [],
      }),
    );
  });

  it("rejects unreadable exception text and reports server errors", async () => {
    await loaded();
    type("Exception date", "2027-03-20");
    type("Exception opening", "morning");
    fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/09:00-12:00/);
    expect(calls.some((c) => c.method === "PUT")).toBe(false);

    type("Exception opening", "09:00-12:00");
    failNext = {
      status: 409,
      code: "opening_conflict",
      message: "A reservation would be outside opening hours.",
    };
    fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "outside opening hours",
    );
    expect(
      screen.getByRole("button", { name: "Save exception" }),
    ).toBeEnabled();
  });

  it("reschedules an active reservation", async () => {
    await loaded();
    type("Reservations date", "2027-03-15");
    fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
    expect(
      await screen.findByRole("button", { name: "Reschedule Weekly sync" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Reschedule Old standup/ }),
    ).toBeNull();
    expect(screen.queryByLabelText("New date")).toBeNull();
    fireEvent.click(
      screen.getByRole("button", { name: "Reschedule Weekly sync" }),
    );
    type("New date", "2027-03-16");
    type("New start time", "13:00");
    type("New end time", "14:00");
    fireEvent.click(screen.getByRole("button", { name: "Confirm reschedule" }));
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent("Rescheduled"),
    );
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
      date: "2027-03-16",
      start: "13:00",
      end: "14:00",
    });
    const row = screen.getByRole("row", { name: /Weekly sync/ });
    expect(row).toHaveTextContent("13:00");
    expect(screen.queryByLabelText("New date")).toBeNull();
  });

  it("keeps the reschedule form when the server refuses", async () => {
    await loaded();
    type("Reservations date", "2027-03-15");
    fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
    fireEvent.click(
      await screen.findByRole("button", { name: "Reschedule Weekly sync" }),
    );
    failNext = {
      status: 409,
      code: "reservation_conflict",
      message: "Room is busy then.",
    };
    fireEvent.click(screen.getByRole("button", { name: "Confirm reschedule" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Room is busy then.",
    );
    expect(screen.getByLabelText("New date")).toBeInTheDocument();
  });
});
