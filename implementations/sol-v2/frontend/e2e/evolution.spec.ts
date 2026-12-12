import { expect, test } from "@playwright/test";

test("schedules, exception conflicts, keyboard rescheduling and persistence", async ({
  page,
  request,
}) => {
  expect(
    (
      await request.post("/api/rooms", {
        data: { id: "evolution-room", name: "Evolution room", capacity: 8 },
      })
    ).status(),
  ).toBe(201);
  expect(
    (
      await request.post("/api/reservations", {
        data: {
          room_id: "evolution-room",
          date: "2027-03-22",
          start: "09:00",
          end: "10:00",
          title: "Evolution planning",
          attendees: 4,
        },
      })
    ).status(),
  ).toBe(201);
  await page.goto("/");
  await page.getByLabel("Schedule room").selectOption("atacama");
  await page.getByRole("button", { name: "Show schedule" }).click();
  const weekly = page.getByRole("table", { name: "Weekly schedule" });
  await expect(weekly.getByRole("row")).toHaveCount(8);
  await expect(
    weekly.getByRole("row").filter({ hasText: "saturday" }),
  ).toContainText("Closed");
  await expect(
    weekly.getByRole("row").filter({ hasText: "monday" }),
  ).toContainText("08:00–18:00");
  await page.getByLabel("Schedule room").selectOption("evolution-room");
  await expect(weekly).toHaveCount(0);
  await page.getByLabel("Exception date").fill("2027-03-22");
  await page.getByRole("button", { name: "Save exception" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "exclude an active reservation",
  );
  await page.getByLabel("Exception opening").fill("09:00-12:00, 14:00-18:00");
  await page.getByRole("button", { name: "Save exception" }).click();
  await expect(page.getByRole("status")).toContainText("Saved exception");
  await page.getByLabel("Reservations date").fill("2027-03-22");
  await page.getByRole("button", { name: "Show reservations" }).click();
  await page
    .getByRole("button", { name: "Reschedule Evolution planning" })
    .focus();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("New date")).toBeFocused();
  await page.getByLabel("New start time").fill("12:00");
  await page.getByLabel("New end time").fill("13:00");
  await page.getByRole("button", { name: "Confirm reschedule" }).click();
  await expect(page.getByRole("alert")).toContainText("closed");
  await expect(
    page.getByRole("row").filter({ hasText: "Evolution planning" }),
  ).toContainText("09:00");
  await page.getByLabel("New date").fill("2027-03-23");
  await page.getByRole("button", { name: "Confirm reschedule" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toContainText("Rescheduled");
  await expect(
    page.getByRole("row").filter({ hasText: "Evolution planning" }),
  ).toContainText("2027-03-23");
  await expect(
    page.getByRole("row").filter({ hasText: "Evolution planning" }),
  ).toContainText("12:00");
  await page.getByLabel("Exception opening").fill("");
  await page.getByRole("button", { name: "Save exception" }).click();
  await expect(page.getByRole("status")).toContainText("Saved exception");
  await expect(
    page.getByRole("table", { name: "Calendar exceptions" }),
  ).toContainText("Closed");
  await page.reload();
  await page.getByLabel("Reservations date").fill("2027-03-23");
  await page.getByRole("button", { name: "Show reservations" }).click();
  await expect(
    page.getByRole("row").filter({ hasText: "Evolution planning" }),
  ).toContainText("12:00");
  await page.getByLabel("Schedule room").selectOption("evolution-room");
  await page.getByRole("button", { name: "Show schedule" }).click();
  await expect(
    page.getByRole("table", { name: "Calendar exceptions" }),
  ).toContainText("Closed");
  await page
    .getByRole("button", { name: "Remove exception 2027-03-22" })
    .click();
  await expect(page.getByRole("status")).toContainText("Removed exception");
});

test("search respects split hours, early opening and touching exceptions", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Date", { exact: true }).fill("2027-03-18");
  await page.getByLabel("Start time", { exact: true }).fill("11:45");
  await page.getByLabel("End time", { exact: true }).fill("13:15");
  await page.getByRole("button", { name: "Find rooms" }).click();
  await expect(page.getByRole("status")).toContainText("rooms available");
  await expect(page.getByRole("button", { name: "Book Titicaca" })).toHaveCount(
    0,
  );
  await page.getByLabel("Start time", { exact: true }).fill("07:00");
  await page.getByLabel("End time", { exact: true }).fill("08:00");
  await page.getByRole("button", { name: "Find rooms" }).click();
  await expect(
    page.getByRole("button", { name: "Book Titicaca" }),
  ).toBeVisible();
  await page.getByLabel("Date", { exact: true }).fill("2027-03-19");
  await page.getByLabel("Start time", { exact: true }).fill("11:00");
  await page.getByLabel("End time", { exact: true }).fill("14:00");
  await page.getByRole("button", { name: "Find rooms" }).click();
  await expect(
    page.getByRole("button", { name: "Book Titicaca" }),
  ).toBeVisible();
});
