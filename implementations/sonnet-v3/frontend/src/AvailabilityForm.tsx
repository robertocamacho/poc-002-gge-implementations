import { useState, type FormEvent } from "react";
import type { AvailabilityQuery } from "./api";
import { Field } from "./Field";
import { text } from "./i18n";

interface AvailabilityFormProps {
  onSearch: (query: AvailabilityQuery) => void;
}

export function AvailabilityForm({ onSearch }: AvailabilityFormProps) {
  const [date, setDate] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [attendees, setAttendees] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    onSearch({ date, start, end, attendees });
  }

  return (
    <form onSubmit={submit}>
      <Field
        label={text.dateLabel}
        value={date}
        onChange={setDate}
        placeholder="YYYY-MM-DD"
      />
      <Field
        label={text.startLabel}
        value={start}
        onChange={setStart}
        placeholder="HH:MM"
      />
      <Field
        label={text.endLabel}
        value={end}
        onChange={setEnd}
        placeholder="HH:MM"
      />
      <Field
        label={text.attendeesLabel}
        value={attendees}
        onChange={setAttendees}
        inputMode="numeric"
      />
      <button type="submit">{text.findRooms}</button>
    </form>
  );
}
