import { afterEach, expect, test, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { Rooms } from "./Rooms";

const fetchMock = vi.fn<typeof fetch>();
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

test("rooms load, a room is registered, and the form resets", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(
    new Response(
      JSON.stringify({ rooms: [{ id: "zz", name: "Zebra", capacity: 2 }] }),
    ),
  );
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ id: "aa", name: "Alpine", capacity: 10 }), {
      status: 201,
    }),
  );
  render(<Rooms />);
  expect(screen.getByText("Loading")).toHaveTextContent("Loading");
  await screen.findByRole("cell", { name: "Zebra" });
  fireEvent.change(screen.getByLabelText("Room ID"), {
    target: { value: "aa" },
  });
  fireEvent.change(screen.getByLabelText("Name"), {
    target: { value: "Alpine" },
  });
  fireEvent.change(screen.getByLabelText("Capacity"), {
    target: { value: "10" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Register room" }));
  await screen.findByRole("cell", { name: "Alpine" });
  expect(screen.getAllByRole("row")[1]).toHaveTextContent("aaAlpine10");
  expect(screen.getByText("Room registered.")).toHaveTextContent(
    "Room registered.",
  );
  expect(screen.getByLabelText("Name")).toHaveValue("");
});

test("server errors leave the registration form usable", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ rooms: [] })));
  fetchMock.mockResolvedValueOnce(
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
  render(<Rooms />);
  await screen.findByRole("button", { name: "Register room" });
  await vi.waitFor(() =>
    expect(screen.getByRole("button", { name: "Register room" })).toBeEnabled(),
  );
  fireEvent.submit(
    screen.getByRole("button", { name: "Register room" }).closest("form")!,
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Room ID is already registered.",
  );
  expect(screen.getByRole("button", { name: "Register room" })).toBeEnabled();
});
