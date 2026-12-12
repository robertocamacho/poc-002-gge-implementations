import "@testing-library/jest-dom/vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";

const rooms = [{ id: "andes", name: "Andes", capacity: 8 }];
const fetcher = vi.fn<typeof fetch>();
function respond(data: unknown, status = 200) {
  fetcher.mockResolvedValueOnce(new Response(JSON.stringify(data), { status }));
}
beforeEach(() => {
  fetcher.mockReset();
  vi.stubGlobal("fetch", fetcher);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("registers rooms, finds rooms and confirms a booking", async () => {
  respond({ rooms });
  render(<App />);
  await within(
    screen.getByRole("table", { name: "Registered rooms" }),
  ).findByText("Andes");
  respond({ id: "pacifico", name: "Pacífico", capacity: 4 });
  fireEvent.change(screen.getByLabelText("Room ID"), {
    target: { value: "pacifico" },
  });
  fireEvent.change(screen.getByLabelText("Name"), {
    target: { value: "Pacífico" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Register room" }));
  await within(
    screen.getByRole("table", { name: "Registered rooms" }),
  ).findByText("Pacífico");
  respond({ rooms });
  fireEvent.click(screen.getByRole("button", { name: "Find rooms" }));
  fireEvent.click(await screen.findByRole("button", { name: "Book Andes" }));
  expect(screen.getByLabelText("Title")).toHaveFocus();
  fireEvent.change(screen.getByLabelText("Title"), {
    target: { value: "Planning" },
  });
  respond({ id: "new" });
  fireEvent.click(screen.getByRole("button", { name: "Confirm booking" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("Booked Andes"),
  );
  expect(fetcher).toHaveBeenLastCalledWith(
    "/api/reservations",
    expect.objectContaining({
      body: JSON.stringify({
        date: "2027-03-15",
        start: "09:00",
        end: "10:00",
        attendees: 4,
        room_id: "andes",
        title: "Planning",
      }),
    }),
  );
});

it("shows and cancels reservations", async () => {
  respond({ rooms });
  render(<App />);
  await within(
    screen.getByRole("table", { name: "Registered rooms" }),
  ).findByText("Andes");
  const reservation = {
    id: "r1",
    room_id: "andes",
    date: "2027-03-15",
    start: "10:00",
    end: "11:00",
    title: "Planning",
    attendees: 4,
    status: "active",
  };
  respond({ reservations: [reservation] });
  fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
  const cancel = await screen.findByRole("button", { name: "Cancel Planning" });
  respond({ ...reservation, status: "cancelled" });
  fireEvent.click(cancel);
  await screen.findByText("cancelled");
  const row = screen.getByText("Planning").closest("tr")!;
  expect(within(row).queryByRole("button")).toBeNull();
});

it("reports loading, server errors and empty results and recovers after failures", async () => {
  let resolve!: (value: Response) => void;
  fetcher.mockReturnValueOnce(
    new Promise<Response>((done) => {
      resolve = done;
    }),
  );
  render(<App />);
  expect(screen.getByRole("status")).toHaveTextContent("Loading");
  resolve(new Response(JSON.stringify({ rooms })));
  await within(
    screen.getByRole("table", { name: "Registered rooms" }),
  ).findByText("Andes");
  respond({ error: { message: "End time must be after start time." } }, 422);
  fireEvent.click(screen.getByRole("button", { name: "Find rooms" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "End time must be after start time.",
  );
  respond({ rooms: [] });
  fireEvent.click(screen.getByRole("button", { name: "Find rooms" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("No rooms"),
  );
  expect(screen.queryByRole("alert")).toBeNull();
  respond({ reservations: [] });
  fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("No reservations"),
  );
  fetcher.mockRejectedValueOnce(new Error("Connection lost."));
  fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Connection lost.",
  );
  expect(
    screen.getByRole("button", { name: "Show reservations" }),
  ).toBeEnabled();
});

it("shows weekly hours, validates exception input and saves and removes exceptions", async () => {
  respond({ rooms });
  render(<App />);
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Show schedule" })).toBeEnabled(),
  );
  respond({
    room_id: "andes",
    weekly: { monday: [{ start: "08:00", end: "20:00" }], sunday: [] },
  });
  respond({ exceptions: [] });
  fireEvent.click(screen.getByRole("button", { name: "Show schedule" }));
  const table = await screen.findByRole("table", { name: "Weekly schedule" });
  expect(within(table).getByText("08:00–20:00")).toBeVisible();
  expect(within(table).getByText("Closed")).toBeVisible();
  fireEvent.change(screen.getByLabelText("Exception opening"), {
    target: { value: "bad" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Enter opening intervals",
  );
  const exception = {
    date: "2027-03-17",
    intervals: [
      { start: "09:00", end: "12:00" },
      { start: "14:00", end: "18:00" },
    ],
  };
  fireEvent.change(screen.getByLabelText("Exception opening"), {
    target: { value: "09:00-12:00, 14:00-18:00" },
  });
  respond(exception);
  respond({ exceptions: [exception] });
  fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("Saved exception"),
  );
  expect(fetcher).toHaveBeenCalledWith(
    "/api/rooms/andes/exceptions/2027-03-17",
    expect.objectContaining({
      method: "PUT",
      body: JSON.stringify({ intervals: exception.intervals }),
    }),
  );
  expect(screen.queryByRole("alert")).toBeNull();
  fetcher.mockResolvedValueOnce(new Response(null, { status: 204 }));
  respond({ exceptions: [] });
  fireEvent.click(
    screen.getByRole("button", { name: "Remove exception 2027-03-17" }),
  );
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("Removed exception"),
  );
  expect(fetcher).toHaveBeenCalledWith(
    "/api/rooms/andes/exceptions/2027-03-17",
    expect.objectContaining({ method: "DELETE" }),
  );
});

it("reports opening conflicts and can save an empty opening for another room", async () => {
  respond({
    rooms: [...rooms, { id: "atacama", name: "Atacama", capacity: 4 }],
  });
  render(<App />);
  await screen.findByRole("option", { name: "Atacama" });
  respond(
    {
      error: {
        message: "These opening hours would exclude an active reservation.",
      },
    },
    409,
  );
  fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "exclude an active reservation",
  );
  fireEvent.change(screen.getByLabelText("Schedule room"), {
    target: { value: "atacama" },
  });
  respond({ date: "2027-03-17", intervals: [] });
  respond({ exceptions: [{ date: "2027-03-17", intervals: [] }] });
  fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("Saved exception"),
  );
  expect(fetcher).toHaveBeenCalledWith(
    "/api/rooms/atacama/exceptions/2027-03-17",
    expect.objectContaining({ method: "PUT", body: '{"intervals":[]}' }),
  );
  expect(
    within(
      screen.getByRole("table", { name: "Calendar exceptions" }),
    ).getByText("Closed"),
  ).toBeVisible();
});

it("retains a failed reschedule and then follows the reservation to its new date", async () => {
  respond({ rooms });
  render(<App />);
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Show reservations" }),
    ).toBeEnabled(),
  );
  const reservation = {
    id: "r1",
    room_id: "andes",
    date: "2027-03-15",
    start: "09:00",
    end: "10:00",
    title: "Planning",
    attendees: 4,
    status: "active",
  };
  respond({ reservations: [reservation] });
  fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
  fireEvent.click(
    await screen.findByRole("button", { name: "Reschedule Planning" }),
  );
  expect(screen.getByLabelText("New date")).toHaveFocus();
  fireEvent.change(screen.getByLabelText("New date"), {
    target: { value: "2027-03-17" },
  });
  respond(
    { error: { message: "This room is closed for part or all of that time." } },
    422,
  );
  fireEvent.click(screen.getByRole("button", { name: "Confirm reschedule" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("closed");
  expect(screen.getByRole("row", { name: /Andes 2027-03-15/ })).toBeVisible();
  fireEvent.change(screen.getByLabelText("New date"), {
    target: { value: "2027-03-16" },
  });
  fireEvent.change(screen.getByLabelText("New start time"), {
    target: { value: "11:00" },
  });
  fireEvent.change(screen.getByLabelText("New end time"), {
    target: { value: "12:00" },
  });
  const moved = {
    ...reservation,
    date: "2027-03-16",
    start: "11:00",
    end: "12:00",
  };
  respond(moved);
  respond({ reservations: [moved] });
  fireEvent.click(screen.getByRole("button", { name: "Confirm reschedule" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent(
      "Rescheduled Planning",
    ),
  );
  expect(screen.getByLabelText("Reservations date")).toHaveValue("2027-03-16");
  expect(
    screen.getByRole("row", { name: /Andes 2027-03-16 11:00 12:00 Planning/ }),
  ).toBeVisible();
  expect(fetcher).toHaveBeenCalledWith(
    "/api/reservations/r1",
    expect.objectContaining({
      method: "PATCH",
      body: '{"date":"2027-03-16","start":"11:00","end":"12:00"}',
    }),
  );
  expect(
    screen.queryByRole("button", { name: "Confirm reschedule" }),
  ).toBeNull();
});
