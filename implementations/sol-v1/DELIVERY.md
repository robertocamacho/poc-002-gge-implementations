# Delivery

Corrected adjacent reservation rejection in the existing FastAPI/React application.

## Reproduction and cause

Before changing the backend, a FastAPI TestClient using a fresh temporary data directory (initialized from the supplied seed) sent:

```http
POST /api/reservations
Content-Type: application/json

{"room_id":"andes","date":"2027-03-15","start":"10:00","end":"10:30","title":"Client call","attendees":4}
```

Result: **409**, `reservation_conflict`, field `null`. The identical interval's availability response included Andes. The existing `test_booking_boundaries_capacity_and_cancel` also failed because it received 409 instead of 201.

The shared creation/rescheduling check in `backend/app.py::check_booking` used `start < requested_end AND end >= requested_start`. Thus Weekly sync's end of 10:00 incorrectly blocked a booking starting at 10:00. The availability query already used the correct half-open comparison.

## Correction and regression protection

Changed only the erroneous comparison to `end > requested_start`, with a comment explaining the strict boundaries. Both creation and rescheduling now use the required half-open overlap rule. Existing transaction, capacity, opening-hours, cancellation and self-exclusion behavior is preserved. No frontend, dependency, schema or seed changes were needed.

`tests/test_booking_adjacency.py` adds 10 cases covering POST and PATCH: adjacency before an existing reservation, the reported gap touching both neighbors, adjacency after an existing reservation, and genuine overlaps on either side. Assertions cover availability consistency, exact returned fields, stored results, unchanged neighboring reservations, free intervals, preserved rescheduling identity, and unchanged records after rejection. The reported POST returns **201**; the corresponding PATCH returns **200**.

Before the correction, these new checks produced **4 failures and 6 passes**, exposing both affected write paths. After correction, all **10 pass**.

## Requirement verification

| Requirement | Verification |
| --- | --- |
| Reproduce, identify and fix the reported defect | Fresh-seed reproduction above; failing existing and new checks before correction; passing regression checks afterward. |
| Half-open intervals; genuine overlap rejection | New adjacency matrix plus existing overlap and concurrent-booking tests. |
| Initial API contracts, validation, capacity, cancellation, free intervals | Existing `tests/test_api.py` passes unchanged. |
| Weekly schedules, exceptions, effective opening hours, atomic changes and rescheduling | Existing `tests/test_evolution.py` passes unchanged. |
| Required browser forms, keyboard interaction, feedback and recovery | All 7 existing Chromium tests in `tests/test_browser.py` pass against the production build and `start.sh`. |
| SQLite persistence, reset, read-only operations and atomic writes | Existing API/evolution persistence, reset, byte-preservation and concurrency checks pass. |
| Offline setup, production build and runtime | `setup.sh` succeeds offline; TypeScript/Vite build succeeds; browser tests start FastAPI with isolated `DATA_DIR` through `start.sh`. |
| Seed unchanged | Byte comparison with `/baseline/fixtures/seed.json` succeeds; SHA-256: `4d2325ee967053134427a46fd09367dd1a42a554d98a2997fa805e036a2814f0`. |

## Commands and results

- `./setup.sh` — passed; dependencies installed from local caches and production UI built.
- `.venv/bin/python -m pytest tests/test_api.py::test_booking_boundaries_capacity_and_cancel -q` — before correction: 1 failure, reproducing the defect.
- `.venv/bin/python -m pytest tests/test_booking_adjacency.py -q` — before correction: 4 failed, 6 passed; after correction: 10 passed.
- `npm run build` — passed, including TypeScript checking and Vite production bundling.
- `npm test` — **122 passed** in 7.08 seconds, including all API, evolution, regression and browser tests.
- `cmp fixtures/seed.json /baseline/fixtures/seed.json` — passed.

## Remaining limitations

No unresolved failures or requirement deviations identified. TestClient emits an existing Starlette deprecation warning about its HTTPX integration; npm emits an environment proxy-agent experimental warning. Both are non-failing. Browser tests require the preinstalled Chromium described in README.md. The existing documented reset requirement for data directories from the previous seed remains unchanged.
