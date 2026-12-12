import { expect, test } from "@playwright/test";

test("room schedule and calendar exceptions control availability", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await page.getByLabel("Schedule room").selectOption("atacama");
  await page.getByRole("button", { name: "Show schedule" }).click();
  await expect(
    page.getByRole("row").filter({ hasText: "Monday" }),
  ).toContainText("08:00–18:00");
  await expect(
    page.getByRole("row").filter({ hasText: "Sunday" }),
  ).toContainText("Closed");
  await page.getByLabel("Exception date").fill("2027-05-01");
  await page.getByLabel("Exception opening").fill("06:00-08:00, 08:00-10:00");
  await page.getByRole("button", { name: "Save exception" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Exception saved" }),
  ).toBeVisible();
  await page.getByLabel("Date", { exact: true }).fill("2027-05-01");
  await page.getByLabel("Start time", { exact: true }).fill("07:00");
  await page.getByLabel("End time", { exact: true }).fill("09:00");
  await page.getByRole("button", { name: "Find rooms", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Book Atacama", exact: true }),
  ).toBeVisible();
  await page.getByLabel("Exception opening").fill("");
  await page.getByRole("button", { name: "Save exception" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Exception saved" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Find rooms", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Book Atacama", exact: true }),
  ).toHaveCount(0);
  await expect(
    (
      await request.get("/api/rooms/atacama/free-intervals?date=2027-05-01")
    ).json(),
  ).resolves.toEqual({ room_id: "atacama", date: "2027-05-01", intervals: [] });
  await page.getByLabel("Exception date").fill("2027-03-15");
  await page.getByRole("button", { name: "Save exception" }).click();
  await expect(page.getByRole("alert")).toHaveText(
    "Opening changes would exclude an active reservation.",
  );
});

test("reschedule keeps failed changes intact and persists successful changes", async ({
  page,
  request,
}) => {
  await request.post("/api/reservations", {
    data: {
      room_id: "andes",
      date: "2027-06-01",
      start: "09:00",
      end: "10:00",
      title: "Evolving plans",
      attendees: 4,
    },
  });
  await request.post("/api/reservations", {
    data: {
      room_id: "andes",
      date: "2027-06-01",
      start: "10:00",
      end: "11:00",
      title: "Other plans",
      attendees: 4,
    },
  });
  await page.goto("/");
  await page.getByLabel("Reservations date").fill("2027-06-01");
  await page.getByRole("button", { name: "Show reservations" }).click();
  await page
    .getByRole("button", { name: "Reschedule Evolving plans", exact: true })
    .click();
  await page.getByLabel("New start time").fill("10:00");
  await page.getByLabel("New end time").fill("11:00");
  await page.getByRole("button", { name: "Confirm reschedule" }).click();
  await expect(page.getByRole("alert")).toHaveText(
    "This room is already booked for that time.",
  );
  const row = page.getByRole("row").filter({ hasText: "Evolving plans" });
  await expect(row).toContainText("09:00");
  await page.getByLabel("New date").fill("2027-06-02");
  await page.getByLabel("New start time").fill("11:00");
  await page.getByLabel("New end time").fill("12:00");
  await page.getByRole("button", { name: "Confirm reschedule" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Rescheduled" }),
  ).toBeVisible();
  await expect(row).toContainText("2027-06-02");
  await expect(row).toContainText("11:00");
  await page.reload();
  await page.getByLabel("Reservations date").fill("2027-06-02");
  await page.getByRole("button", { name: "Show reservations" }).click();
  await expect(row).toContainText("12:00");
  await page
    .getByRole("button", { name: "Cancel Evolving plans", exact: true })
    .click();
  await expect(row).toContainText("cancelled");
  await expect(
    row.getByRole("button", { name: "Reschedule Evolving plans", exact: true }),
  ).toHaveCount(0);
});
