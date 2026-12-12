"""Browser end-to-end tests: start the real application via start.sh and drive it with Playwright."""
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def base_url(tmp_path_factory):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, PORT=str(port), HOST="127.0.0.1",
               DATA_DIR=str(tmp_path_factory.mktemp("data")))
    proc = subprocess.Popen([str(ROOT / "start.sh")], env=env, cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(url + "/api/rooms", timeout=1).read()
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("server did not start")
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_full_flow(page: Page, base_url: str):
    page.goto(base_url)
    expect(page.get_by_role("cell", name="Huascarán", exact=True)).to_be_visible()

    # register a room
    page.get_by_label("Room ID").fill("sol-1")
    page.get_by_label("Name", exact=True).fill("Sol")
    page.get_by_label("Capacity").fill("6")
    page.get_by_role("button", name="Register room").click()
    expect(page.get_by_role("cell", name="Sol", exact=True)).to_be_visible()

    # duplicate -> alert
    page.get_by_label("Room ID").fill("sol-1")
    page.get_by_label("Name", exact=True).fill("Sol")
    page.get_by_label("Capacity").fill("6")
    page.get_by_role("button", name="Register room").click()
    expect(page.get_by_role("alert")).to_contain_text("already registered")

    # find + book
    page.get_by_label("Date", exact=True).fill("2027-03-15")
    page.get_by_label("Start time").fill("09:00")
    page.get_by_label("End time").fill("10:00")
    page.get_by_label("Attendees").fill("3")
    page.get_by_role("button", name="Find rooms").click()
    expect(page.get_by_role("button", name="Book Titicaca")).to_be_visible()
    expect(page.get_by_role("button", name="Book Andes")).to_have_count(0)
    page.get_by_role("button", name="Book Sol").click()
    page.get_by_label("Title").fill("Keyboard booking")
    page.get_by_role("button", name="Confirm booking").click()
    expect(page.get_by_role("status")).to_contain_text("Booked")

    # list + cancel
    page.get_by_label("Reservations date").fill("2027-03-15")
    page.get_by_role("button", name="Show reservations").click()
    row = page.get_by_role("row").filter(has_text="Keyboard booking")
    expect(row).to_contain_text("active")
    page.get_by_role("button", name="Cancel Keyboard booking").click()
    expect(row).to_contain_text("cancelled")
    expect(page.get_by_role("button", name="Cancel Keyboard booking")).to_have_count(0)

    # now the room is free again
    page.get_by_role("button", name="Find rooms").click()
    expect(page.get_by_role("button", name="Book Sol")).to_be_visible()

    # empty states and errors keep the page usable
    page.get_by_label("Reservations date").fill("2030-01-01")
    page.get_by_role("button", name="Show reservations").click()
    expect(page.get_by_role("status")).to_contain_text("No reservations")
    page.get_by_label("Reservations date").fill("garbage")
    page.get_by_role("button", name="Show reservations").click()
    expect(page.get_by_role("alert")).to_be_visible()
    page.get_by_label("Start time").fill("08:00")
    page.get_by_label("End time").fill("12:00")
    page.get_by_label("Attendees").fill("30")
    page.get_by_role("button", name="Find rooms").click()
    expect(page.get_by_role("status")).to_contain_text("No rooms")


def test_keyboard_only(page: Page, base_url: str):
    page.goto(base_url)
    page.get_by_label("Date", exact=True).focus()
    page.keyboard.type("2027-08-02")
    page.keyboard.press("Tab")
    page.keyboard.type("10:00")
    page.keyboard.press("Tab")
    page.keyboard.type("11:00")
    page.keyboard.press("Tab")
    page.keyboard.type("2")
    page.keyboard.press("Enter")
    book = page.get_by_role("button", name="Book Andes")
    expect(book).to_be_visible()
    book.focus()
    page.keyboard.press("Enter")
    expect(page.get_by_label("Title")).to_be_focused()
    page.keyboard.type("From keys")
    page.keyboard.press("Enter")
    expect(page.get_by_role("status")).to_contain_text("Booked")


def test_schedule_exception_and_reschedule(page: Page, base_url: str):
    page.goto(base_url)
    expect(page.get_by_role("cell", name="Huascarán", exact=True)).to_be_visible()

    # weekly schedule of a room with a configured schedule
    page.get_by_label("Schedule room").select_option("atacama")
    page.get_by_role("button", name="Show schedule").click()
    row = page.get_by_role("row").filter(has_text="Saturday")
    expect(row).to_contain_text("Closed")
    expect(page.get_by_role("row").filter(has_text="Monday")).to_contain_text("08:00-18:00")

    # exceptions: save, error, and effect on the schedule view
    page.get_by_label("Exception date").fill("2027-09-01")
    page.get_by_label("Exception opening").fill("09:00-12:00, 14:00-18:00")
    page.get_by_role("button", name="Save exception").click()
    expect(page.get_by_role("row").filter(has_text="2027-09-01")).to_contain_text("09:00-12:00, 14:00-18:00")
    page.get_by_label("Exception opening").fill("05:00-12:00")
    page.get_by_label("Exception date").fill("2027-09-02")
    page.get_by_role("button", name="Save exception").click()
    expect(page.get_by_role("alert")).to_be_visible()
    page.get_by_label("Exception opening").fill("")
    page.get_by_role("button", name="Save exception").click()
    expect(page.get_by_role("row").filter(has_text="2027-09-02")).to_contain_text("Closed")

    # reschedule
    page.get_by_label("Reservations date").fill("2027-03-15")
    page.get_by_role("button", name="Show reservations").click()
    expect(page.get_by_role("button", name="Reschedule Retrospective")).to_have_count(0)
    page.get_by_role("button", name="Reschedule Standup").click()
    page.get_by_label("New start time").fill("10:00")
    page.get_by_label("New end time").fill("10:30")
    page.get_by_role("button", name="Confirm reschedule").click()
    expect(page.get_by_role("status")).to_contain_text("Rescheduled")
    expect(page.get_by_role("row").filter(has_text="Standup")).to_contain_text("10:30")

    # rejected reschedule shows the server message and leaves the row alone
    page.get_by_role("button", name="Reschedule Standup").click()
    page.get_by_label("New date").fill("2027-03-20")
    page.get_by_role("button", name="Confirm reschedule").click()
    expect(page.get_by_role("alert")).to_be_visible()
    expect(page.get_by_role("row").filter(has_text="Standup")).to_contain_text("10:30")
