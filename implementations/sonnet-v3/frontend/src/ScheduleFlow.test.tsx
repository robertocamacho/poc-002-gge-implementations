import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "./App";
import { apiError, seedRooms, stubApi } from "./test-server";

const day = [{ start: "08:00", end: "18:00" }];

const atacamaSchedule = {
  room_id: "andes",
  weekly: {
    monday: day,
    tuesday: [
      { start: "07:00", end: "12:00" },
      { start: "13:00", end: "19:00" },
    ],
    wednesday: day,
    thursday: day,
    friday: day,
    saturday: [],
    sunday: [],
  },
};

describe("Room schedule", () => {
  it("lists every weekday with its opening intervals or Closed", async () => {
    const user = userEvent.setup();
    stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      "GET /api/rooms/titicaca/schedule": [
        { status: 200, body: { ...atacamaSchedule, room_id: "titicaca" } },
      ],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });

    await user.selectOptions(
      screen.getByLabelText("Schedule room"),
      "titicaca",
    );
    await user.click(screen.getByRole("button", { name: "Show schedule" }));

    const table = await screen.findByRole("table", { name: "Weekly schedule" });
    expect(
      within(table).getByRole("row", { name: /Monday/ }),
    ).toHaveTextContent("08:00-18:00");
    expect(
      within(table).getByRole("row", { name: /Tuesday/ }),
    ).toHaveTextContent("07:00-12:00, 13:00-19:00");
    expect(
      within(table).getByRole("row", { name: /Saturday/ }),
    ).toHaveTextContent("Closed");
    expect(within(table).getAllByRole("row")).toHaveLength(8);
  });

  it("shows the first room's schedule when no other room was chosen", async () => {
    const user = userEvent.setup();
    const { calls } = stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      "GET /api/rooms/andes/schedule": [{ status: 200, body: atacamaSchedule }],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });

    await user.click(screen.getByRole("button", { name: "Show schedule" }));

    await screen.findByRole("table", { name: "Weekly schedule" });
    expect(calls.at(-1)?.path).toBe("/api/rooms/andes/schedule");
  });

  it("saves an exception from text intervals and confirms in the status region", async () => {
    const user = userEvent.setup();
    const { calls } = stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      "PUT /api/rooms/titicaca/exceptions/2027-03-19": [
        {
          status: 200,
          body: {
            date: "2027-03-19",
            intervals: [
              { start: "09:00", end: "12:00" },
              { start: "14:00", end: "18:00" },
            ],
          },
        },
      ],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });

    await user.selectOptions(
      screen.getByLabelText("Schedule room"),
      "titicaca",
    );
    await user.type(screen.getByLabelText("Exception date"), "2027-03-19");
    await user.type(
      screen.getByLabelText("Exception opening"),
      "09:00-12:00, 14:00-18:00",
    );
    await user.click(screen.getByRole("button", { name: "Save exception" }));

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Exception saved",
    );
    expect(calls.at(-1)?.body).toEqual({
      intervals: [
        { start: "09:00", end: "12:00" },
        { start: "14:00", end: "18:00" },
      ],
    });
  });

  it("sends an empty list for an empty opening (closed) and shows server errors in the alert", async () => {
    const user = userEvent.setup();
    const { calls } = stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      "PUT /api/rooms/andes/exceptions/2027-03-15": [
        apiError(
          409,
          "opening_conflict",
          "An active reservation of this room would lie outside its opening hours.",
          null,
        ),
      ],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });

    await user.type(screen.getByLabelText("Exception date"), "2027-03-15");
    await user.click(screen.getByRole("button", { name: "Save exception" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "would lie outside its opening hours",
    );
    expect(calls.at(-1)?.body).toEqual({ intervals: [] });
  });

  it("reports a malformed opening text through the server's invalid_request message", async () => {
    const user = userEvent.setup();
    const { calls } = stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      "PUT /api/rooms/andes/exceptions/2027-03-15": [
        apiError(
          422,
          "invalid_request",
          "Each interval in intervals is bad.",
          "intervals",
        ),
      ],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });

    await user.type(screen.getByLabelText("Exception date"), "2027-03-15");
    await user.type(screen.getByLabelText("Exception opening"), "morning");
    await user.click(screen.getByRole("button", { name: "Save exception" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("is bad");
    expect(calls.at(-1)?.body).toEqual({
      intervals: [{ start: "morning", end: "" }],
    });
  });
});
