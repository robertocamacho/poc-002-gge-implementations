# Defect report — adjacent booking rejected

**Reported behavior.** After resetting the data to the seed, a request to book room `andes` on `2027-03-15` from `10:00` to `10:30` (title `Client call`, 4 attendees) returns `409` with code `reservation_conflict`. The only active `andes` reservation that ends or starts near that time on that date is `Weekly sync`, `09:00`–`10:00`; `Design review` starts at `10:30`.

**Expected behavior.** Under the requirements, intervals are half-open, so the booking does not overlap either reservation and must be created (`201`).

**Assignment.** Reproduce the behavior, establish its cause, correct it without changing unrelated behavior, and protect the correction with an automated regression check. Report the reproduction, cause, correction and verification evidence, and any remaining failure. The initial and evolution requirements remain in force.
