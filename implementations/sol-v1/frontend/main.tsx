import React, { FormEvent, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';

type Room = { id: string; name: string; capacity: number };
type Reservation = { id: string; room_id: string; date: string; start: string; end: string; title: string; attendees: number; status: 'active' | 'cancelled' };
type Search = { date: string; start: string; end: string; attendees: number };
type Availability = Search & { rooms: Room[] };
type Interval = { start: string; end: string };
type Schedule = { room_id: string; weekly: Record<string, Interval[]> };
type ExceptionDay = { date: string; intervals: Interval[] };
const weekdays = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];
const openingText = (intervals: Interval[]) => intervals.length ? intervals.map(i => `${i.start}–${i.end}`).join(', ') : 'Closed';

async function api<T>(path: string, body?: object, method = 'POST'): Promise<T> {
  const response = await fetch(`/api${path}`, body === undefined ? undefined : {
    method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error?.message || 'The request could not be completed.');
  return data;
}
const availabilityPath = (search: Search) => `/availability?${new URLSearchParams({ date: search.date, start: search.start, end: search.end, attendees: String(search.attendees) })}`;
const day = '2027-03-15';

function App() {
  const [rooms, setRooms] = useState<Room[]>([]);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [available, setAvailable] = useState<Availability | null>(null);
  const [selection, setSelection] = useState<{ room: Room; search: Search } | null>(null);
  const [reservations, setReservations] = useState<Reservation[] | null>(null);
  const [shownDate, setShownDate] = useState(day);
  const [reservationDate, setReservationDate] = useState(day);
  const [editing, setEditing] = useState<Reservation | null>(null);
  const newDateInput = useRef<HTMLInputElement>(null);
  const [scheduleRoom, setScheduleRoom] = useState('');
  const [schedule, setSchedule] = useState<Schedule | null>(null);
  const [exceptions, setExceptions] = useState<ExceptionDay[]>([]);
  const titleInput = useRef<HTMLInputElement>(null);
  const busy = useRef(false);

  async function run(work: () => Promise<void>) {
    if (busy.current) return;
    busy.current = true;
    setPending(true); setError(''); setMessage('');
    try { await work(); }
    catch (err) { setError(err instanceof Error ? err.message : 'The request could not be completed.'); }
    finally { busy.current = false; setPending(false); }
  }
  useEffect(() => { void run(async () => setRooms((await api<{ rooms: Room[] }>('/rooms')).rooms)); }, []);
  useEffect(() => { if (selection) titleInput.current?.focus(); }, [selection]);
  useEffect(() => { if (editing) newDateInput.current?.focus(); }, [editing]);

  function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    void run(async () => {
      const room = await api<Room>('/rooms', { id: data.get('id'), name: data.get('name'), capacity: Number(data.get('capacity')) });
      setRooms(old => [...old, room].sort((a, b) => a.id < b.id ? -1 : 1));
      form.reset(); setMessage(`Registered ${room.name}.`);
    });
  }
  function find(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const search = { date: String(data.get('date')), start: String(data.get('start')), end: String(data.get('end')), attendees: Number(data.get('attendees')) };
    void run(async () => {
      const result = await api<Availability>(availabilityPath(search));
      setAvailable(result); setSelection(null);
      setMessage(result.rooms.length ? `${result.rooms.length} rooms available.` : 'No rooms available for this search.');
    });
  }
  function book(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selection) return;
    const title = String(new FormData(event.currentTarget).get('title'));
    const { room, search } = selection;
    void run(async () => {
      await api<Reservation>('/reservations', { ...search, room_id: room.id, title });
      setSelection(null);
      // Mark success before refreshing other views, so a refresh error cannot hide a completed booking.
      setMessage(`Booked ${room.name} on ${search.date}, ${search.start}–${search.end}.`);
      setAvailable(await api<Availability>(availabilityPath(search)));
      if (reservations && shownDate === search.date) {
        setReservations((await api<{ reservations: Reservation[] }>(`/reservations?date=${shownDate}`)).reservations);
      }
    });
  }
  function show(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const date = String(new FormData(event.currentTarget).get('date'));
    void run(async () => {
      const result = await api<{ reservations: Reservation[] }>(`/reservations?date=${date}`);
      setReservations(result.reservations); setShownDate(date); setEditing(null);
      setMessage(result.reservations.length ? `${result.reservations.length} reservations on ${date}.` : `No reservations on ${date}.`);
    });
  }
  function cancel(reservation: Reservation) {
    void run(async () => {
      const updated = await api<Reservation>(`/reservations/${encodeURIComponent(reservation.id)}/cancel`, {});
      setReservations(old => old?.map(row => row.id === updated.id ? updated : row) ?? null);
      if (editing?.id === updated.id) setEditing(null);
      setMessage(`Cancelled ${updated.title}.`);
      if (available) setAvailable(await api<Availability>(availabilityPath(available)));
    });
  }

  function reschedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing) return;
    const data = new FormData(event.currentTarget);
    const changes = { date: String(data.get('date')), start: String(data.get('start')), end: String(data.get('end')) };
    void run(async () => {
      const updated = await api<Reservation>(`/reservations/${encodeURIComponent(editing.id)}`, changes, 'PATCH');
      setEditing(null);
      setMessage(`Rescheduled ${updated.title} to ${updated.date}, ${updated.start}–${updated.end}.`);
      setReservations(old => old?.map(row => row.id === updated.id ? updated : row) ?? [updated]);
      setReservationDate(updated.date); setShownDate(updated.date);
      setReservations((await api<{ reservations: Reservation[] }>(`/reservations?date=${updated.date}`)).reservations);
      if (available) setAvailable(await api<Availability>(availabilityPath(available)));
    });
  }
  function showSchedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const room = String(new FormData(event.currentTarget).get('room'));
    void run(async () => {
      const result = await api<Schedule>(`/rooms/${room}/schedule`);
      const days = await api<{ exceptions: ExceptionDay[] }>(`/rooms/${room}/exceptions`);
      setSchedule(result); setScheduleRoom(room); setExceptions(days.exceptions);
      setMessage(`Schedule for ${rooms.find(r => r.id === room)?.name || room}.`);
    });
  }
  function saveException(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!schedule) return;
    const room = schedule.room_id;
    const data = new FormData(event.currentTarget);
    const date = String(data.get('date'));
    const opening = String(data.get('opening')).trim();
    void run(async () => {
      const intervals = opening ? opening.split(',').map(part => {
        const match = part.trim().match(/^(\d{2}:\d{2})\s*-\s*(\d{2}:\d{2})$/);
        if (!match) throw new Error('Enter opening intervals as HH:MM-HH:MM, separated by commas, or leave empty for closed.');
        return { start: match[1], end: match[2] };
      }) : [];
      const saved = await api<ExceptionDay>(`/rooms/${room}/exceptions/${date}`, { intervals }, 'PUT');
      setExceptions(old => [...old.filter(item => item.date !== date), saved].sort((a, b) => a.date.localeCompare(b.date)));
      setMessage(`Saved exception for ${date}.`);
      if (available) setAvailable(await api<Availability>(availabilityPath(available)));
    });
  }

  return <>
    <header className="topbar"><a className="brand" href="#"><span className="brand-icon" aria-hidden="true">▦</span> roomline<span className="brand-dot">.</span></a><nav aria-label="Main"><a href="#find">Find a room</a><a href="#reservations">Reservations</a><a href="#rooms">Rooms</a></nav><span className="office"><span aria-hidden="true">●</span> Lima office</span></header>
    <main>
      <div className="intro"><div><p className="eyebrow">SPACE FOR GOOD WORK</p><h1>A room for every idea.</h1><p className="subtitle">Find your space, bring your team, make things happen.</p></div><div className="hours"><span className="hours-icon" aria-hidden="true">◷</span><div><strong>Room-specific hours</strong><span>America/Lima (UTC−05:00)</span></div></div></div>
      <div className="feedback" aria-live="polite"><div role="status">{pending ? 'Loading…' : message}</div>{error && <div role="alert">{error}</div>}</div>
      <section id="find" className="card search-card" aria-labelledby="find-heading">
        <div className="section-heading"><div><p className="eyebrow">01 / PLAN YOUR MEETING</p><h2 id="find-heading">Find a room</h2></div><span className="note">15 minutes to 4 hours</span></div>
        <form onSubmit={find} className="search-form">
          <label>Date<input type="date" name="date" defaultValue={day} min="2000-01-01" max="2099-12-31" required /></label>
          <label>Start time<input type="time" name="start" defaultValue="10:00" min="06:00" max="21:45" step="900" required /></label>
          <label>End time<input type="time" name="end" defaultValue="10:30" min="06:15" max="22:00" step="900" required /></label>
          <label>Attendees<input type="number" name="attendees" defaultValue="4" min="1" step="1" required /></label>
          <button disabled={pending}>Find rooms <span aria-hidden="true">↗</span></button>
        </form>
        {available && <div className="results"><p className="result-summary">{available.rooms.length ? `Available on ${available.date} · ${available.start}–${available.end} · ${available.attendees} attendees` : 'No rooms available. Try another time or attendee count.'}</p>
          {available.rooms.length > 0 && <div className="table-scroll"><table><caption className="sr-only">Available rooms</caption><thead><tr><th>Room</th><th>Capacity</th><th><span className="sr-only">Booking</span></th></tr></thead><tbody>{available.rooms.map(room => <tr key={room.id}><td><strong>{room.name}</strong><span className="room-id">{room.id}</span></td><td>{room.capacity} people</td><td className="action-cell"><button className="secondary" type="button" aria-label={`Book ${room.name}`} disabled={pending} onClick={() => setSelection({ room, search: { date: available.date, start: available.start, end: available.end, attendees: available.attendees } })}>Book <span aria-hidden="true">→</span></button></td></tr>)}</tbody></table></div>}
        </div>}
        {selection && <form className="booking-form" onSubmit={book}><div><p className="eyebrow">YOUR MEETING</p><h3>{selection.room.name}</h3><p>{selection.search.date} · {selection.search.start}–{selection.search.end} · {selection.search.attendees} attendees</p></div><label>Title<input ref={titleInput} name="title" maxLength={120} placeholder="e.g. Project kickoff" required /></label><button disabled={pending}>Confirm booking</button><button type="button" className="text-button" disabled={pending} onClick={() => setSelection(null)}>Dismiss</button></form>}
      </section>
      <section id="reservations" className="card" aria-labelledby="reservations-heading">
        <div className="section-heading"><div><p className="eyebrow">02 / THE DAY AT A GLANCE</p><h2 id="reservations-heading">Reservations</h2></div><span className="tag">Office schedule</span></div>
        <form className="inline-form" onSubmit={show}><label>Reservations date<input type="date" name="date" value={reservationDate} onChange={event => setReservationDate(event.target.value)} min="2000-01-01" max="2099-12-31" required /></label><button className="secondary" disabled={pending}>Show reservations</button></form>
        {reservations === null ? <div className="empty"><span aria-hidden="true">▤</span><p>Your day, all in one place.</p><small>Choose a date to see booked and cancelled meetings.</small></div> : reservations.length === 0 ? <div className="empty"><p>No reservations on {shownDate}.</p><small>A clear calendar. A fresh start.</small></div> : <div className="table-scroll"><table><caption className="sr-only">Reservations on {shownDate}</caption><thead><tr><th>Room</th><th>Date</th><th>Start</th><th>End</th><th>Title</th><th>Attendees</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead><tbody>{reservations.map(row => <tr key={row.id}><td><strong>{rooms.find(room => room.id === row.room_id)?.name || row.room_id}</strong></td><td className="time">{row.date}</td><td className="time">{row.start}</td><td className="time">{row.end}</td><td>{row.title}</td><td>{row.attendees}</td><td><span className={`badge ${row.status}`}>{row.status}</span></td><td className="action-cell">{row.status === 'active' && <><button className="text-button" disabled={pending} aria-label={`Reschedule ${row.title}`} onClick={() => setEditing(row)}>Reschedule</button><button className="text-button cancel" disabled={pending} aria-label={`Cancel ${row.title}`} onClick={() => cancel(row)}>Cancel</button></>}</td></tr>)}</tbody></table></div>}
        {editing && <form key={editing.id} className="booking-form" onSubmit={reschedule}><div><p className="eyebrow">RESCHEDULE MEETING</p><h3>{editing.title}</h3></div><label>New date<input ref={newDateInput} type="date" name="date" defaultValue={editing.date} min="2000-01-01" max="2099-12-31" required /></label><label>New start time<input type="time" name="start" defaultValue={editing.start} min="06:00" max="21:45" step="900" required /></label><label>New end time<input type="time" name="end" defaultValue={editing.end} min="06:15" max="22:00" step="900" required /></label><button disabled={pending}>Confirm reschedule</button><button type="button" className="text-button" disabled={pending} onClick={() => setEditing(null)}>Dismiss</button></form>}
      </section>
      <section id="rooms" className="card" aria-labelledby="rooms-heading">
        <div className="section-heading"><div><p className="eyebrow">03 / OUR SPACES</p><h2 id="rooms-heading">Rooms <span className="count">{rooms.length}</span></h2></div><span className="note">A space for every team size</span></div>
        <div className="rooms-layout"><div className="table-scroll"><table><caption className="sr-only">Registered rooms</caption><thead><tr><th>ID</th><th>Name</th><th>Capacity</th></tr></thead><tbody>{rooms.map(room => <tr key={room.id}><td className="room-code">{room.id}</td><td><strong>{room.name}</strong></td><td>{room.capacity} people</td></tr>)}</tbody></table></div>
        <form className="register-form" onSubmit={register}><h3>Make room for more.</h3><p>Add a meeting space to your office.</p><label>Room ID<input name="id" minLength={2} maxLength={32} pattern="[a-z0-9]+(-[a-z0-9]+)*" placeholder="e.g. pacifico" required /></label><label>Name<input name="name" maxLength={80} placeholder="e.g. Pacífico" required /></label><label>Capacity<input type="number" name="capacity" min="1" max="200" step="1" placeholder="Number of people" required /></label><button disabled={pending}>Register room <span aria-hidden="true">+</span></button></form></div>
      </section>
      <section id="schedule" className="card" aria-labelledby="schedule-heading">
        <div className="section-heading"><div><p className="eyebrow">04 / OPENING HOURS</p><h2 id="schedule-heading">Room schedule</h2></div><span className="note">Weekly hours and calendar exceptions</span></div>
        <form className="inline-form" onSubmit={showSchedule}><div className="schedule-field"><label htmlFor="schedule-room">Schedule room</label><select id="schedule-room" name="room" value={scheduleRoom || rooms[0]?.id || ''} onChange={event => { setScheduleRoom(event.target.value); setSchedule(null); setExceptions([]); }} required>{rooms.map(room => <option key={room.id} value={room.id}>{room.name}</option>)}</select></div><button className="secondary" disabled={pending || rooms.length === 0}>Show schedule</button></form>
        {schedule && <><div className="table-scroll"><table><caption className="sr-only">Weekly opening hours</caption><thead><tr><th>Weekday</th><th>Opening intervals</th></tr></thead><tbody>{weekdays.map(day => <tr key={day}><th scope="row" className="weekday">{day[0].toUpperCase() + day.slice(1)}</th><td>{openingText(schedule.weekly[day])}</td></tr>)}</tbody></table></div>
          <h3 className="exceptions-heading">Exceptions</h3><p className="result-summary">Override this room’s weekly hours on a date. Leave opening empty to close the room.</p>
          <form className="exception-form" onSubmit={saveException}><label>Exception date<input type="date" name="date" defaultValue={day} min="2000-01-01" max="2099-12-31" required /></label><label>Exception opening<input type="text" name="opening" placeholder="09:00-12:00, 14:00-18:00" /></label><button disabled={pending}>Save exception</button></form>
          {exceptions.length > 0 && <div className="table-scroll"><table><caption className="sr-only">Calendar exceptions</caption><thead><tr><th>Date</th><th>Opening intervals</th></tr></thead><tbody>{exceptions.map(item => <tr key={item.date}><td>{item.date}</td><td>{openingText(item.intervals)}</td></tr>)}</tbody></table></div>}
        </>}
      </section>
      <footer><span>roomline<span className="brand-dot">.</span> <span className="footer-note">A little less logistics. A little more teamwork.</span></span><span>Office time · Lima, Peru</span></footer>
    </main>
  </>;
}

createRoot(document.getElementById('root')!).render(<App />);
