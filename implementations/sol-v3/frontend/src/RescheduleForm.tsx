import type { FormEvent } from "react";
import type { Reservation, Reschedule } from "./contract";
import { formValues } from "./api";
import { en } from "./en";
import { Field } from "./shared";

export function RescheduleForm({
  reservation,
  pending,
  confirm,
}: {
  reservation: Reservation;
  pending: boolean;
  confirm: (values: Reschedule) => void;
}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = formValues(event.currentTarget);
    confirm({ date: values.date, start: values.start, end: values.end });
  }
  return (
    <form onSubmit={submit} className="booking-form">
      <p>
        {en.reschedule} {reservation.title}
      </p>
      <fieldset disabled={pending} className="form-grid">
        <Field
          label={en.newDate}
          name="date"
          type="date"
          min="2000-01-01"
          max="2099-12-31"
          defaultValue={reservation.date}
        />
        <Field
          label={en.newStart}
          name="start"
          type="time"
          step={900}
          min="06:00"
          max="21:45"
          defaultValue={reservation.start}
        />
        <Field
          label={en.newEnd}
          name="end"
          type="time"
          step={900}
          min="06:15"
          max="22:00"
          defaultValue={reservation.end}
        />
        <button>{en.confirmReschedule}</button>
      </fieldset>
    </form>
  );
}
