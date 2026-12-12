import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "./App";
import { apiError, seedRooms, stubApi } from "./test-server";

const SEARCH =
  "GET /api/availability?date=2027-03-15&start=09%3A00&end=10%3A00&attendees=3";

async function fillSearch(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Date", { exact: true }), "2027-03-15");
  await user.type(screen.getByLabelText("Start time"), "09:00");
  await user.type(screen.getByLabelText("End time"), "10:00");
  await user.type(screen.getByLabelText("Attendees"), "3");
}

describe("Find a room", () => {
  it("finds rooms, books one with a title and reports Booked", async () => {
    const user = userEvent.setup();
    const { calls } = stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      [SEARCH]: [{ status: 200, body: { rooms: seedRooms.rooms } }],
      "POST /api/reservations": [
        {
          status: 201,
          body: {
            id: "r-010",
            room_id: "titicaca",
            date: "2027-03-15",
            start: "09:00",
            end: "10:00",
            title: "Kickoff",
            attendees: 3,
            status: "active",
          },
        },
      ],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });
    await fillSearch(user);
    await user.click(screen.getByRole("button", { name: "Find rooms" }));

    await user.click(
      await screen.findByRole("button", { name: "Book Titicaca" }),
    );
    expect(screen.getByLabelText("Title")).toHaveFocus();
    await user.type(screen.getByLabelText("Title"), "Kickoff");
    await user.click(screen.getByRole("button", { name: "Confirm booking" }));

    expect(await screen.findByText(/Booked/)).toBeInTheDocument();
    expect(calls.at(-1)?.body).toEqual({
      room_id: "titicaca",
      date: "2027-03-15",
      start: "09:00",
      end: "10:00",
      title: "Kickoff",
      attendees: 3,
    });
    expect(
      screen.queryByRole("button", { name: "Book Titicaca" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Title")).not.toBeInTheDocument();
  });

  it("books with the searched interval even if the form was edited afterwards", async () => {
    const user = userEvent.setup();
    const { calls } = stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      [SEARCH]: [{ status: 200, body: { rooms: seedRooms.rooms } }],
      "POST /api/reservations": [
        apiError(409, "reservation_conflict", "Already booked.", null),
      ],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });
    await fillSearch(user);
    await user.click(screen.getByRole("button", { name: "Find rooms" }));
    await user.click(await screen.findByRole("button", { name: "Book Andes" }));

    await user.clear(screen.getByLabelText("Start time"));
    await user.type(screen.getByLabelText("Start time"), "15:00");
    await user.type(screen.getByLabelText("Title"), "Sync");
    await user.click(screen.getByRole("button", { name: "Confirm booking" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Already booked.",
    );
    expect(calls.at(-1)?.body).toMatchObject({ start: "09:00" });
    expect(
      screen.getByRole("button", { name: "Book Andes" }),
    ).toBeInTheDocument();
  });

  it("says No rooms when nothing is available", async () => {
    const user = userEvent.setup();
    stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      [SEARCH]: [{ status: 200, body: { rooms: [] } }],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });
    await fillSearch(user);

    await user.click(screen.getByRole("button", { name: "Find rooms" }));

    expect(await screen.findByText("No rooms")).toBeInTheDocument();
    expect(
      screen.queryByRole("table", { name: "Available rooms" }),
    ).not.toBeInTheDocument();
  });

  it("does not let a late initial load erase a newer result message", async () => {
    const user = userEvent.setup();
    const api = stubApi({
      "GET /api/rooms": ["pending"],
      [SEARCH]: [{ status: 200, body: { rooms: [] } }],
    });
    render(<App />);
    await fillSearch(user);
    await user.click(screen.getByRole("button", { name: "Find rooms" }));
    await screen.findByText("No rooms");

    api.release("GET /api/rooms", 200, seedRooms);

    expect(
      await screen.findByRole("cell", { name: "Titicaca" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("No rooms");
  });
});

describe("Booking while reservations are shown", () => {
  it("reloads the shown reservations when a booking is made on the same date", async () => {
    const user = userEvent.setup();
    const booked = {
      id: "r-010",
      room_id: "andes",
      date: "2027-03-15",
      start: "09:00",
      end: "10:00",
      title: "Kickoff",
      attendees: 3,
      status: "active",
    };
    stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      "GET /api/reservations?date=2027-03-15": [
        { status: 200, body: { reservations: [] } },
        { status: 200, body: { reservations: [booked] } },
      ],
      [SEARCH]: [{ status: 200, body: { rooms: seedRooms.rooms } }],
      "POST /api/reservations": [{ status: 201, body: booked }],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });
    await user.type(screen.getByLabelText("Reservations date"), "2027-03-15");
    await user.click(screen.getByRole("button", { name: "Show reservations" }));
    await screen.findByText("No reservations");

    await fillSearch(user);
    await user.click(screen.getByRole("button", { name: "Find rooms" }));
    await user.click(await screen.findByRole("button", { name: "Book Andes" }));
    await user.type(screen.getByLabelText("Title"), "Kickoff");
    await user.click(screen.getByRole("button", { name: "Confirm booking" }));

    expect(
      await screen.findByRole("cell", { name: "Kickoff" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Booked");
  });
});
