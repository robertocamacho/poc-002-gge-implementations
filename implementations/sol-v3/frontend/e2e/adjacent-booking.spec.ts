import { expect, test } from "@playwright/test";

test("book the seeded gap between Weekly sync and Design review", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Date", { exact: true }).fill("2027-03-15");
  await page.getByLabel("Start time", { exact: true }).fill("10:00");
  await page.getByLabel("End time", { exact: true }).fill("10:30");
  await page.getByLabel("Attendees", { exact: true }).fill("4");
  await page.getByRole("button", { name: "Find rooms", exact: true }).click();
  await page.getByRole("button", { name: "Book Andes", exact: true }).click();
  await page.getByLabel("Title", { exact: true }).fill("Client call");
  await page
    .getByRole("button", { name: "Confirm booking", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Booked" }),
  ).toBeVisible();
  await page.reload();
  await page.getByLabel("Reservations date").fill("2027-03-15");
  await page.getByRole("button", { name: "Show reservations" }).click();
  const row = page.getByRole("row").filter({ hasText: "Client call" });
  await expect(row).toContainText("10:00");
  await expect(row).toContainText("10:30");
  await expect(row).toContainText("active");
  await expect(
    page.getByRole("cell", { name: "Weekly sync", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("cell", { name: "Design review", exact: true }),
  ).toBeVisible();
});
