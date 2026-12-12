import { afterEach, expect, test, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { RoomSchedule } from "./RoomSchedule";

const fetchMock = vi.fn<typeof fetch>();
const rooms = [
  { id: "andes", name: "Andes", capacity: 8 },
  { id: "atacama", name: "Atacama", capacity: 4 },
];
const weekly = {
  monday: [
    { start: "06:00", end: "12:00" },
    { start: "13:00", end: "22:00" },
  ],
  tuesday: [],
  wednesday: [],
  thursday: [],
  friday: [],
  saturday: [],
  sunday: [],
};
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

test("selected room shows all weekdays and changing room clears the old schedule", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ room_id: "andes", weekly })),
  );
  render(<RoomSchedule rooms={rooms} />);
  fireEvent.click(screen.getByRole("button", { name: "Show schedule" }));
  expect(screen.getByRole("status")).toHaveTextContent("Loading");
  await screen.findByText("Monday");
  expect(screen.getAllByRole("row")).toHaveLength(8);
  expect(
    within(screen.getByText("Monday").closest("tr")!).getByText(
      "06:00–12:00, 13:00–22:00",
    ),
  ).toBeVisible();
  expect(
    within(screen.getByText("Sunday").closest("tr")!).getByText("Closed"),
  ).toBeVisible();
  fireEvent.change(screen.getByLabelText("Schedule room"), {
    target: { value: "atacama" },
  });
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
});

test("exception text becomes exact intervals and an empty opening closes the date", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ date: "2027-03-17", intervals: [] })),
  );
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ date: "2027-03-17", intervals: [] })),
  );
  render(<RoomSchedule rooms={rooms} />);
  fireEvent.change(screen.getByLabelText("Exception opening"), {
    target: { value: "09:00-12:00, 14:00-18:00" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
  await screen.findByText("Exception saved.");
  expect(fetchMock.mock.lastCall).toEqual([
    "/api/rooms/andes/exceptions/2027-03-17",
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: '{"intervals":[{"start":"09:00","end":"12:00"},{"start":"14:00","end":"18:00"}]}',
    },
  ]);
  fireEvent.change(screen.getByLabelText("Exception opening"), {
    target: { value: " " },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
  await screen.findByText("Exception saved.");
  expect(fetchMock.mock.lastCall?.[1]?.body).toBe('{"intervals":[]}');
});

test("exception server errors appear in alert and leave the form usable", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(
    new Response(
      JSON.stringify({
        error: {
          code: "opening_conflict",
          message: "Opening changes would exclude an active reservation.",
          field: null,
        },
      }),
      { status: 409 },
    ),
  );
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ date: "2027-03-17", intervals: [] })),
  );
  render(<RoomSchedule rooms={rooms} />);
  fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Opening changes would exclude an active reservation.",
  );
  fireEvent.change(screen.getByLabelText("Exception date"), {
    target: { value: "2027-03-18" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
  await screen.findByText("Exception saved.");
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

test("malformed opening text is sent for server validation without discarding endpoints", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(
    new Response(
      JSON.stringify({
        error: {
          code: "invalid_request",
          message: "The request contains an invalid field.",
          field: "intervals",
        },
      }),
      { status: 422 },
    ),
  );
  render(<RoomSchedule rooms={rooms} />);
  fireEvent.change(screen.getByLabelText("Exception opening"), {
    target: { value: "09:00-12:00-extra" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save exception" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The request contains an invalid field.",
  );
  expect(fetchMock.mock.lastCall?.[1]?.body).toBe(
    '{"intervals":[{"start":"09:00","end":"12:00-extra"}]}',
  );
});
