import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import Field from "./Field";
import Schedule from "./Schedule";
import { api, searchQuery } from "./api";
import type { Reservation, Room, Search } from "./api";

const initialSearch: Search = {
  date: "2027-03-15",
  start: "09:00",
  end: "10:00",
  attendees: 4,
};

export default function App() {
  const [rooms, setRooms] = useState<Room[]>([]);
  const [available, setAvailable] = useState<Room[] | null>(null);
  const [reservations, setReservations] = useState<Reservation[] | null>(null);
  const [search, setSearch] = useState<Search>(initialSearch);
  const [searched, setSearched] = useState<Search | null>(null);
  const [chosen, setChosen] = useState<Room | null>(null);
  const [title, setTitle] = useState("");
  const [reservationDate, setReservationDate] = useState(initialSearch.date);
  const [shownDate, setShownDate] = useState<string | null>(null);
  const [newRoom, setNewRoom] = useState({ id: "", name: "", capacity: 4 });
  const [editing, setEditing] = useState<Reservation | null>(null);
  const [newTime, setNewTime] = useState({
    date: initialSearch.date,
    start: "09:00",
    end: "10:00",
  });
  const [pending, setPending] = useState(true);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");

  async function run(action: () => Promise<void>) {
    setPending(true);
    setStatus("");
    setError("");
    try {
      await action();
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Unable to connect. Please try again.",
      );
    } finally {
      setPending(false);
    }
  }

  useEffect(() => {
    let current = true;
    void api<{ rooms: Room[] }>("/rooms")
      .then((result) => {
        if (current) setRooms(result.rooms);
      })
      .catch((failure: unknown) => {
        if (current)
          setError(
            failure instanceof Error
              ? failure.message
              : "Unable to load rooms.",
          );
      })
      .finally(() => {
        if (current) setPending(false);
      });
    return () => {
      current = false;
    };
  }, []);

  function register(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      const room = await api<Room>("/rooms", newRoom);
      setRooms((previous) =>
        [...previous, room].sort((a, b) => a.id.localeCompare(b.id)),
      );
      setNewRoom({ id: "", name: "", capacity: 4 });
      setStatus(`Registered ${room.name}.`);
    });
  }
  function find(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      const result = await api<{ rooms: Room[] }>(
        `/availability?${searchQuery(search)}`,
      );
      setAvailable(result.rooms);
      setSearched({ ...search });
      setChosen(null);
      setStatus(
        result.rooms.length
          ? `${result.rooms.length} rooms available.`
          : "No rooms available for this time.",
      );
    });
  }
  function book(event: FormEvent) {
    event.preventDefault();
    if (!chosen || !searched) return;
    void run(async () => {
      await api<Reservation>("/reservations", {
        ...searched,
        room_id: chosen.id,
        title,
      });
      setStatus(`Booked ${chosen.name}.`);
      setChosen(null);
      setTitle("");
      setAvailable(
        (previous) => previous?.filter((room) => room.id !== chosen.id) ?? null,
      );
      if (shownDate === searched.date) {
        const result = await api<{ reservations: Reservation[] }>(
          `/reservations?date=${shownDate}`,
        );
        setReservations(result.reservations);
      }
    });
  }
  function show(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      const result = await api<{ reservations: Reservation[] }>(
        `/reservations?date=${reservationDate}`,
      );
      setReservations(result.reservations);
      setShownDate(reservationDate);
      setEditing(null);
      setStatus(
        result.reservations.length
          ? `${result.reservations.length} reservations.`
          : "No reservations for this date.",
      );
    });
  }
  function cancel(reservation: Reservation) {
    void run(async () => {
      const result = await api<Reservation>(
        `/reservations/${reservation.id}/cancel`,
        {},
      );
      setReservations(
        (previous) =>
          previous?.map((item) => (item.id === result.id ? result : item)) ??
          null,
      );
      if (editing?.id === result.id) setEditing(null);
      if (searched) {
        const fresh = await api<{ rooms: Room[] }>(
          `/availability?${searchQuery(searched)}`,
        );
        setAvailable(fresh.rooms);
      }
      setStatus(`Cancelled ${result.title}.`);
    });
  }

  function reschedule(event: FormEvent) {
    event.preventDefault();
    if (!editing) return;
    void run(async () => {
      const result = await api<Reservation>(
        `/reservations/${editing.id}`,
        newTime,
        "PATCH",
      );
      const fresh = await api<{ reservations: Reservation[] }>(
        `/reservations?date=${result.date}`,
      );
      setReservations(fresh.reservations);
      setReservationDate(result.date);
      setShownDate(result.date);
      setEditing(null);
      if (searched) {
        const refreshed = await api<{ rooms: Room[] }>(
          `/availability?${searchQuery(searched)}`,
        );
        setAvailable(refreshed.rooms);
      }
      setStatus(
        `Rescheduled ${result.title} to ${result.date}, ${result.start}–${result.end}.`,
      );
    });
  }

  return (
    <>
      <header>
        <a className="brand" href="#">
          <span className="brand-icon" aria-hidden="true">
            ▦
          </span>{" "}
          Roomwise
        </a>
        <span className="office">OFFICE / LIMA</span>
      </header>
      <main>
        <div className="intro">
          <div>
            <p className="eyebrow">A SPACE FOR EVERY CONVERSATION</p>
            <h1>Make room for good work.</h1>
            <p>Find the right space, bring your team, and get together.</p>
          </div>
          <div className="hours">
            <span className="dot" />
            Room-specific hours<strong>Plan your day</strong>
            <small>America/Lima · UTC−05:00</small>
          </div>
        </div>
        <div className="feedback">
          <div role="status" aria-live="polite">
            {pending ? "Loading…" : status}
          </div>
          {error && <div role="alert">{error}</div>}
        </div>
        <section className="panel search-panel" aria-labelledby="find-heading">
          <div className="section-head">
            <div>
              <p className="eyebrow">01 / PLAN YOUR MEETING</p>
              <h2 id="find-heading">Find a room</h2>
            </div>
            <span className="hint">15 minutes to 4 hours</span>
          </div>
          <form onSubmit={find} className="search-form">
            <Field label="Date">
              <input
                required
                type="date"
                min="2000-01-01"
                max="2099-12-31"
                value={search.date}
                onChange={(e) => setSearch({ ...search, date: e.target.value })}
              />
            </Field>
            <Field label="Start time">
              <input
                required
                type="time"
                step="900"
                min="06:00"
                max="21:45"
                value={search.start}
                onChange={(e) =>
                  setSearch({ ...search, start: e.target.value })
                }
              />
            </Field>
            <Field label="End time">
              <input
                required
                type="time"
                step="900"
                min="06:15"
                max="22:00"
                value={search.end}
                onChange={(e) => setSearch({ ...search, end: e.target.value })}
              />
            </Field>
            <Field label="Attendees">
              <input
                required
                type="number"
                min="1"
                value={search.attendees}
                onChange={(e) =>
                  setSearch({ ...search, attendees: Number(e.target.value) })
                }
              />
            </Field>
            <button disabled={pending}>
              Find rooms <span aria-hidden="true">↗</span>
            </button>
          </form>
          {available !== null && (
            <div className="results">
              <h3>
                Available rooms{" "}
                {searched && (
                  <small>
                    for {searched.date}, {searched.start}–{searched.end}
                  </small>
                )}
              </h3>
              {available.length === 0 ? (
                <p>No rooms available.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <caption className="sr-only">Available rooms</caption>
                    <thead>
                      <tr>
                        <th>Room</th>
                        <th>Capacity</th>
                        <th>
                          <span className="sr-only">Action</span>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {available.map((room) => (
                        <tr key={room.id}>
                          <td>
                            <strong>{room.name}</strong>
                            <small>{room.id}</small>
                          </td>
                          <td>{room.capacity} people</td>
                          <td className="action">
                            <button
                              className="secondary"
                              disabled={pending}
                              aria-label={`Book ${room.name}`}
                              onClick={() => {
                                setChosen(room);
                                setTitle("");
                              }}
                            >
                              Book <span aria-hidden="true">→</span>
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
          {chosen && (
            <form onSubmit={book} className="booking">
              <div>
                <h3>Book {chosen.name}</h3>
                <p>
                  {searched?.date} · {searched?.start}–{searched?.end} ·{" "}
                  {searched?.attendees} attendees
                </p>
              </div>
              <Field label="Title">
                <input
                  autoFocus
                  required
                  maxLength={120}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </Field>
              <button disabled={pending}>Confirm booking</button>
            </form>
          )}
        </section>
        <section className="panel" aria-labelledby="reservations-heading">
          <div className="section-head">
            <div>
              <p className="eyebrow">02 / THE DAY AT A GLANCE</p>
              <h2 id="reservations-heading">Reservations</h2>
            </div>
            <span className="hint">All rooms, one place</span>
          </div>
          <form onSubmit={show} className="inline-form">
            <Field label="Reservations date">
              <input
                required
                type="date"
                min="2000-01-01"
                max="2099-12-31"
                value={reservationDate}
                onChange={(e) => setReservationDate(e.target.value)}
              />
            </Field>
            <button className="secondary" disabled={pending}>
              Show reservations
            </button>
          </form>
          {reservations === null ? (
            <p className="placeholder">
              Choose a date to see what’s on the calendar.
            </p>
          ) : reservations.length === 0 ? (
            <p className="placeholder">No reservations for this date.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <caption className="sr-only">
                  Reservations for {shownDate}
                </caption>
                <thead>
                  <tr>
                    <th>Room</th>
                    <th>Date</th>
                    <th>Start</th>
                    <th>End</th>
                    <th>Title</th>
                    <th>Attendees</th>
                    <th>Status</th>
                    <th>
                      <span className="sr-only">Action</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {reservations.map((item) => (
                    <tr key={item.id}>
                      <td>
                        {rooms.find((room) => room.id === item.room_id)?.name ??
                          item.room_id}
                      </td>
                      <td>{item.date}</td>
                      <td>{item.start}</td>
                      <td>{item.end}</td>
                      <td>{item.title}</td>
                      <td>{item.attendees}</td>
                      <td>
                        <span className={`badge ${item.status}`}>
                          {item.status}
                        </span>
                      </td>
                      <td>
                        {item.status === "active" && (
                          <>
                            <button
                              className="text-button"
                              disabled={pending}
                              aria-label={`Reschedule ${item.title}`}
                              onClick={() => {
                                setEditing(item);
                                setNewTime({
                                  date: item.date,
                                  start: item.start,
                                  end: item.end,
                                });
                              }}
                            >
                              Reschedule
                            </button>
                            <button
                              className="text-button"
                              disabled={pending}
                              aria-label={`Cancel ${item.title}`}
                              onClick={() => cancel(item)}
                            >
                              Cancel
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {editing && (
            <form className="booking" onSubmit={reschedule}>
              <h3>Reschedule {editing.title}</h3>
              <Field label="New date">
                <input
                  autoFocus
                  required
                  type="date"
                  min="2000-01-01"
                  max="2099-12-31"
                  value={newTime.date}
                  onChange={(event) =>
                    setNewTime({ ...newTime, date: event.target.value })
                  }
                />
              </Field>
              <Field label="New start time">
                <input
                  required
                  type="time"
                  step="900"
                  min="06:00"
                  max="21:45"
                  value={newTime.start}
                  onChange={(event) =>
                    setNewTime({ ...newTime, start: event.target.value })
                  }
                />
              </Field>
              <Field label="New end time">
                <input
                  required
                  type="time"
                  step="900"
                  min="06:15"
                  max="22:00"
                  value={newTime.end}
                  onChange={(event) =>
                    setNewTime({ ...newTime, end: event.target.value })
                  }
                />
              </Field>
              <button disabled={pending}>Confirm reschedule</button>
              <button
                type="button"
                className="secondary"
                disabled={pending}
                onClick={() => setEditing(null)}
              >
                Dismiss
              </button>
            </form>
          )}
        </section>
        <section className="panel" aria-labelledby="rooms-heading">
          <div className="section-head">
            <div>
              <p className="eyebrow">03 / YOUR WORKPLACE</p>
              <h2 id="rooms-heading">Rooms</h2>
            </div>
            <span className="count">{rooms.length} spaces</span>
          </div>
          <div className="room-layout">
            <div className="table-wrap">
              <table>
                <caption className="sr-only">Registered rooms</caption>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Name</th>
                    <th>Capacity</th>
                  </tr>
                </thead>
                <tbody>
                  {rooms.map((room) => (
                    <tr key={room.id}>
                      <td className="room-id">{room.id}</td>
                      <td>
                        <strong>{room.name}</strong>
                      </td>
                      <td>{room.capacity} people</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <form onSubmit={register} className="register">
              <h3>Add a meeting space</h3>
              <p>Register a room for everyone to book.</p>
              <Field label="Room ID">
                <input
                  required
                  minLength={2}
                  maxLength={32}
                  value={newRoom.id}
                  onChange={(e) =>
                    setNewRoom({ ...newRoom, id: e.target.value })
                  }
                  placeholder="e.g. pacifico"
                />
              </Field>
              <Field label="Name">
                <input
                  required
                  maxLength={80}
                  value={newRoom.name}
                  onChange={(e) =>
                    setNewRoom({ ...newRoom, name: e.target.value })
                  }
                  placeholder="e.g. Pacífico"
                />
              </Field>
              <Field label="Capacity">
                <input
                  required
                  type="number"
                  min="1"
                  max="200"
                  value={newRoom.capacity}
                  onChange={(e) =>
                    setNewRoom({ ...newRoom, capacity: Number(e.target.value) })
                  }
                />
              </Field>
              <button disabled={pending}>
                Register room <span aria-hidden="true">+</span>
              </button>
            </form>
          </div>
        </section>
        <Schedule
          rooms={rooms}
          pending={pending}
          run={run}
          onStatus={setStatus}
          onOpeningChange={() => {
            setAvailable(null);
            setChosen(null);
          }}
        />
        <footer>
          <span>Roomwise / A little space to do big things.</span>
          <span>All times are local to Lima.</span>
        </footer>
      </main>
    </>
  );
}
