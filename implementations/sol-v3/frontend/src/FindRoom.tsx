import { useState, type FormEvent } from "react";
import type { Availability, Reservation, Room, Search } from "./contract";
import { formValues, request } from "./api";
import { en } from "./en";
import { Feedback, Field, useFeedback } from "./shared";

export function FindRoom() {
  const [result, setResult] = useState<Availability | null>(null);
  const [selected, setSelected] = useState<Room | null>(null);
  const state = useFeedback();

  function find(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = formValues(event.currentTarget);
    setSelected(null);
    setResult(null);
    void state.run(async () => {
      setResult(
        await request<Availability>(
          `/availability?${new URLSearchParams(values)}`,
        ),
      );
    });
  }

  function book(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || !result) return;
    const { date, start, end, attendees } = result;
    const search: Search = { date, start, end, attendees };
    const values = formValues(event.currentTarget);
    void state.run(async () => {
      await request<Reservation>("/reservations", {
        ...search,
        room_id: selected.id,
        title: values.title,
      });
      setResult({
        ...result,
        rooms: result.rooms.filter((room) => room.id !== selected.id),
      });
      setSelected(null);
    }, en.booked);
  }

  return (
    <section aria-labelledby="find-heading" className="find-section">
      <div className="section-heading">
        <span className="step">02</span>
        <div>
          <h2 id="find-heading">{en.find}</h2>
          <p>{en.findIntro}</p>
        </div>
      </div>
      <form onSubmit={find}>
        <fieldset disabled={state.pending} className="form-grid search-grid">
          <Field
            label={en.date}
            name="date"
            type="date"
            min="2000-01-01"
            max="2099-12-31"
            defaultValue="2027-03-15"
          />
          <Field
            label={en.start}
            name="start"
            type="time"
            step={900}
            min="06:00"
            max="21:45"
            defaultValue="09:00"
          />
          <Field
            label={en.end}
            name="end"
            type="time"
            step={900}
            min="06:15"
            max="22:00"
            defaultValue="10:00"
          />
          <Field
            label={en.attendees}
            name="attendees"
            type="number"
            min={1}
            step={1}
            defaultValue={4}
          />
          <button type="submit">{en.findRooms}</button>
        </fieldset>
      </form>
      {!result && <p className="hint">{en.searchHint}</p>}
      {result &&
        (result.rooms.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>{en.name}</th>
                  <th>{en.capacity}</th>
                  <th>
                    <span className="sr-only">{en.book}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {result.rooms.map((room) => (
                  <tr key={room.id}>
                    <td>{room.name}</td>
                    <td>{room.capacity}</td>
                    <td>
                      <button
                        className="secondary"
                        disabled={state.pending}
                        aria-label={`${en.book} ${room.name}`}
                        onClick={() => setSelected(room)}
                      >
                        {en.book} →
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p role="status" className="hint">
            {en.noRooms}
          </p>
        ))}
      {selected && (
        <form onSubmit={book} className="booking-form">
          <p>
            {en.bookingFor} <strong>{selected.name}</strong> · {result?.date},{" "}
            {result?.start}–{result?.end}
          </p>
          <fieldset disabled={state.pending} className="form-grid booking-grid">
            <Field label={en.title} name="title" maxLength={120} autoFocus />
            <button type="submit">{en.confirm}</button>
          </fieldset>
        </form>
      )}
      <Feedback state={state} />
    </section>
  );
}
