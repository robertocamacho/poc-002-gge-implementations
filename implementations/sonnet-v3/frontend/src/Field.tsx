import { useId, type Ref } from "react";

interface FieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  inputMode?: "numeric" | "text";
  inputRef?: Ref<HTMLInputElement>;
}

/** A labelled text input; the visible label is the accessible name. */
export function Field({
  label,
  value,
  onChange,
  placeholder,
  inputMode,
  inputRef,
}: FieldProps) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        ref={inputRef}
        type="text"
        autoComplete="off"
        value={value}
        placeholder={placeholder}
        inputMode={inputMode}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      />
    </div>
  );
}
