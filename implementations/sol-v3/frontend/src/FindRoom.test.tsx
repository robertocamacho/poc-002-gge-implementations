import { afterEach, expect, test, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { FindRoom } from "./FindRoom";

const fetchMock = vi.fn<typeof fetch>();
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

const result = {
  date: "2027-03-15",
  start: "09:00",
  end: "10:00",
  attendees: 4,
  rooms: [
    { id: "andes", name: "Andes", capacity: 8 },
    { id: "atacama", name: "Atacama", capacity: 4 },
  ],
};

test("search criteria stay attached to the chosen room through booking", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(result)));
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ id: "new-reservation", status: "active" }), {
      status: 201,
    }),
  );
  render(<FindRoom />);
  fireEvent.click(screen.getByRole("button", { name: "Find rooms" }));
  fireEvent.click(await screen.findByRole("button", { name: "Book Andes" }));
  fireEvent.change(screen.getByLabelText("Title"), {
    target: { value: "Planning" },
  });
  fireEvent.change(screen.getByLabelText("Start time"), {
    target: { value: "12:00" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Confirm booking" }));
  await screen.findByText("Booked. Your room is ready for the meeting.");
  expect(
    screen.queryByRole("button", { name: "Book Andes" }),
  ).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Book Atacama" })).toBeVisible();
  expect(fetchMock.mock.lastCall?.[1]?.body).toBe(
    '{"date":"2027-03-15","start":"09:00","end":"10:00","attendees":4,"room_id":"andes","title":"Planning"}',
  );
  expect(screen.queryByLabelText("Title")).not.toBeInTheDocument();
});

test("empty search results are announced", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ ...result, rooms: [] })),
  );
  render(<FindRoom />);
  fireEvent.click(screen.getByRole("button", { name: "Find rooms" }));
  expect(await screen.findByText("No rooms")).toHaveAttribute("role", "status");
});

test("a booking conflict leaves the form available for recovery", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(result)));
  fetchMock.mockResolvedValueOnce(
    new Response(
      JSON.stringify({
        error: {
          code: "reservation_conflict",
          message: "This room is already booked for that time.",
          field: null,
        },
      }),
      { status: 409 },
    ),
  );
  render(<FindRoom />);
  fireEvent.click(screen.getByRole("button", { name: "Find rooms" }));
  fireEvent.click(await screen.findByRole("button", { name: "Book Andes" }));
  fireEvent.change(screen.getByLabelText("Title"), {
    target: { value: "Planning" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Confirm booking" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "This room is already booked for that time.",
  );
  expect(screen.getByRole("button", { name: "Find rooms" })).toBeEnabled();
  expect(screen.getByLabelText("Title")).toHaveValue("Planning");
});
