import { useEffect, useRef, useState, type FormEvent } from "react";
import type { Reservation, ReservationChange } from "./api";
import { Field } from "./Field";
import { text } from "./i18n";

interface RescheduleFormProps {
  reservation: Reservation;
  onSubmit: (change: ReservationChange) => void;
}

/** Asks for the new date and times, starting from the current ones; focus moves to the first. */
export function RescheduleForm({ reservation, onSubmit }: RescheduleFormProps) {
  const [date, setDate] = useState(reservation.date);
  const [start, setStart] = useState(reservation.start);
  const [end, setEnd] = useState(reservation.end);
  const dateInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    dateInput.current?.focus();
  }, []);

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit({ date, start, end });
  }

  return (
    <form onSubmit={submit}>
      <fieldset>
        <legend>{text.rescheduleDetails(reservation.title)}</legend>
        <Field
          label={text.newDateLabel}
          value={date}
          onChange={setDate}
          placeholder="YYYY-MM-DD"
          inputRef={dateInput}
        />
        <Field
          label={text.newStartLabel}
          value={start}
          onChange={setStart}
          placeholder="HH:MM"
        />
        <Field
          label={text.newEndLabel}
          value={end}
          onChange={setEnd}
          placeholder="HH:MM"
        />
        <button type="submit">{text.confirmReschedule}</button>
      </fieldset>
    </form>
  );
}
