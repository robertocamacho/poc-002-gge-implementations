import { useState, type FormEvent } from "react";
import { Field } from "./Field";
import { text } from "./i18n";

interface ExceptionFormProps {
  onSave: (date: string, opening: string) => void;
}

export function ExceptionForm({ onSave }: ExceptionFormProps) {
  const [date, setDate] = useState("");
  const [opening, setOpening] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    onSave(date, opening);
  }

  return (
    <form onSubmit={submit}>
      <Field
        label={text.exceptionDateLabel}
        value={date}
        onChange={setDate}
        placeholder="YYYY-MM-DD"
      />
      <Field
        label={text.exceptionOpeningLabel}
        value={opening}
        onChange={setOpening}
        placeholder={text.exceptionOpeningHint}
      />
      <button type="submit">{text.saveException}</button>
    </form>
  );
}
