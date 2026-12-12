import { useEffect, useRef, type FormEvent } from "react";
import type { Room } from "./api";
import { Field } from "./Field";
import { text } from "./i18n";

interface BookingFormProps {
  room: Room;
  title: string;
  onTitleChange: (title: string) => void;
  onSubmit: (event: FormEvent) => void;
}

/** Asks for the title of the booking; focus moves to it so the flow works by keyboard alone. */
export function BookingForm({
  room,
  title,
  onTitleChange,
  onSubmit,
}: BookingFormProps) {
  const titleInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    titleInput.current?.focus();
  }, [room]);

  return (
    <form onSubmit={onSubmit}>
      <fieldset>
        <legend>{text.bookingDetails(room.name)}</legend>
        <Field
          label={text.titleLabel}
          value={title}
          onChange={onTitleChange}
          inputRef={titleInput}
        />
        <button type="submit">{text.confirmBooking}</button>
      </fieldset>
    </form>
  );
}
