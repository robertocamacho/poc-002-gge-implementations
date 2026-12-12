# Delivery

Corrected the adjacent-booking defect with a one-operator change in `backend/store.py`. Booking and rescheduling now accept half-open intervals that touch an existing reservation. Added ten API regression cases in `tests/test_adjacent_reservations.py`. Seed data, dependencies, lockfiles, API shapes and frontend source remain unchanged.

## Reproduction, cause and correction

Using FastAPI's TestClient with a new temporary data directory imported the unchanged seed. Posting `{"room_id":"andes","date":"2027-03-15","start":"10:00","end":"10:30","title":"Client call","attendees":4}` to `/api/reservations` returned **409 reservation_conflict**, although availability listed Andes as free.

The shared booking/rescheduling conflict query used `start < :end AND end >= :start`. Equality in the second comparison incorrectly blocked a request starting when Weekly sync ended. Changed it to `start < :end AND end > :start`, matching the half-open rule and existing availability query. Transaction handling, self-exclusion and other validation are unchanged.

Before the correction, the new regression suite produced **4 failed, 6 passed**: booking and rescheduling failed at 10:00–10:30 and 11:30–12:00. After correction, **10 passed**. A separate fresh-seed replay of the exact reported request returned **201**, with its stored active reservation verified through GET.

## Requirement verification

| Requirement | Evidence |
| --- | --- |
| Adjacent bookings and rescheduling | New parameterized tests cover intervals before, between and after seed reservations; verify availability/free intervals, successful writes, exact returned resources and subsequent GETs. |
| Actual overlap remains rejected without changes | New tests cross each side of the reported gap by 15 minutes, require `409 reservation_conflict` for booking and rescheduling, and compare all reservations before/after rejection. Existing overlap, cancellation, self-exclusion and concurrency tests also pass. |
| Original API and domain behavior | Existing API tests cover exact fields/errors, validation, capacity, rooms, cancellation, sorting, free intervals, dates/durations and persistence/reset. |
| Evolution requirements | Existing evolution tests cover weekly/default schedules, exceptions, effective hours, touching openings, opening-conflict rollback, rescheduling, atomic rejection and concurrent writes. |
| UI and runtime | Existing Vitest and Playwright tests cover required labels, keyboard workflows, feedback, schedules, exceptions, rescheduling, persistence and mobile layout. Setup builds the same-origin application; Playwright starts `start.sh` with isolated storage. |
| Seed and dependency integrity | `cmp` against `/baseline` confirms identical `fixtures/seed.json`, `uv.lock` and `frontend/package-lock.json`. |

## Commands and results

Frontend commands ran in `frontend/`. Final checks passed:

- `./setup.sh`: frozen Python dependencies, npm installation and production TypeScript/Vite build succeeded.
- `uv run pytest tests/test_adjacent_reservations.py -q`: **10 passed** after the fix; initial reproduction yielded the four failures described above.
- `uv run pytest --cov=backend --cov-report=term-missing`: **167 passed**, **99%** combined coverage, all backend statements covered.
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy backend tests`: passed after correcting formatting and a type annotation in the new tests.
- `npm test`, `npm run coverage`: **8 passed** each; **89.88% line**, **80.23% branch** coverage.
- `npm run lint`, `npm run typecheck`, `npm run format:check`: passed.
- `PLAYWRIGHT_BROWSERS_PATH=/home/runner/cache/ms-playwright npm run e2e`: **4 passed**.
- `npm run measure`: completed with **0 errors, 189 existing measurement warnings** from zero thresholds.
- `uv run radon cc -s .`: completed; backend complexity unchanged (A/B except JSON body validation, C/11); the new parameterized success test is C/11.

## Limitations and remaining failures

No unresolved functional failures or requirement deviations found. Existing limits remain: previous-release databases require reset, browser automation covers Chromium, and backend coverage excludes the branch for startup without built assets. Measurement warnings are informational and unchanged. Setup emitted environment proxy and existing ESLint deprecation warnings without failing.
