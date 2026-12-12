import { expect, test } from "@playwright/test";

test("rooms, booking, cancelling and errors through the browser", async ({
  page,
}) => {
  await page.goto("/");
  const rooms = page.getByRole("table").first();
  await expect(rooms.getByRole("cell", { name: "Huascarán" })).toBeVisible();

  // Register a room (keyboard-only submit with Enter).
  await page.getByLabel("Room ID").fill("sierra-1");
  await page.getByLabel("Name", { exact: true }).fill("Sierra");
  await page.getByLabel("Capacity").fill("5");
  await page.getByLabel("Capacity").press("Enter");
  await expect(
    rooms.getByRole("cell", { name: "Sierra", exact: true }),
  ).toBeVisible();

  // Duplicate registration reports an error and the page stays usable.
  await page.getByLabel("Room ID").fill("sierra-1");
  await page.getByLabel("Name", { exact: true }).fill("Sierra");
  await page.getByLabel("Capacity").fill("5");
  await page.getByRole("button", { name: "Register room" }).click();
  await expect(page.getByRole("alert")).toContainText("already exists");

  // Find and book.
  await page.getByLabel("Date", { exact: true }).fill("2027-03-15");
  await page.getByLabel("Start time").fill("09:00");
  await page.getByLabel("End time").fill("10:00");
  await page.getByLabel("Attendees").fill("3");
  await page.getByRole("button", { name: "Find rooms" }).click();
  await expect(page.getByRole("button", { name: "Book Andes" })).toHaveCount(0);
  await page.getByRole("button", { name: "Book Titicaca" }).click();
  await page.getByLabel("Title").fill("Team lunch");
  await page.getByRole("button", { name: "Confirm booking" }).click();
  await expect(page.getByRole("status")).toContainText("Booked");

  // Reservations and cancel.
  await page.getByLabel("Reservations date").fill("2027-03-15");
  await page.getByRole("button", { name: "Show reservations" }).click();
  const row = page.getByRole("row", { name: /Team lunch/ });
  await expect(row).toContainText("active");
  await page.getByRole("button", { name: "Cancel Team lunch" }).click();
  await expect(row).toContainText("cancelled");
  await expect(
    page.getByRole("button", { name: "Cancel Team lunch" }),
  ).toHaveCount(0);

  // Empty results.
  await page.getByLabel("Reservations date").fill("2027-04-01");
  await page.getByRole("button", { name: "Show reservations" }).click();
  await expect(page.getByRole("status")).toContainText("No reservations");
  await page.getByLabel("Date", { exact: true }).fill("2027-03-15");
  await page.getByLabel("Attendees").fill("30");
  await page.getByRole("button", { name: "Find rooms" }).click();
  await expect(page.getByRole("status")).toContainText("No rooms");

  // Invalid input is reported by the server.
  await page.getByLabel("Attendees").fill("0");
  await page.getByRole("button", { name: "Find rooms" }).click();
  await expect(page.getByRole("alert")).toContainText("attendees");
});

test("schedules, exceptions and rescheduling through the browser", async ({
  page,
}) => {
  await page.goto("/");

  // Weekly schedule of Titicaca (seeded: lunch break, short Saturday, closed Sunday).
  await page.getByLabel("Schedule room").selectOption({ label: "Titicaca" });
  await page.getByRole("button", { name: "Show schedule" }).click();
  await expect(page.getByRole("row", { name: /Monday/ })).toContainText(
    "07:00–12:00, 13:00–19:00",
  );
  await expect(page.getByRole("row", { name: /Sunday/ })).toContainText(
    "Closed",
  );

  // An exception that strands an active reservation is refused.
  await page.getByLabel("Schedule room").selectOption({ label: "Andes" });
  await page.getByLabel("Exception date").fill("2027-03-15");
  await page.getByLabel("Exception opening").fill("");
  await page.getByRole("button", { name: "Save exception" }).click();
  await expect(page.getByRole("alert")).toContainText("reservation");

  // A valid exception is saved and listed.
  await page.getByLabel("Exception date").fill("2027-03-22");
  await page.getByLabel("Exception opening").fill("09:00-12:00, 14:00-18:00");
  await page.getByRole("button", { name: "Save exception" }).click();
  await expect(page.getByRole("status")).toContainText("Exception saved");
  await page.getByRole("button", { name: "Show schedule" }).click();
  await expect(page.getByRole("cell", { name: "2027-03-22" })).toBeVisible();

  // Reschedule an active reservation.
  await page.getByLabel("Reservations date").fill("2027-03-15");
  await page.getByRole("button", { name: "Show reservations" }).click();
  await page.getByRole("button", { name: "Reschedule Weekly sync" }).click();
  await page.getByLabel("New start time").fill("15:00");
  await page.getByLabel("New end time").fill("16:00");
  await page.getByRole("button", { name: "Confirm reschedule" }).click();
  await expect(page.getByRole("status")).toContainText("Rescheduled");
  await expect(page.getByRole("row", { name: /Weekly sync/ })).toContainText(
    "15:00",
  );

  // A refused reschedule shows the server message.
  await page.getByRole("button", { name: "Reschedule Design review" }).click();
  await page.getByLabel("New end time").fill("23:00");
  await page.getByRole("button", { name: "Confirm reschedule" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
});
