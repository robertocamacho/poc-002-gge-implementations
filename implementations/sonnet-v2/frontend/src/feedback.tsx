import { createContext, useContext } from "react";

export interface Feedback {
  /** Announce a pending request and clear the previous error. */
  begin: () => void;
  /** Replace the status text (empty string clears it). */
  succeed: (message: string) => void;
  /** Show an API or network error. */
  fail: (error: unknown) => void;
}

export const FeedbackContext = createContext<Feedback | null>(null);

export function useFeedback(): Feedback {
  const value = useContext(FeedbackContext);
  if (value === null) throw new Error("FeedbackContext is missing");
  return value;
}

export function messageOf(error: unknown): string {
  return error instanceof Error && error.message !== ""
    ? error.message
    : "Something went wrong. Please try again.";
}
