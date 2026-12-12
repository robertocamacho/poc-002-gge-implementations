import { useCallback, useState, type InputHTMLAttributes } from "react";
import { en } from "./en";

export function useFeedback() {
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const run = useCallback(async (work: () => Promise<void>, success = "") => {
    setPending(true);
    setMessage("");
    setError("");
    try {
      await work();
      setMessage(success);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : en.unexpectedError);
    } finally {
      setPending(false);
    }
  }, []);
  return { pending, message, error, run };
}

export type FeedbackState = ReturnType<typeof useFeedback>;

export function Feedback({ state }: { state: FeedbackState }) {
  return (
    <>
      <div role="status">{state.pending ? en.loading : state.message}</div>
      {state.error && <div role="alert">{state.error}</div>}
    </>
  );
}

export function Field({
  label,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label>
      <span>{label}</span>
      <input required {...props} />
    </label>
  );
}
