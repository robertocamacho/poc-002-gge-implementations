import { afterEach, expect, test, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { Reservations } from "./Reservations";

const fetchMock = vi.fn<typeof fetch>();
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});
const reservation = {
  id: "r-001",
  room_id: "andes",
  date: "2027-03-15",
  start: "09:00",
  end: "10:00",
  title: "<b>Planning</b>",
  attendees: 4,
  status: "active",
};

test("list renders safe text, cancellation updates only the selected row", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(
    new Response(
      JSON.stringify({
        reservations: [
          reservation,
          { ...reservation, id: "r-002", title: "Other", status: "cancelled" },
        ],
      }),
    ),
  );
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ ...reservation, status: "cancelled" })),
  );
  render(<Reservations />);
  fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
  const title = await screen.findByText("<b>Planning</b>");
  expect(title.querySelector("b")).toBeNull();
  fireEvent.click(
    screen.getByRole("button", { name: "Cancel <b>Planning</b>" }),
  );
  await screen.findByText("Reservation cancelled.");
  expect(within(title.closest("tr")!).getByText("cancelled")).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Cancel <b>Planning</b>" }),
  ).not.toBeInTheDocument();
  expect(screen.getByText("Other")).toBeVisible();
});

test("empty day is announced", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ reservations: [] })),
  );
  render(<Reservations />);
  fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
  expect(await screen.findByText("No reservations")).toHaveAttribute(
    "role",
    "status",
  );
});

test("failed loading shows an alert and allows another request", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockRejectedValueOnce(new TypeError("offline"));
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ reservations: [] })),
  );
  render(<Reservations />);
  fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Unable to reach the server.",
  );
  fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
  await screen.findByText("No reservations");
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

test("reschedule updates the selected row date and time and announces success", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ reservations: [reservation] })),
  );
  fetchMock.mockResolvedValueOnce(
    new Response(
      JSON.stringify({
        ...reservation,
        date: "2027-03-16",
        start: "11:00",
        end: "12:00",
      }),
    ),
  );
  render(<Reservations />);
  fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
  fireEvent.click(
    await screen.findByRole("button", { name: "Reschedule <b>Planning</b>" }),
  );
  expect(screen.getByLabelText("New date")).toHaveValue("2027-03-15");
  fireEvent.change(screen.getByLabelText("New date"), {
    target: { value: "2027-03-16" },
  });
  fireEvent.change(screen.getByLabelText("New start time"), {
    target: { value: "11:00" },
  });
  fireEvent.change(screen.getByLabelText("New end time"), {
    target: { value: "12:00" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Confirm reschedule" }));
  await screen.findByText("Rescheduled.");
  const row = screen.getByText("<b>Planning</b>").closest("tr")!;
  expect(row).toHaveTextContent("2027-03-16andes11:0012:00");
  expect(screen.queryByLabelText("New date")).not.toBeInTheDocument();
  expect(fetchMock.mock.lastCall?.[1]?.method).toBe("PATCH");
});

test("failed rescheduling retains the row and editing fields for correction", async () => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify({ reservations: [reservation] })),
  );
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
  render(<Reservations />);
  fireEvent.click(screen.getByRole("button", { name: "Show reservations" }));
  fireEvent.click(
    await screen.findByRole("button", { name: "Reschedule <b>Planning</b>" }),
  );
  fireEvent.change(screen.getByLabelText("New end time"), {
    target: { value: "11:00" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Confirm reschedule" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "This room is already booked for that time.",
  );
  expect(screen.getByText("<b>Planning</b>").closest("tr")).toHaveTextContent(
    "09:0010:00",
  );
  expect(screen.getByLabelText("New end time")).toHaveValue("11:00");
  expect(
    screen.getByRole("button", { name: "Confirm reschedule" }),
  ).toBeEnabled();
});
