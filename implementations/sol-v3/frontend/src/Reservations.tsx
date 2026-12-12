import { useState, type FormEvent } from "react";
import type {
  Reservation,
  Reschedule,
  Reservations as ReservationList,
} from "./contract";
import { formValues, request } from "./api";
import { RescheduleForm } from "./RescheduleForm";
import { en } from "./en";
import { Feedback, Field, useFeedback } from "./shared";

export function Reservations() {
  const [reservations, setReservations] = useState<Reservation[] | null>(null);
  const state = useFeedback();
  const [selected, setSelected] = useState<Reservation | null>(null);
  function show(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = formValues(event.currentTarget);
    setReservations(null);
    setSelected(null);
    void state.run(async () => {
      setReservations(
        (
          await request<ReservationList>(
            `/reservations?${new URLSearchParams(values)}`,
          )
        ).reservations,
      );
    });
  }
  function cancel(reservation: Reservation) {
    void state.run(async () => {
      const updated = await request<Reservation>(
        `/reservations/${encodeURIComponent(reservation.id)}/cancel`,
        {},
      );
      setReservations(
        (current) =>
          current?.map((item) => (item.id === updated.id ? updated : item)) ??
          null,
      );
    }, en.cancelled);
  }
  function reschedule(values: Reschedule) {
    if (!selected) return;
    void state.run(async () => {
      const updated = await request<Reservation>(
        `/reservations/${encodeURIComponent(selected.id)}`,
        values,
        "PATCH",
      );
      setReservations(
        (current) =>
          current?.map((item) => (item.id === updated.id ? updated : item)) ??
          null,
      );
      setSelected(null);
    }, en.rescheduled);
  }
  return (
    <section aria-labelledby="reservations-heading">
      <div className="section-heading">
        <span className="step">03</span>
        <div>
          <h2 id="reservations-heading">{en.reservations}</h2>
          <p>{en.reservationsIntro}</p>
        </div>
      </div>
      <form onSubmit={show}>
        <fieldset disabled={state.pending} className="form-grid date-grid">
          <Field
            label={en.reservationsDate}
            name="date"
            type="date"
            min="2000-01-01"
            max="2099-12-31"
            defaultValue="2027-03-15"
          />
          <button type="submit">{en.show}</button>
        </fieldset>
      </form>
      {reservations === null && <p className="hint">{en.reservationHint}</p>}
      {reservations &&
        (reservations.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>{en.date}</th>
                  <th>{en.room}</th>
                  <th>{en.start}</th>
                  <th>{en.end}</th>
                  <th>{en.title}</th>
                  <th>{en.attendees}</th>
                  <th>{en.status}</th>
                  <th>
                    <span className="sr-only">{en.cancel}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {reservations.map((item) => (
                  <tr key={item.id}>
                    <td>{item.date}</td>
                    <td>{item.room_id}</td>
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
                            disabled={state.pending}
                            className="secondary"
                            aria-label={`${en.reschedule} ${item.title}`}
                            onClick={() => setSelected(item)}
                          >
                            {en.reschedule}
                          </button>
                          <button
                            disabled={state.pending}
                            className="secondary cancel"
                            aria-label={`${en.cancel} ${item.title}`}
                            onClick={() => cancel(item)}
                          >
                            {en.cancel}
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p role="status" className="hint">
            {en.noReservations}
          </p>
        ))}
      {selected && (
        <RescheduleForm
          key={selected.id}
          reservation={selected}
          pending={state.pending}
          confirm={reschedule}
        />
      )}
      <Feedback state={state} />
    </section>
  );
}
