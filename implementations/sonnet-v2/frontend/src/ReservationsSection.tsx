import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import {
  cancelReservation,
  listReservations,
  rescheduleReservation,
} from "./api";
import { useFeedback } from "./feedback";
import type { Reservation, Room } from "./types";

interface Props {
  rooms: Room[];
  /** Changes whenever a reservation was created elsewhere, so the list can refresh. */
  refreshToken: number;
}

export function ReservationsSection({ rooms, refreshToken }: Props) {
  const feedback = useFeedback();
  const [date, setDate] = useState("");
  const [shown, setShown] = useState<{
    date: string;
    items: Reservation[];
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<Reservation | null>(null);
  const [newDate, setNewDate] = useState("");
  const [newStart, setNewStart] = useState("");
  const [newEnd, setNewEnd] = useState("");
  const shownDate = useRef<string | null>(null);

  useEffect(() => {
    shownDate.current = shown?.date ?? null;
  }, [shown]);

  const roomName = (id: string) =>
    rooms.find((room) => room.id === id)?.name ?? id;

  const refresh = useCallback(async () => {
    const current = shownDate.current;
    if (current === null) return;
    try {
      setShown({ date: current, items: await listReservations(current) });
    } catch {
      /* the list stays as it was; an explicit action reports errors */
    }
  }, []);

  useEffect(() => {
    if (refreshToken > 0) void refresh();
  }, [refreshToken, refresh]);

  async function show(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    feedback.begin();
    try {
      const items = await listReservations(date);
      setShown({ date, items });
      feedback.succeed(
        items.length === 0 ? "No reservations on this date." : "",
      );
    } catch (error) {
      feedback.fail(error);
    } finally {
      setBusy(false);
    }
  }

  async function cancel(item: Reservation) {
    feedback.begin();
    try {
      const updated = await cancelReservation(item.id);
      setShown((current) =>
        current
          ? {
              ...current,
              items: current.items.map((r) =>
                r.id === updated.id ? updated : r,
              ),
            }
          : current,
      );
      feedback.succeed("Cancellation saved.");
    } catch (error) {
      feedback.fail(error);
    }
  }

  function openReschedule(item: Reservation) {
    setEditing(item);
    setNewDate(item.date);
    setNewStart(item.start);
    setNewEnd(item.end);
  }

  async function reschedule(event: FormEvent) {
    event.preventDefault();
    if (editing === null) return;
    feedback.begin();
    try {
      const updated = await rescheduleReservation(editing.id, {
        date: newDate,
        start: newStart,
        end: newEnd,
      });
      setShown((current) =>
        current
          ? {
              ...current,
              items: current.items.map((r) =>
                r.id === updated.id ? updated : r,
              ),
            }
          : current,
      );
      setEditing(null);
      feedback.succeed("Rescheduled.");
    } catch (error) {
      feedback.fail(error);
    }
  }

  return (
    <section>
      <h2>Reservations</h2>
      <form onSubmit={(event) => void show(event)} noValidate>
        <label>
          Reservations date
          <input
            value={date}
            onChange={(e) => setDate(e.target.value)}
            placeholder="YYYY-MM-DD"
          />
        </label>
        <button type="submit" disabled={busy}>
          Show reservations
        </button>
      </form>
      {shown && shown.items.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">Room</th>
              <th scope="col">Start</th>
              <th scope="col">End</th>
              <th scope="col">Title</th>
              <th scope="col">Attendees</th>
              <th scope="col">Status</th>
              <th scope="col">Action</th>
            </tr>
          </thead>
          <tbody>
            {shown.items.map((item) => (
              <tr key={item.id}>
                <td>{roomName(item.room_id)}</td>
                <td>{item.start}</td>
                <td>{item.end}</td>
                <td>{item.title}</td>
                <td>{item.attendees}</td>
                <td>{item.status}</td>
                <td>
                  {item.status === "active" && (
                    <>
                      <button
                        type="button"
                        aria-label={`Cancel ${item.title}`}
                        onClick={() => void cancel(item)}
                      >
                        Cancel
                      </button>{" "}
                      <button
                        type="button"
                        aria-label={`Reschedule ${item.title}`}
                        onClick={() => openReschedule(item)}
                      >
                        Reschedule
                      </button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {editing !== null && (
        <form onSubmit={(event) => void reschedule(event)} noValidate>
          <p>Reschedule {editing.title}</p>
          <label>
            New date
            <input
              value={newDate}
              onChange={(e) => setNewDate(e.target.value)}
              placeholder="YYYY-MM-DD"
            />
          </label>
          <label>
            New start time
            <input
              value={newStart}
              onChange={(e) => setNewStart(e.target.value)}
              placeholder="HH:MM"
            />
          </label>
          <label>
            New end time
            <input
              value={newEnd}
              onChange={(e) => setNewEnd(e.target.value)}
              placeholder="HH:MM"
            />
          </label>
          <button type="submit">Confirm reschedule</button>
        </form>
      )}
    </section>
  );
}
