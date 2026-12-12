import { useCallback, useEffect, useMemo, useState } from "react";
import { listRooms } from "./api";
import { FindRoomSection } from "./FindRoomSection";
import { FeedbackContext, messageOf } from "./feedback";
import type { Feedback } from "./feedback";
import { ReservationsSection } from "./ReservationsSection";
import { RoomsSection } from "./RoomsSection";
import { ScheduleSection } from "./ScheduleSection";
import type { Room } from "./types";

export function App() {
  const [rooms, setRooms] = useState<Room[]>([]);
  const [status, setStatus] = useState("Loading…");
  const [error, setError] = useState<string | null>(null);
  const [refreshToken, setRefreshToken] = useState(0);

  const feedback = useMemo<Feedback>(
    () => ({
      begin: () => {
        setError(null);
        setStatus("Loading…");
      },
      succeed: (message) => setStatus(message),
      fail: (failure) => {
        setStatus("");
        setError(messageOf(failure));
      },
    }),
    [],
  );

  const reloadRooms = useCallback(async () => {
    setRooms(await listRooms());
  }, []);

  useEffect(() => {
    let current = true;
    listRooms().then(
      (loaded) => {
        if (!current) return;
        setRooms(loaded);
        feedback.succeed("");
      },
      (failure: unknown) => {
        if (current) feedback.fail(failure);
      },
    );
    return () => {
      current = false;
    };
  }, [feedback]);

  return (
    <FeedbackContext.Provider value={feedback}>
      <main>
        <h1>Meeting rooms</h1>
        <div role="status">{status}</div>
        {error !== null && <div role="alert">{error}</div>}
        <RoomsSection rooms={rooms} onRegistered={reloadRooms} />
        <FindRoomSection onBooked={() => setRefreshToken((n) => n + 1)} />
        <ScheduleSection rooms={rooms} />
        <ReservationsSection rooms={rooms} refreshToken={refreshToken} />
      </main>
    </FeedbackContext.Provider>
  );
}
