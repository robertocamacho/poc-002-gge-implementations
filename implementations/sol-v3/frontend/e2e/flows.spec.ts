import { test, expect } from "@playwright/test";

test("register a room using the keyboard", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("cell", { name: "Huascarán", exact: true }),
  ).toBeVisible();
  await page.getByLabel("Room ID", { exact: true }).focus();
  await page.keyboard.type("pacific");
  await page.keyboard.press("Tab");
  await page.keyboard.type("Pacific");
  await page.keyboard.press("Tab");
  await page.keyboard.type("16");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("row").filter({ hasText: "pacific" }),
  ).toContainText("16");
  await page.reload();
  await expect(
    page.getByRole("cell", { name: "Pacific", exact: true }),
  ).toBeVisible();
});

test("find, book, view and cancel a room", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Date", { exact: true }).fill("2027-04-01");
  await page.getByLabel("Start time", { exact: true }).fill("10:00");
  await page.getByLabel("End time", { exact: true }).fill("11:00");
  await page.getByLabel("Attendees", { exact: true }).fill("6");
  await page.getByRole("button", { name: "Find rooms", exact: true }).click();
  await page.getByRole("button", { name: "Book Andes", exact: true }).click();
  await page.getByLabel("Title", { exact: true }).fill("<b>Team planning</b>");
  await page
    .getByRole("button", { name: "Confirm booking", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Booked" }),
  ).toBeVisible();
  await page.getByLabel("Reservations date").fill("2027-04-01");
  await page.getByRole("button", { name: "Show reservations" }).click();
  const row = page.getByRole("row").filter({ hasText: "<b>Team planning</b>" });
  await expect(row).toContainText("active");
  await expect(row.locator("b")).toHaveCount(0);
  await page
    .getByRole("button", { name: "Cancel <b>Team planning</b>", exact: true })
    .click();
  await expect(row).toContainText("cancelled");
  await expect(row.getByRole("button")).toHaveCount(0);
  await page.reload();
  await page.getByLabel("Reservations date").fill("2027-04-01");
  await page.getByRole("button", { name: "Show reservations" }).click();
  await expect(
    page.getByRole("row").filter({ hasText: "<b>Team planning</b>" }),
  ).toContainText("cancelled");
});

test("API errors leave the page usable and empty states are announced", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Room ID", { exact: true }).fill("andes");
  await page.getByLabel("Name", { exact: true }).fill("Duplicate");
  await page.getByLabel("Capacity", { exact: true }).fill("8");
  await page.getByRole("button", { name: "Register room" }).click();
  await expect(page.getByRole("alert")).toHaveText(
    "Room ID is already registered.",
  );
  await page.getByLabel("Room ID", { exact: true }).fill("recovered");
  await page.getByRole("button", { name: "Register room" }).click();
  await expect(
    page.getByRole("cell", { name: "recovered", exact: true }),
  ).toBeVisible();
  await page.getByLabel("Attendees", { exact: true }).fill("201");
  await page.getByRole("button", { name: "Find rooms", exact: true }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "No rooms" }),
  ).toBeVisible();
  await page.getByLabel("Reservations date").fill("2099-12-31");
  await page.getByRole("button", { name: "Show reservations" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "No reservations" }),
  ).toBeVisible();
  await page.screenshot({
    path: "/tmp/meeting-rooms-mobile.png",
    fullPage: true,
  });
});

test("a stale availability result reports a conflict and can be searched again", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await page.getByLabel("Date", { exact: true }).fill("2027-04-02");
  await page.getByRole("button", { name: "Find rooms", exact: true }).click();
  await page.getByRole("button", { name: "Book Andes", exact: true }).click();
  await request.post("/api/reservations", {
    data: {
      room_id: "andes",
      date: "2027-04-02",
      start: "09:00",
      end: "10:00",
      title: "Concurrent colleague",
      attendees: 1,
    },
  });
  await page.getByLabel("Title", { exact: true }).fill("My meeting");
  await page
    .getByRole("button", { name: "Confirm booking", exact: true })
    .click();
  await expect(page.getByRole("alert")).toHaveText(
    "This room is already booked for that time.",
  );
  await page.getByRole("button", { name: "Find rooms", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Book Andes", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Book Titicaca", exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: "/tmp/meeting-rooms-desktop.png",
    fullPage: true,
  });
});

test("mobile layout keeps the page within the viewport", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(
    page.getByRole("cell", { name: "Andes", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Show reservations" }).click();
  await expect(
    page.getByRole("cell", { name: "Weekly sync", exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "/tmp/meeting-rooms-mobile.png",
    fullPage: true,
  });
});
