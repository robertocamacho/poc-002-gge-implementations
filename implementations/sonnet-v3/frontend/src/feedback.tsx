import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { text } from "./i18n";

interface FeedbackState {
  status: string;
  error: string | null;
}

interface Feedback {
  /** Show a result message in the status region. */
  say: (message: string) => void;
  /**
   * Run a request: shows "Loading" while any request is pending and the server message in the
   * alert region on failure. Resolves to `undefined` after a failure so the page stays usable.
   */
  track: <T>(
    action: () => Promise<T>,
    options?: { silent?: boolean },
  ) => Promise<T | undefined>;
}

const FeedbackContext = createContext<Feedback | null>(null);

export function useFeedback(): Feedback {
  const feedback = useContext(FeedbackContext);
  if (feedback === null) {
    throw new Error("useFeedback must be used inside FeedbackProvider");
  }
  return feedback;
}

/** Owns the page's single `status` and `alert` regions. */
export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<FeedbackState>({
    status: "",
    error: null,
  });

  const say = useCallback((message: string) => {
    setState({ status: message, error: null });
  }, []);

  const pending = useRef(0);

  const track = useCallback(
    async <T,>(action: () => Promise<T>, options?: { silent?: boolean }) => {
      pending.current += 1;
      if (!options?.silent) {
        setState({ status: text.loading, error: null });
      }
      try {
        return await action();
      } catch (failure) {
        const message =
          failure instanceof Error ? failure.message : text.unreachable;
        setState({ status: "", error: message });
        return undefined;
      } finally {
        pending.current -= 1;
        // Clear "Loading" once nothing is pending, but never overwrite a newer message.
        if (pending.current === 0) {
          setState((current) =>
            current.status === text.loading
              ? { ...current, status: "" }
              : current,
          );
        }
      }
    },
    [],
  );

  const feedback = useMemo(() => ({ say, track }), [say, track]);

  return (
    <FeedbackContext.Provider value={feedback}>
      <div role="status">{state.status}</div>
      {state.error !== null && <div role="alert">{state.error}</div>}
      {children}
    </FeedbackContext.Provider>
  );
}
