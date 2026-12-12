"""Real Chromium checks against the production build and the supplied start script."""

import os
import socket
import subprocess
import time
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright

from backend.app import ROOT


@pytest.fixture
def live_server(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {**os.environ, "HOST": "127.0.0.1", "PORT": str(port), "DATA_DIR": str(tmp_path / "data")}
    url = f"http://127.0.0.1:{port}"
    with (tmp_path / "server.log").open("w+") as log:
        process = subprocess.Popen([str(ROOT / "start.sh")], cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            for _ in range(150):
                if process.poll() is not None:
                    log.seek(0)
                    pytest.fail(f"Server exited: {log.read()}")
                try:
                    if httpx.get(f"{url}/api/rooms", timeout=.2, trust_env=False).status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(.05)
            else:
                pytest.fail("Server did not become ready.")
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


@pytest.fixture(scope="session")
def browser():
    # Use the environment's preinstalled browser without downloading anything.
    cache = Path("/home/runner/cache/ms-playwright")
    if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ and cache.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(cache)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def page(browser, live_server):
    context = browser.new_context(base_url=live_server, viewport={"width": 1440, "height": 1080})
    page = context.new_page()
    page.goto(live_server)
    expect(page.get_by_role("table", name="Registered rooms").get_by_role("row")).to_have_count(5)
    yield page
    context.close()


def activate(locator):
    locator.focus()
    locator.press("Enter")


def test_keyboard_registration(page):
    # Complete the whole form by typing and tabbing, without a pointer.
    page.get_by_label("Room ID", exact=True).focus()
    page.keyboard.type("pacifico")
    page.keyboard.press("Tab")
    page.keyboard.type("Pacifico")
    page.keyboard.press("Tab")
    page.keyboard.type("16")
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(page.get_by_role("status")).to_contain_text("Registered Pacifico")
    table = page.get_by_role("table", name="Registered rooms")
    expect(table.get_by_role("row", name="pacifico Pacifico 16 people")).to_be_visible()
    page.reload()
    expect(table.get_by_role("row", name="pacifico Pacifico 16 people")).to_be_visible()


def test_keyboard_find_book_and_cancel(page):
    activate(page.get_by_role("button", name="Find rooms", exact=True))
    table = page.get_by_role("table", name="Available rooms")
    expect(table.get_by_role("row")).to_have_count(4)
    activate(page.get_by_role("button", name="Book Andes", exact=True))
    expect(page.get_by_label("Title", exact=True)).to_be_focused()
    page.keyboard.type("Team planning")
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(page.get_by_role("status")).to_contain_text("Booked Andes")
    expect(page.get_by_role("button", name="Book Andes", exact=True)).to_have_count(0)
    activate(page.get_by_role("button", name="Show reservations", exact=True))
    reservations = page.get_by_role("table", name="Reservations on 2027-03-15")
    row = reservations.get_by_role("row").filter(has_text="Team planning")
    expect(row).to_contain_text("active")
    activate(row.get_by_role("button", name="Cancel Team planning", exact=True))
    expect(row).to_contain_text("cancelled")
    expect(row.get_by_role("button")).to_have_count(0)
    expect(page.get_by_role("button", name="Book Andes", exact=True)).to_be_visible()
    expect(page.get_by_role("alert")).to_have_count(0)
    page.reload()
    activate(page.get_by_role("button", name="Show reservations", exact=True))
    expect(page.get_by_role("row").filter(has_text="Team planning")).to_contain_text("cancelled")


def test_loading_empty_errors_and_recovery(page):
    pending = []
    page.route("**/api/availability?**", lambda route: pending.append(route))
    activate(page.get_by_role("button", name="Find rooms", exact=True))
    expect(page.get_by_role("status")).to_contain_text("Loading")
    expect(page.get_by_role("button", name="Find rooms", exact=True)).to_be_disabled()
    assert len(pending) == 1
    pending[0].continue_()
    expect(page.get_by_role("status")).to_contain_text("rooms available")
    page.unroute("**/api/availability?**")
    page.get_by_label("Attendees", exact=True).fill("201")
    activate(page.get_by_role("button", name="Find rooms", exact=True))
    expect(page.get_by_role("status")).to_contain_text("No rooms")
    page.get_by_label("Reservations date", exact=True).fill("2000-01-01")
    activate(page.get_by_role("button", name="Show reservations", exact=True))
    expect(page.get_by_role("status")).to_contain_text("No reservations")
    page.get_by_label("Room ID", exact=True).fill("andes")
    page.get_by_label("Name", exact=True).fill("Duplicate")
    page.get_by_label("Capacity", exact=True).fill("8")
    activate(page.get_by_role("button", name="Register room", exact=True))
    expect(page.get_by_role("alert")).to_contain_text("A room with this ID is already registered.")
    page.get_by_label("Room ID", exact=True).fill("new-room")
    activate(page.get_by_role("button", name="Register room", exact=True))
    expect(page.get_by_role("status")).to_contain_text("Registered Duplicate")
    expect(page.get_by_role("alert")).to_have_count(0)


def test_stale_search_conflict_and_recovery(page):
    activate(page.get_by_role("button", name="Find rooms", exact=True))
    activate(page.get_by_role("button", name="Book Andes", exact=True))
    # Another staff member reserves the slot after this page searched.
    occupied = page.request.post("/api/reservations", data={"room_id": "andes", "date": "2027-03-15", "start": "10:00", "end": "10:30", "title": "Other meeting", "attendees": 4})
    assert occupied.status == 201
    page.get_by_label("Title", exact=True).fill("My meeting")
    activate(page.get_by_role("button", name="Confirm booking", exact=True))
    expect(page.get_by_role("alert")).to_contain_text("This room is already booked during the requested interval.")
    expect(page.get_by_label("Title", exact=True)).to_have_value("My meeting")
    page.request.post(f'/api/reservations/{occupied.json()["id"]}/cancel')
    activate(page.get_by_role("button", name="Confirm booking", exact=True))
    expect(page.get_by_role("status")).to_contain_text("Booked")
    expect(page.get_by_role("alert")).to_have_count(0)


def test_mobile_layout(page, tmp_path):
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.get_by_role("heading", name="A room for every idea.")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    activate(page.get_by_role("button", name="Find rooms", exact=True))
    expect(page.get_by_role("button", name="Book Andes", exact=True)).to_be_visible()
    page.screenshot(path=str(tmp_path / "mobile.png"), full_page=True)


def test_schedule_exception_and_error_recovery(page):
    page.get_by_label('Schedule room', exact=True).select_option('atacama')
    activate(page.get_by_role('button', name='Show schedule', exact=True))
    schedule = page.get_by_role('table', name='Weekly opening hours')
    expect(schedule.get_by_role('row')).to_have_count(8)
    expect(schedule.get_by_role('row').filter(has_text='Monday')).to_contain_text('08:00–18:00')
    expect(schedule.get_by_role('row').filter(has_text='Saturday')).to_contain_text('Closed')
    page.get_by_label('Exception date', exact=True).fill('2027-03-18')
    page.get_by_label('Exception opening', exact=True).fill('09:00-12:00, 14:00-18:00')
    activate(page.get_by_role('button', name='Save exception', exact=True))
    expect(page.get_by_role('status')).to_contain_text('Saved exception')
    exceptions = page.get_by_role('table', name='Calendar exceptions')
    expect(exceptions.get_by_role('row').filter(has_text='2027-03-18')).to_contain_text('09:00–12:00, 14:00–18:00')
    page.get_by_label('Exception opening', exact=True).fill('12:00-09:00')
    activate(page.get_by_role('button', name='Save exception', exact=True))
    expect(page.get_by_role('alert')).to_contain_text('Opening times must use ordered 15-minute intervals.')
    page.get_by_label('Exception opening', exact=True).fill('')
    activate(page.get_by_role('button', name='Save exception', exact=True))
    expect(page.get_by_role('status')).to_contain_text('Saved exception')
    expect(page.get_by_role('alert')).to_have_count(0)
    expect(exceptions.get_by_role('row').filter(has_text='2027-03-18')).to_contain_text('Closed')
    # A conflicting closure reports the server's error and leaves the prior date intact.
    page.get_by_label('Exception date', exact=True).fill('2027-03-15')
    activate(page.get_by_role('button', name='Save exception', exact=True))
    expect(page.get_by_role('alert')).to_contain_text('The change would place an active reservation outside opening hours.')
    page.reload()
    page.get_by_label('Schedule room', exact=True).select_option('atacama')
    activate(page.get_by_role('button', name='Show schedule', exact=True))
    expect(page.get_by_role('table', name='Calendar exceptions').get_by_role('row').filter(has_text='2027-03-18')).to_contain_text('Closed')


def test_keyboard_reschedule_and_conflict_recovery(page):
    activate(page.get_by_role('button', name='Show reservations', exact=True))
    activate(page.get_by_role('button', name='Reschedule Weekly sync', exact=True))
    expect(page.get_by_label('New date', exact=True)).to_be_focused()
    page.get_by_label('New start time', exact=True).fill('10:30')
    page.get_by_label('New end time', exact=True).fill('11:30')
    activate(page.get_by_role('button', name='Confirm reschedule', exact=True))
    expect(page.get_by_role('alert')).to_contain_text('This room is already booked during the requested interval.')
    row = page.get_by_role('table', name='Reservations on 2027-03-15').get_by_role('row').filter(has_text='Weekly sync')
    expect(row).to_contain_text('09:00')
    page.get_by_label('New date', exact=True).fill('2027-03-16')
    page.get_by_label('New start time', exact=True).fill('08:00')
    page.get_by_label('New end time', exact=True).fill('09:00')
    activate(page.get_by_role('button', name='Confirm reschedule', exact=True))
    expect(page.get_by_role('status')).to_contain_text('Rescheduled Weekly sync')
    expect(page.get_by_role('alert')).to_have_count(0)
    expect(page.get_by_label('Reservations date', exact=True)).to_have_value('2027-03-16')
    row = page.get_by_role('table', name='Reservations on 2027-03-16').get_by_role('row').filter(has_text='Weekly sync')
    expect(row).to_contain_text('2027-03-16')
    expect(row).to_contain_text('08:00')
    expect(row).to_contain_text('09:00')
    page.reload()
    page.get_by_label('Reservations date', exact=True).fill('2027-03-16')
    activate(page.get_by_role('button', name='Show reservations', exact=True))
    expect(row).to_contain_text('08:00')
