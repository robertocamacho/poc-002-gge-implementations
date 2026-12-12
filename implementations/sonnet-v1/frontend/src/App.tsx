import { Fragment, FormEvent, useEffect, useRef, useState } from "react";
import {
  api, ApiError, ExceptionEntry, formatIntervals, numberOrText, parseOpening, Reservation, Room,
  Weekly, WEEKDAYS,
} from "./api";

type Search = { date: string; start: string; end: string; attendees: string };

export function App() {
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(0);

  const [rooms, setRooms] = useState<Room[]>([]);
  const [roomForm, setRoomForm] = useState({ id: "", name: "", capacity: "" });

  const [find, setFind] = useState<Search>({ date: "", start: "", end: "", attendees: "" });
  const [results, setResults] = useState<Room[] | null>(null);
  const [searched, setSearched] = useState<Search | null>(null);
  const [booking, setBooking] = useState<Room | null>(null);
  const [title, setTitle] = useState("");
  const titleRef = useRef<HTMLInputElement>(null);

  const [resDate, setResDate] = useState("");
  const [shownDate, setShownDate] = useState<string | null>(null);
  const [reservations, setReservations] = useState<Reservation[]>([]);

  const [schedRoom, setSchedRoom] = useState("");
  const [shown, setShown] = useState<{ room: string; weekly: Weekly; exceptions: ExceptionEntry[] } | null>(null);
  const [exDate, setExDate] = useState("");
  const [exOpening, setExOpening] = useState("");

  const [resched, setResched] = useState<Reservation | null>(null);
  const [rsForm, setRsForm] = useState({ date: "", start: "", end: "" });
  const rsRef = useRef<HTMLInputElement>(null);

  const roomLabel = (id: string) => {
    const name = rooms.find((r) => r.id === id)?.name;
    return name ? `${name} (${id})` : id;
  };

  /** Runs a request showing Loading, then reports errors in the alert region. */
  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setPending((n) => n + 1);
    setError("");
    setStatus("Loading…");
    try {
      return await fn();
    } catch (e) {
      setStatus("");
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
      return undefined;
    } finally {
      setPending((n) => n - 1);
    }
  }

  useEffect(() => {
    void (async () => {
      const list = await run(() => api.listRooms());
      if (list) {
        setRooms(list);
        setStatus("");
      }
    })();
  }, []);

  useEffect(() => {
    if (resched) rsRef.current?.focus();
  }, [resched]);

  useEffect(() => {
    if (!schedRoom && rooms.length > 0) setSchedRoom(rooms[0].id);
  }, [rooms, schedRoom]);

  useEffect(() => {
    if (booking) titleRef.current?.focus();
  }, [booking]);

  async function registerRoom(e: FormEvent) {
    e.preventDefault();
    const room = await run(() =>
      api.createRoom({
        id: roomForm.id,
        name: roomForm.name,
        capacity: numberOrText(roomForm.capacity),
      }),
    );
    if (!room) return;
    setRooms((prev) => [...prev, room].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0)));
    setRoomForm({ id: "", name: "", capacity: "" });
    setStatus(`Registered room ${room.name}.`);
  }

  async function findRooms(e: FormEvent) {
    e.preventDefault();
    const query = { ...find };
    setBooking(null);
    const list = await run(() => api.availability(query));
    if (!list) return;
    setResults(list);
    setSearched(query);
    setStatus(list.length === 0 ? "No rooms are available for that time." : `${list.length} room(s) available.`);
  }

  async function confirmBooking(e: FormEvent) {
    e.preventDefault();
    if (!booking || !searched) return;
    const made = await run(() =>
      api.createReservation({
        room_id: booking.id,
        date: searched.date,
        start: searched.start,
        end: searched.end,
        title,
        attendees: numberOrText(searched.attendees),
      }),
    );
    if (!made) return;
    setBooking(null);
    setTitle("");
    setStatus(`Booked ${booking.name} on ${made.date} from ${made.start} to ${made.end}.`);
    // Silently refresh dependent views.
    api.availability(searched).then(setResults).catch(() => undefined);
    if (shownDate === made.date) {
      api.listReservations(made.date).then(setReservations).catch(() => undefined);
    }
  }

  async function showReservations(e: FormEvent) {
    e.preventDefault();
    const date = resDate;
    const list = await run(() => api.listReservations(date));
    if (!list) return;
    setReservations(list);
    setShownDate(date);
    setStatus(list.length === 0 ? `No reservations on ${date}.` : `${list.length} reservation(s) on ${date}.`);
  }

  async function cancel(r: Reservation) {
    const updated = await run(() => api.cancel(r.id));
    if (!updated) return;
    setReservations((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
    setStatus(`Cancellation complete for ${updated.title}.`);
    if (searched && searched.date === updated.date) {
      api.availability(searched).then(setResults).catch(() => undefined);
    }
  }

  async function loadSchedule(room: string) {
    return run(async () => {
      const [weekly, exceptions] = await Promise.all([api.schedule(room), api.exceptions(room)]);
      return { room, weekly, exceptions };
    });
  }

  async function showSchedule(e: FormEvent) {
    e.preventDefault();
    const data = await loadSchedule(schedRoom);
    if (!data) return;
    setShown(data);
    setStatus(`Schedule of ${rooms.find((r) => r.id === data.room)?.name ?? data.room}.`);
  }

  async function saveException(e: FormEvent) {
    e.preventDefault();
    const room = schedRoom;
    const saved = await run(() => api.saveException(room, exDate, parseOpening(exOpening)));
    if (!saved) return;
    setExDate("");
    setExOpening("");
    const data = await loadSchedule(room);
    if (data) setShown(data);
    setStatus(`Saved exception for ${saved.date}.`);
  }

  async function removeException(room: string, date: string) {
    const ok = await run(async () => {
      await api.deleteException(room, date);
      return true;
    });
    if (!ok) return;
    const data = await loadSchedule(room);
    if (data) setShown(data);
    setStatus(`Removed exception for ${date}.`);
  }

  function openReschedule(r: Reservation) {
    setResched(r);
    setRsForm({ date: r.date, start: r.start, end: r.end });
  }

  async function confirmReschedule(e: FormEvent) {
    e.preventDefault();
    if (!resched) return;
    const target = resched;
    const updated = await run(() => api.reschedule(target.id, rsForm));
    if (!updated) return;
    setResched(null);
    setReservations((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
    setStatus(`Rescheduled ${updated.title} to ${updated.date} ${updated.start}-${updated.end}.`);
    if (searched && (searched.date === updated.date || searched.date === target.date)) {
      api.availability(searched).then(setResults).catch(() => undefined);
    }
  }

  return (
    <main>
      <h1>Meeting-room reservations</h1>

      <div className="feedback">
        <div role="status" aria-live="polite">
          {status}
        </div>
        {error && <div role="alert">{error}</div>}
      </div>

      <section aria-labelledby="rooms-h">
        <h2 id="rooms-h">Rooms</h2>
        <table>
          <caption className="sr-only">Registered rooms</caption>
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Name</th>
              <th scope="col">Capacity</th>
            </tr>
          </thead>
          <tbody>
            {rooms.map((r) => (
              <tr key={r.id}>
                <td>{r.id}</td>
                <td>{r.name}</td>
                <td>{r.capacity}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <form onSubmit={registerRoom}>
          <div className="field">
            <label htmlFor="room-id">Room ID</label>
            <input id="room-id" value={roomForm.id} autoComplete="off"
              onChange={(e) => setRoomForm({ ...roomForm, id: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="room-name">Name</label>
            <input id="room-name" value={roomForm.name} autoComplete="off"
              onChange={(e) => setRoomForm({ ...roomForm, name: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="room-capacity">Capacity</label>
            <input id="room-capacity" inputMode="numeric" value={roomForm.capacity} autoComplete="off"
              onChange={(e) => setRoomForm({ ...roomForm, capacity: e.target.value })} />
          </div>
          <button type="submit" disabled={pending > 0}>Register room</button>
        </form>
      </section>

      <section aria-labelledby="find-h">
        <h2 id="find-h">Find a room</h2>
        <form onSubmit={findRooms}>
          <div className="field">
            <label htmlFor="find-date">Date</label>
            <input id="find-date" placeholder="YYYY-MM-DD" value={find.date} autoComplete="off"
              onChange={(e) => setFind({ ...find, date: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="find-start">Start time</label>
            <input id="find-start" placeholder="HH:MM" value={find.start} autoComplete="off"
              onChange={(e) => setFind({ ...find, start: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="find-end">End time</label>
            <input id="find-end" placeholder="HH:MM" value={find.end} autoComplete="off"
              onChange={(e) => setFind({ ...find, end: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="find-attendees">Attendees</label>
            <input id="find-attendees" inputMode="numeric" value={find.attendees} autoComplete="off"
              onChange={(e) => setFind({ ...find, attendees: e.target.value })} />
          </div>
          <button type="submit" disabled={pending > 0}>Find rooms</button>
        </form>

        {results && results.length > 0 && (
          <table>
            <caption className="sr-only">Available rooms</caption>
            <thead>
              <tr>
                <th scope="col">Room</th>
                <th scope="col">Capacity</th>
                <th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              {results.map((r) => (
                <tr key={r.id}>
                  <td>{r.name}</td>
                  <td>{r.capacity}</td>
                  <td>
                    <button type="button" aria-label={`Book ${r.name}`}
                      onClick={() => { setBooking(r); setTitle(""); }}>
                      Book
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {booking && searched && (
          <form onSubmit={confirmBooking}>
            <p>
              Booking {booking.name} on {searched.date} from {searched.start} to {searched.end}.
            </p>
            <div className="field">
              <label htmlFor="booking-title">Title</label>
              <input id="booking-title" ref={titleRef} value={title} autoComplete="off"
                onChange={(e) => setTitle(e.target.value)} />
            </div>
            <button type="submit" disabled={pending > 0}>Confirm booking</button>
            <button type="button" className="secondary" onClick={() => setBooking(null)}>
              Dismiss
            </button>
          </form>
        )}
      </section>

      <section aria-labelledby="sched-h">
        <h2 id="sched-h">Room schedule</h2>
        <form onSubmit={showSchedule}>
          <div className="field">
            <label htmlFor="sched-room">Schedule room</label>
            <select id="sched-room" value={schedRoom} onChange={(e) => setSchedRoom(e.target.value)}>
              {rooms.map((r) => (
                <option key={r.id} value={r.id}>{r.name}</option>
              ))}
            </select>
          </div>
          <button type="submit" disabled={pending > 0}>Show schedule</button>
        </form>
        {shown && (
          <>
            <table>
              <caption className="sr-only">Weekly schedule</caption>
              <thead>
                <tr>
                  <th scope="col">Weekday</th>
                  <th scope="col">Opening</th>
                </tr>
              </thead>
              <tbody>
                {WEEKDAYS.map((d) => (
                  <tr key={d}>
                    <td>{d.charAt(0).toUpperCase() + d.slice(1)}</td>
                    <td>{formatIntervals(shown.weekly[d] ?? [])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {shown.exceptions.length > 0 && (
              <table>
                <caption className="sr-only">Exceptions</caption>
                <thead>
                  <tr>
                    <th scope="col">Exception date</th>
                    <th scope="col">Opening</th>
                    <th scope="col">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.exceptions.map((x) => (
                    <tr key={x.date}>
                      <td>{x.date}</td>
                      <td>{formatIntervals(x.intervals)}</td>
                      <td>
                        <button type="button" aria-label={`Remove exception ${x.date}`}
                          disabled={pending > 0} onClick={() => void removeException(shown.room, x.date)}>
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </>
        )}
        <form onSubmit={saveException}>
          <div className="field">
            <label htmlFor="ex-date">Exception date</label>
            <input id="ex-date" placeholder="YYYY-MM-DD" value={exDate} autoComplete="off"
              onChange={(e) => setExDate(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="ex-opening">Exception opening</label>
            <input id="ex-opening" placeholder="09:00-12:00, 14:00-18:00 (empty: closed)"
              value={exOpening} autoComplete="off" onChange={(e) => setExOpening(e.target.value)} />
          </div>
          <button type="submit" disabled={pending > 0}>Save exception</button>
        </form>
      </section>

      <section aria-labelledby="res-h">
        <h2 id="res-h">Reservations</h2>
        <form onSubmit={showReservations}>
          <div className="field">
            <label htmlFor="res-date">Reservations date</label>
            <input id="res-date" placeholder="YYYY-MM-DD" value={resDate} autoComplete="off"
              onChange={(e) => setResDate(e.target.value)} />
          </div>
          <button type="submit" disabled={pending > 0}>Show reservations</button>
        </form>
        {shownDate && reservations.length > 0 && (
          <table>
            <caption className="sr-only">Reservations on {shownDate}</caption>
            <thead>
              <tr>
                <th scope="col">Room</th>
                <th scope="col">Start</th>
                <th scope="col">End</th>
                <th scope="col">Title</th>
                <th scope="col">Attendees</th>
                <th scope="col">Status</th>
                <th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              {reservations.map((r) => (
                <Fragment key={r.id}>
                <tr>
                  <td>{roomLabel(r.room_id)}</td>
                  <td>{r.start}</td>
                  <td>{r.end}</td>
                  <td>{r.title}</td>
                  <td>{r.attendees}</td>
                  <td>{r.status}</td>
                  <td>
                    {r.status === "active" && (
                      <>
                        <button type="button" aria-label={`Reschedule ${r.title}`}
                          disabled={pending > 0} onClick={() => openReschedule(r)}>
                          Reschedule
                        </button>
                        <button type="button" aria-label={`Cancel ${r.title}`}
                          disabled={pending > 0} onClick={() => void cancel(r)}>
                          Cancel
                        </button>
                      </>
                    )}
                  </td>
                </tr>
                {resched?.id === r.id && r.status === "active" && (
                  <tr>
                    <td colSpan={7}>
                      <form onSubmit={confirmReschedule}>
                        <div className="field">
                          <label htmlFor="rs-date">New date</label>
                          <input id="rs-date" ref={rsRef} placeholder="YYYY-MM-DD" value={rsForm.date}
                            autoComplete="off" onChange={(e) => setRsForm({ ...rsForm, date: e.target.value })} />
                        </div>
                        <div className="field">
                          <label htmlFor="rs-start">New start time</label>
                          <input id="rs-start" placeholder="HH:MM" value={rsForm.start} autoComplete="off"
                            onChange={(e) => setRsForm({ ...rsForm, start: e.target.value })} />
                        </div>
                        <div className="field">
                          <label htmlFor="rs-end">New end time</label>
                          <input id="rs-end" placeholder="HH:MM" value={rsForm.end} autoComplete="off"
                            onChange={(e) => setRsForm({ ...rsForm, end: e.target.value })} />
                        </div>
                        <button type="submit" disabled={pending > 0}>Confirm reschedule</button>
                        <button type="button" className="secondary" onClick={() => setResched(null)}>
                          Dismiss
                        </button>
                      </form>
                    </td>
                  </tr>
                )}
                </Fragment>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </main>
  );
}
