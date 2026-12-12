import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "./App";
import { apiError, seedRooms, stubApi } from "./test-server";

describe("App", () => {
  it("lists the rooms returned by the server", async () => {
    stubApi({ "GET /api/rooms": [{ status: 200, body: seedRooms }] });

    render(<App />);

    expect(
      await screen.findByRole("cell", { name: "Titicaca" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("");
  });

  it("shows Loading while a request is pending", async () => {
    stubApi({ "GET /api/rooms": ["pending"] });

    render(<App />);

    expect(await screen.findByRole("status")).toHaveTextContent("Loading");
  });

  it("shows the server message in an alert and keeps the page usable when loading fails", async () => {
    stubApi({
      "GET /api/rooms": [
        apiError(500, "internal_error", "Something broke.", null),
      ],
    });

    render(<App />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Something broke.",
    );
    expect(screen.getByRole("button", { name: "Register room" })).toBeEnabled();
  });

  it("registers a room and shows it in sorted position", async () => {
    const user = userEvent.setup();
    const { calls } = stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      "POST /api/rooms": [
        { status: 201, body: { id: "atacama", name: "Atacama", capacity: 4 } },
      ],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });

    await user.type(screen.getByLabelText("Room ID"), "atacama");
    await user.type(screen.getByLabelText("Name", { exact: true }), "Atacama");
    await user.type(screen.getByLabelText("Capacity"), "4");
    await user.click(screen.getByRole("button", { name: "Register room" }));

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Room registered",
    );
    const ids = within(screen.getByRole("table", { name: "Rooms" }))
      .getAllByRole("row")
      .map((row) => row.textContent);
    expect(ids).toEqual([
      "IDNameCapacity",
      "andesAndes8",
      "atacamaAtacama4",
      "titicacaTiticaca12",
    ]);
    expect(calls.at(-1)?.body).toEqual({
      id: "atacama",
      name: "Atacama",
      capacity: 4,
    });
    expect(screen.getByLabelText("Room ID")).toHaveValue("");
  });

  it("sends non-integer capacity text verbatim and shows the server rejection", async () => {
    const user = userEvent.setup();
    const { calls } = stubApi({
      "GET /api/rooms": [{ status: 200, body: seedRooms }],
      "POST /api/rooms": [
        apiError(
          422,
          "invalid_request",
          "capacity must be an integer.",
          "capacity",
        ),
      ],
    });
    render(<App />);
    await screen.findByRole("cell", { name: "Titicaca" });

    await user.type(screen.getByLabelText("Capacity"), "2.5");
    await user.click(screen.getByRole("button", { name: "Register room" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "capacity must be an integer.",
    );
    expect(calls.at(-1)?.body).toMatchObject({ capacity: "2.5" });
    expect(screen.getByLabelText("Capacity")).toHaveValue("2.5");
  });
});
