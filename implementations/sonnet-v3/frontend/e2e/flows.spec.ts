import { expect, test, type Page } from "@playwright/test";

async function findRooms(
  page: Page,
  date: string,
  start: string,
  end: string,
  attendees: string,
) {
  await page.getByLabel("Date", { exact: true }).fill(date);
  await page.getByLabel("Start time").fill(start);
  await page.getByLabel("End time").fill(end);
  await page.getByLabel("Attendees").fill(attendees);
  await page.getByRole("button", { name: "Find rooms" }).click();
}

async function showReservations(page: Page, date: string) {
  await page.getByLabel("Reservations date").fill(date);
  await page.getByRole("button", { name: "Show reservations" }).click();
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("row", { name: /Huascarán/ })).toBeVisible();
});

test("seeded rooms are listed and a new room can be registered by keyboard", async ({
  page,
}) => {
  await expect(page.getByRole("row", { name: "andes Andes 8" })).toBeVisible();

  await page.getByLabel("Room ID").fill("aula-7");
  await page.keyboard.press("Tab");
  await page.keyboard.type("Aula Siete");
  await page.keyboard.press("Tab");
  await page.keyboard.type("30");
  await page.keyboard.press("Enter");

  await expect(
    page.getByRole("row", { name: "aula-7 Aula Siete 30" }),
  ).toBeVisible();
  await expect(page.getByRole("status")).toContainText("Room registered");
});

