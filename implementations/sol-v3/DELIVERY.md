# Delivery — adjacent booking correction

Fixed the reported rejection of Andes bookings adjacent to an existing reservation. The production change is one SQL comparison in [Store](app/store.py); seed data, dependencies, exchange contracts and other product behavior are unchanged.

## Diagnosis and before/after evidence

Before changing application code, the existing `test_half_open_endpoints_and_cancelled_time_can_be_booked` failed: expected 201, received 409. New tests reproduced the exact reported request (`andes`, `2027-03-15`, `10:00`–`10:30`, `Client call`, 4 attendees) returning `reservation_conflict`, and reproduced the same problem when rescheduling into that gap. Each failing check was rerun once and failed consistently.

Cause: `_validate_booking` used `start < :end AND end >= :start`, so Weekly sync's end of 10:00 incorrectly conflicted with the requested start of 10:00. Availability already used the correct half-open predicate. Changing `end >= :start` to `end > :start` makes creation and rescheduling agree with availability and `[start,end)` semantics. The existing transaction, active-status, room/date and self-exclusion filters remain intact.

After the fix, the exact request returns 201 with the correct persisted reservation; rescheduling into that gap returns 200. Genuine overlaps still return 409 and leave database bytes unchanged. The focused T1 command `uv run pytest -q tests/test_adjacent_booking.py tests/test_api.py tests/test_evolution.py` passed all 28 cases; T2 results follow.

## Requirement evidence

| Requirement | Verified evidence |
| --- | --- |
| Reported booking succeeds between both neighbors; correct fields, availability/free-time agreement and restart persistence | [Regression tests](tests/test_adjacent_booking.py), `test_reported_client_call_fills_seed_gap_and_survives_restart` |
| Half-open boundaries on either side; partial overlap, identical, containing and contained intervals still rejected without writes | [Regression tests](tests/test_adjacent_booking.py), endpoint partitions and overlap partitions |
| Shared rescheduling behavior; identity preserved, repeated patch succeeds, overlap rejected atomically | [Regression tests](tests/test_adjacent_booking.py), rescheduling scenario; [evolution tests](tests/test_evolution.py) |
| Actual find/book/view UI flow for the reported seeded gap | [New Playwright regression](frontend/e2e/adjacent-booking.spec.ts), successful booking and reload |
| Retained domain rules, exact APIs, validation, cancellation, durability, duplicate/concurrent protections and safe errors | [API](tests/test_api.py), [domain](tests/test_domain.py), [validation](tests/test_validation.py), [persistence](tests/test_persistence.py), [security](tests/test_security.py) suites |
| Retained weekly schedules, exceptions, effective openings and concurrent evolution operations | [Evolution API](tests/test_evolution.py), [validation](tests/test_evolution_validation.py), [opening](tests/test_opening.py), [persistence](tests/test_evolution_persistence.py) suites |
| Retained UI behavior, English resources, contract integration, local runtime and build | Existing component tests and both existing [browser suites](frontend/e2e); `bash setup.sh`; [README](README.md) |
| Seed remains unchanged | `cmp fixtures/seed.json /baseline/fixtures/seed.json` passed |

T01–T10 and T12 were considered and exercised through the focused and retained suites: success, invalid inputs, partitions, quarter-hour boundaries, rule combinations, state transitions, errors, atomic side effects, regression, integration, duplicates and concurrency. T11 account/tenant authorization is N/A: the product has no accounts, permissions or tenants. Foreign-origin write protection remains tested.

## Commands and results

| Command | Final result |
| --- | --- |
| `bash setup.sh` | Locked offline installs, generated-contract check and production build passed |
| `uv run ruff check .` | Passed |
| `uv run ruff format --check .` | Passed; 24 files formatted |
| `uv run mypy .` | Passed; 19 source files |
| `uv run pytest -q` | 232 passed |
| Frontend `npm run lint` | Zero errors; four existing function-length warnings |
| Frontend `npm run typecheck`, `npm run format:check` | Passed |
| Frontend `npm test` | 19 passed |
| Frontend `npm run e2e` | 8 passed against the built application and real SQLite |
| `bash quality/checks.sh signals` | No new signals, complexity findings or dependency violations |
| `CRITICAL_PATHS='app/store.py' bash quality/checks.sh coverage` | 232 Python and 19 frontend tests passed; coverage limitation below |
| `bash quality/checks.sh security` | Secrets and lock checks clean; both CycloneDX SBOMs generated; advisory audits not run (offline) |
| `bash quality/checks.sh docs` | Local Markdown links passed |

An initial broad check batch overlapped setup's dependency installation and ran before the UI build existed: lint/typecheck/frontend tests encountered missing packages, and the Python built-page test encountered missing `dist/index.html`. After setup completed, those checks were rerun once and passed. These were setup-order failures; no test expectations or application code were changed to resolve them. No flaky tests were identified.

Coverage: Python combined coverage rounds to 98%; `app/store.py` has 100% line and branch coverage, including both conflict outcomes and all capacity/opening branches. Frontend line coverage is 97.29%, branch coverage 89.06%. The changed-line tool reports **no instrumented lines**: the only changed production line is inside a multiline SQL literal, attributed by Python coverage to the enclosing statement. Ordinary 80% and critical 90% changed-line percentages therefore cannot be calculated. The enclosing SQL statement and guard branches are covered, and explicit boundary regressions verify the changed predicate. Remaining coverage gaps are in unchanged API/generator paths and defensive frontend branches.

## Change sets and review

- Functional correction: one comparison in `app/store.py`; diff `/tmp/defect-functional.diff`.
- Regression protection: 11 new API/persistence cases and one browser flow; diff `/tmp/defect-regression.diff`. Existing tests and expectations remain unchanged.
- Documentation: replaced this delivery report. Complete scoped diff: `/tmp/defect-all.diff`.

No pure refactoring or material architecture change was needed. The existing design decisions remain documented in [README](README.md#architecture-decisions). Self-review confirmed strict endpoint semantics, real-overlap rejection, parameterized SQL, transaction rollback, room/date/status filtering, self-exclusion and seed integrity. Production size and complexity are unchanged. The four existing long React functions are untouched; the Python length signal counts the whole Store class (297 lines), whose methods remain below 60 lines. Splitting these units is outside this focused defect correction.

Check logs are `/tmp/defect-signals.log`, `/tmp/defect-coverage.log`, `/tmp/defect-security.log` and `/tmp/defect-docs.log`; coverage/SBOM artifacts are under `/tmp/quality-reports`.

No remaining functional failures were observed. Vulnerability advisory verification remains pending because external advisory services are unavailable; dependency versions and lockfiles are unchanged. Existing runtime assumptions remain: office-local times, local shared data, and reset required for databases predating the evolution seed.
