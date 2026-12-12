import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "./App";
import { apiError, seedRooms, stubApi } from "./test-server";

describe("Reservations", () => {
  it("shows reservations with room, times, title, attendees and status and cancels one", async () => {
    const user = userEvent.setup();
    const reservation = {
      id: "r-001",
      room_id: "andes",
      date: "2027-03-15",
      start: "09:00",
      end: "10:00",
      title: "Weekly sync",
      attendees: 6,
      status: "active",
    };
    stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      "GET /api/reservations?date=2027-03-15": [
        {
          status: 200,
          body: {
            reservations: [
              reservation,
              {
                ...reservation,
                id: "r-005",
                title: "Retro",
                status: "cancelled",
              },
            ],
          },
        },
      ],
      "POST /api/reservations/r-001/cancel": [
        { status: 200, body: { ...reservation, status: "cancelled" } },
      ],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });
    await user.type(screen.getByLabelText("Reservations date"), "2027-03-15");
    await user.click(screen.getByRole("button", { name: "Show reservations" }));

    const row = (
      await screen.findByRole("cell", { name: "Weekly sync" })
    ).closest("tr");
    expect(row).toHaveTextContent("Andes (andes)");
    expect(row).toHaveTextContent("6");
    expect(
      screen.queryByRole("button", { name: "Cancel Retro" }),
    ).not.toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "Cancel Weekly sync" }),
    );

    await waitFor(() => {
      expect(row).toHaveTextContent("cancelled");
    });
    expect(
      screen.queryByRole("button", { name: "Cancel Weekly sync" }),
    ).not.toBeInTheDocument();
  });

  it("says No reservations for an empty day and renders titles as text", async () => {
    const user = userEvent.setup();
    stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      "GET /api/reservations?date=2027-03-15": [
        { status: 200, body: { reservations: [] } },
      ],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });

    await user.type(screen.getByLabelText("Reservations date"), "2027-03-15");
    await user.click(screen.getByRole("button", { name: "Show reservations" }));

    expect(await screen.findByText("No reservations")).toBeInTheDocument();
  });

  it("reports an unreachable server instead of failing silently", async () => {
    const user = userEvent.setup();
    stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      "GET /api/reservations?date=2027-03-15": ["network-failure"],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });

    await user.type(screen.getByLabelText("Reservations date"), "2027-03-15");
    await user.click(screen.getByRole("button", { name: "Show reservations" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "could not be reached",
    );
  });

  describe("rescheduling", () => {
    const reservation = {
      id: "r-001",
      room_id: "andes",
      date: "2027-03-15",
      start: "09:00",
      end: "10:00",
      title: "Weekly sync",
      attendees: 6,
      status: "active",
    };

    async function showDay(user: ReturnType<typeof userEvent.setup>) {
      await screen.findByRole("cell", { name: "Titicaca" });
      await user.type(screen.getByLabelText("Reservations date"), "2027-03-15");
      await user.click(
        screen.getByRole("button", { name: "Show reservations" }),
      );
      await screen.findByRole("cell", { name: "Weekly sync" });
    }

    it("offers Reschedule only on active rows and updates the row after confirming", async () => {
      const user = userEvent.setup();
      const { calls } = stubApi({
        "GET /api/rooms": [{ status: 200, body: seedRooms }],
        "GET /api/reservations?date=2027-03-15": [
          {
            status: 200,
            body: {
              reservations: [
                reservation,
                {
                  ...reservation,
                  id: "r-005",
                  title: "Retro",
                  status: "cancelled",
                },
              ],
            },
          },
        ],
        "PATCH /api/reservations/r-001": [
          {
            status: 200,
            body: {
              ...reservation,
              date: "2027-03-16",
              start: "11:00",
              end: "12:30",
            },
          },
        ],
      });
      render(<App />);
      await showDay(user);
      expect(
        screen.queryByRole("button", { name: "Reschedule Retro" }),
      ).not.toBeInTheDocument();

      await user.click(
        screen.getByRole("button", { name: "Reschedule Weekly sync" }),
      );
      expect(screen.getByLabelText("New date")).toHaveValue("2027-03-15");
      expect(screen.getByLabelText("New date")).toHaveFocus();
      await user.clear(screen.getByLabelText("New date"));
      await user.type(screen.getByLabelText("New date"), "2027-03-16");
      await user.clear(screen.getByLabelText("New start time"));
      await user.type(screen.getByLabelText("New start time"), "11:00");
      await user.clear(screen.getByLabelText("New end time"));
      await user.type(screen.getByLabelText("New end time"), "12:30");
      await user.click(
        screen.getByRole("button", { name: "Confirm reschedule" }),
      );

      expect(await screen.findByRole("status")).toHaveTextContent(
        "Rescheduled",
      );
      const row = screen
        .getByRole("cell", { name: "Weekly sync" })
        .closest("tr");
      expect(row).toHaveTextContent("11:00");
      expect(row).toHaveTextContent("12:30");
      expect(calls.at(-1)).toEqual({
        method: "PATCH",
        path: "/api/reservations/r-001",
        body: { date: "2027-03-16", start: "11:00", end: "12:30" },
      });
      expect(screen.queryByLabelText("New date")).not.toBeInTheDocument();
    });

    it("keeps the row and the form and shows the server message when the change is rejected", async () => {
      const user = userEvent.setup();
      stubApi({
        "GET /api/rooms": [{ status: 200, body: seedRooms }],
        "GET /api/reservations?date=2027-03-15": [
          { status: 200, body: { reservations: [reservation] } },
        ],
        "PATCH /api/reservations/r-001": [
          apiError(
            409,
            "reservation_conflict",
            "The room is already booked during part of that time.",
            null,
          ),
        ],
      });
      render(<App />);
      await showDay(user);

      await user.click(
        screen.getByRole("button", { name: "Reschedule Weekly sync" }),
      );
      await user.click(
        screen.getByRole("button", { name: "Confirm reschedule" }),
      );

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "already booked",
      );
      const row = screen
        .getByRole("cell", { name: "Weekly sync" })
        .closest("tr");
      expect(row).toHaveTextContent("09:00");
      expect(screen.getByLabelText("New date")).toBeInTheDocument();
    });
  });
});
