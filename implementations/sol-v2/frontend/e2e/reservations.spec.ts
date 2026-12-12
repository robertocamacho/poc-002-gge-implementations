import { expect, test } from "@playwright/test";

test("keyboard registration, search, booking, cancellation and error recovery", async ({
  page,
}) => {
  await page.goto("/");
  await expect(
    page
      .getByRole("table", { name: "Registered rooms" })
      .getByRole("row")
      .filter({ hasText: "Andes" }),
  ).toHaveCount(1);
  await page.getByLabel("Room ID", { exact: true }).focus();
  await page.keyboard.type("pacifico");
  await page.keyboard.press("Tab");
  await page.keyboard.type("Pacífico");
  await page.keyboard.press("Tab");
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.type("6");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toContainText("Registered Pacífico");
  await expect(
    page.getByRole("table", { name: "Registered rooms" }).getByText("Pacífico"),
  ).toBeVisible();
  await page.getByRole("button", { name: "Find rooms" }).focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("button", { name: "Book Pacífico" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Book Pacífico" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Title", { exact: true })).toBeFocused();
  await page.keyboard.type("Project kickoff");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toContainText("Booked");
  await page.getByRole("button", { name: "Show reservations" }).focus();
  await page.keyboard.press("Enter");
  const row = page.getByRole("row").filter({ hasText: "Project kickoff" });
  await expect(row).toContainText("active");
  await row.getByRole("button", { name: "Cancel Project kickoff" }).focus();
  await page.keyboard.press("Enter");
  await expect(row).toContainText("cancelled");
  await page.reload();
  await page.getByRole("button", { name: "Show reservations" }).click();
  await expect(
    page.getByRole("row").filter({ hasText: "Project kickoff" }),
  ).toContainText("cancelled");
  await page.getByLabel("Room ID", { exact: true }).fill("pacifico");
  await page.getByLabel("Name", { exact: true }).fill("Duplicate");
  await page.getByRole("button", { name: "Register room" }).click();
  await expect(page.getByRole("alert")).toContainText("already registered");
  await page.getByLabel("Attendees", { exact: true }).fill("201");
  await page.getByRole("button", { name: "Find rooms" }).click();
  await expect(page.getByRole("status")).toContainText("No rooms");
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.getByLabel("Reservations date").fill("2027-04-01");
  await page.getByRole("button", { name: "Show reservations" }).click();
  await expect(page.getByRole("status")).toContainText("No reservations");
});

test("mobile layout is usable without horizontal page overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Find a room" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Show reservations" }).click();
  await expect(
    page.getByRole("button", { name: "Cancel Weekly sync" }),
  ).toBeAttached();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});