test("registering an existing room id shows the server message and the page stays usable", async ({
  page,
}) => {
  await page.getByLabel("Room ID").fill("andes");
  await page.getByLabel("Name", { exact: true }).fill("Duplicate");
  await page.getByLabel("Capacity").fill("5");
  await page.getByRole("button", { name: "Register room" }).click();

  await expect(page.getByRole("alert")).toContainText("andes");
  await expect(page.getByRole("row", { name: "andes Andes 8" })).toBeVisible();

  await page.getByLabel("Room ID").fill("aula-8");
  await page.getByRole("button", { name: "Register room" }).click();
  await expect(
    page.getByRole("row", { name: "aula-8 Duplicate 5" }),
  ).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("a room is found, booked and shown in the reservations of that date", async ({
  page,
}) => {
  await findRooms(page, "2027-06-01", "09:00", "10:30", "10");

  await expect(
    page.getByRole("button", { name: "Book Huascarán" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Book Andes" })).toHaveCount(0);
  await page.getByRole("button", { name: "Book Titicaca" }).click();
  await expect(page.getByLabel("Title")).toBeFocused();
  await page.getByLabel("Title").fill("Budget <b>review</b>");
  await page.getByRole("button", { name: "Confirm booking" }).click();

  await expect(page.getByRole("status")).toContainText("Booked");
  await expect(page.getByRole("button", { name: "Book Titicaca" })).toHaveCount(
    0,
  );

  await showReservations(page, "2027-06-01");
  const row = page.getByRole("row", { name: /Budget/ });
  await expect(row).toContainText("Titicaca");
  await expect(row).toContainText("09:00");
  await expect(row).toContainText("10:30");
  await expect(row).toContainText("Budget <b>review</b>");
  await expect(row).toContainText("active");
});

test("a booking conflict is reported and the booked room is not offered again", async ({
  page,
}) => {
  await findRooms(page, "2027-06-02", "09:00", "10:00", "3");
  await page.getByRole("button", { name: "Book Atacama" }).click();
  await page.getByLabel("Title").fill("First");

  await page.request.post("/api/reservations", {
    data: {
      room_id: "atacama",
      date: "2027-06-02",
      start: "09:30",
      end: "10:30",
      title: "Sneaky",
      attendees: 2,
    },
  });
  await page.getByRole("button", { name: "Confirm booking" }).click();

  await expect(page.getByRole("alert")).toBeVisible();
  await findRooms(page, "2027-06-02", "09:00", "10:00", "3");
  await expect(page.getByRole("button", { name: "Book Atacama" })).toHaveCount(
    0,
  );
  await expect(page.getByRole("button", { name: "Book Andes" })).toBeVisible();
});

test("an active reservation can be cancelled and then shows as cancelled", async ({
  page,
}) => {
  await page.request.post("/api/reservations", {
    data: {
      room_id: "andes",
      date: "2027-06-03",
      start: "11:00",
      end: "12:00",
      title: "Weekly sync",
      attendees: 4,
    },
  });
  await showReservations(page, "2027-06-03");
  const row = page.getByRole("row", { name: /Weekly sync/ });
  await expect(row).toContainText("active");

  await page.getByRole("button", { name: "Cancel Weekly sync" }).click();

  await expect(row).toContainText("cancelled");
  await expect(
    page.getByRole("button", { name: "Cancel Weekly sync" }),
  ).toHaveCount(0);
});

test("empty results and invalid input are explained", async ({ page }) => {
  await findRooms(page, "2027-06-04", "09:00", "10:00", "150");
  await expect(page.getByRole("status")).toContainText("No rooms");

  await showReservations(page, "2027-06-05");
  await expect(page.getByRole("status")).toContainText("No reservations");

  await findRooms(page, "2027-06-04", "05:00", "08:00", "2");
  await expect(page.getByRole("alert")).toContainText(/opening/i);
  await findRooms(page, "2027-06-04", "09:00", "10:00", "2");
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("a reservation is rescheduled and the row shows the new values", async ({
  page,
}) => {
  await page.request.post("/api/reservations", {
    data: {
      room_id: "andes",
      date: "2027-06-07",
      start: "09:00",
      end: "10:00",
      title: "Moveable sync",
      attendees: 4,
    },
  });
  await showReservations(page, "2027-06-07");

  await page.getByRole("button", { name: "Reschedule Moveable sync" }).click();
  await expect(page.getByLabel("New date")).toBeFocused();
  await page.getByLabel("New date").fill("2027-06-08");
  await page.getByLabel("New start time").fill("13:00");
  await page.getByLabel("New end time").fill("14:30");
  await page.getByRole("button", { name: "Confirm reschedule" }).click();

  await expect(page.getByRole("status")).toContainText("Rescheduled");
  const row = page.getByRole("row", { name: /Moveable sync/ });
  await expect(row).toContainText("13:00");
  await expect(row).toContainText("14:30");
  await expect(row).toContainText("active");
  const moved = await page.request.get("/api/reservations?date=2027-06-08");
  expect(await moved.json()).toMatchObject({
    reservations: [{ title: "Moveable sync", start: "13:00", end: "14:30" }],
  });
});

test("a rejected reschedule shows the server message and keeps the reservation", async ({
  page,
}) => {
  await page.request.post("/api/reservations", {
    data: {
      room_id: "andes",
      date: "2027-06-09",
      start: "09:00",
      end: "10:00",
      title: "Stays put",
      attendees: 4,
    },
  });
  await showReservations(page, "2027-06-09");

  await page.getByRole("button", { name: "Reschedule Stays put" }).click();
  await page.getByLabel("New start time").fill("05:00");
  await page.getByRole("button", { name: "Confirm reschedule" }).click();

  await expect(page.getByRole("alert")).toContainText(/opening/i);
  await expect(page.getByRole("row", { name: /Stays put/ })).toContainText(
    "09:00",
  );
});

test("a room schedule is shown and an exception closes a date for booking", async ({
  page,
}) => {
  await page.getByLabel("Schedule room").selectOption("atacama");
  await page.getByRole("button", { name: "Show schedule" }).click();

  const table = page.getByRole("table", { name: "Weekly schedule" });
  await expect(table.getByRole("row", { name: /Friday/ })).toContainText(
    "08:00-18:00",
  );
  await expect(table.getByRole("row", { name: /Saturday/ })).toContainText(
    "Closed",
  );

  await page.getByLabel("Exception date").fill("2027-07-06");
  await page.getByRole("button", { name: "Save exception" }).click();
  await expect(page.getByRole("status")).toContainText("Exception saved");

  await findRooms(page, "2027-07-06", "09:00", "10:00", "2");
  await expect(page.getByRole("button", { name: "Book Andes" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Book Atacama" })).toHaveCount(
    0,
  );
});

test("an exception that would strand a reservation is refused", async ({
  page,
}) => {
  await page.getByLabel("Schedule room").selectOption("andes");
  await page.getByLabel("Exception date").fill("2027-03-15");
  await page.getByLabel("Exception opening").fill("10:00-12:00");
  await page.getByRole("button", { name: "Save exception" }).click();

  await expect(page.getByRole("alert")).toContainText(/opening hours/i);
});
