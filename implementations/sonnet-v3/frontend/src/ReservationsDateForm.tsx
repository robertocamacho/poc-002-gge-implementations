import { useState, type FormEvent } from "react";
import { Field } from "./Field";
import { text } from "./i18n";

interface ReservationsDateFormProps {
  onShow: (date: string) => void;
}

export function ReservationsDateForm({ onShow }: ReservationsDateFormProps) {
  const [date, setDate] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    onShow(date);
  }

  return (
    <form onSubmit={submit}>
      <Field
        label={text.reservationsDateLabel}
        value={date}
        onChange={setDate}
        placeholder="YYYY-MM-DD"
      />
      <button type="submit">{text.showReservations}</button>
    </form>
  );
}
