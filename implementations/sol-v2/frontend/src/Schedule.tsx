import { useState } from "react";
import type { FormEvent } from "react";
import { api } from "./api";
import type {
  Room,
  OpeningInterval,
  RoomSchedule,
  CalendarException,
} from "./api";
import Field from "./Field";

interface Props {
  rooms: Room[];
  pending: boolean;
  run: (action: () => Promise<void>) => Promise<void>;
  onStatus: (message: string) => void;
  onOpeningChange: () => void;
}

function describe(intervals: OpeningInterval[]) {
  return intervals.length
    ? intervals.map((item) => `${item.start}–${item.end}`).join(", ")
    : "Closed";
}

function parseOpening(text: string): OpeningInterval[] {
  if (!text.trim()) return [];
  return text.split(",").map((part) => {
    const match = /^(\d{2}:\d{2})\s*-\s*(\d{2}:\d{2})$/.exec(part.trim());
    if (!match)
      throw new Error(
        "Enter opening intervals as HH:MM-HH:MM, separated by commas, or leave empty for closed.",
      );
    return { start: match[1], end: match[2] };
  });
}

export default function Schedule({
  rooms,
  pending,
  run,
  onStatus,
  onOpeningChange,
}: Props) {
  const [selected, setSelected] = useState("");
  const roomId = selected || rooms[0]?.id || "";
  const [schedule, setSchedule] = useState<RoomSchedule | null>(null);
  const [exceptions, setExceptions] = useState<CalendarException[] | null>(
    null,
  );
  const [date, setDate] = useState("2027-03-17");
  const [opening, setOpening] = useState("");

  async function loadExceptions() {
    const result = await api<{
      room_id: string;
      exceptions: CalendarException[];
    }>(`/rooms/${roomId}/exceptions`);
    setExceptions(result.exceptions);
  }

  function show(event: FormEvent) {
    event.preventDefault();
    setSelected(roomId);
    void run(async () => {
      const [result, exceptionResult] = await Promise.all([
        api<RoomSchedule>(`/rooms/${roomId}/schedule`),
        api<{ exceptions: CalendarException[] }>(`/rooms/${roomId}/exceptions`),
      ]);
      setSchedule(result);
      setExceptions(exceptionResult.exceptions);
      onStatus("Schedule loaded.");
    });
  }

  function save(event: FormEvent) {
    event.preventDefault();
    setSelected(roomId);
    void run(async () => {
      await api<CalendarException>(
        `/rooms/${roomId}/exceptions/${date}`,
        { intervals: parseOpening(opening) },
        "PUT",
      );
      onOpeningChange();
      await loadExceptions();
      onStatus(`Saved exception for ${date}.`);
    });
  }

  function remove(exception: CalendarException) {
    void run(async () => {
      await api<void>(
        `/rooms/${roomId}/exceptions/${exception.date}`,
        undefined,
        "DELETE",
      );
      onOpeningChange();
      await loadExceptions();
      onStatus(`Removed exception for ${exception.date}.`);
    });
  }

  return (
    <section className="panel" aria-labelledby="schedule-heading">
      <div className="section-head">
        <div>
          <p className="eyebrow">04 / OPENING HOURS</p>
          <h2 id="schedule-heading">Room schedule</h2>
        </div>
        <span className="hint">Weekly hours and calendar exceptions</span>
      </div>
      <form onSubmit={show} className="inline-form">
        <Field label="Schedule room">
          <select
            required
            value={roomId}
            disabled={pending}
            onChange={(event) => {
              setSelected(event.target.value);
              setSchedule(null);
              setExceptions(null);
              setOpening("");
            }}
          >
            {rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {room.name}
              </option>
            ))}
          </select>
        </Field>
        <button disabled={pending || !roomId} className="secondary">
          Show schedule
        </button>
      </form>
      {schedule && (
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Weekly schedule</caption>
            <thead>
              <tr>
                <th>Weekday</th>
                <th>Opening intervals</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(schedule.weekly).map(([day, intervals]) => (
                <tr key={day}>
                  <td className="weekday">{day}</td>
                  <td>{describe(intervals)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <h3 className="exception-heading">Exceptions</h3>
      <p className="hint">
        An exception replaces the selected room’s hours for one date. Leave
        opening empty to close the room.
      </p>
      <form onSubmit={save} className="exception-form">
        <Field label="Exception date">
          <input
            type="date"
            required
            min="2000-01-01"
            max="2099-12-31"
            value={date}
            onChange={(event) => setDate(event.target.value)}
          />
        </Field>
        <Field label="Exception opening">
          <input
            type="text"
            placeholder="09:00-12:00, 14:00-18:00"
            value={opening}
            onChange={(event) => setOpening(event.target.value)}
          />
        </Field>
        <button disabled={pending || !roomId}>Save exception</button>
      </form>
      {exceptions !== null &&
        (exceptions.length === 0 ? (
          <p className="placeholder">No exceptions for this room.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <caption className="sr-only">Calendar exceptions</caption>
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Opening intervals</th>
                  <th>
                    <span className="sr-only">Action</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {exceptions.map((item) => (
                  <tr key={item.date}>
                    <td>{item.date}</td>
                    <td>{describe(item.intervals)}</td>
                    <td>
                      <button
                        type="button"
                        className="text-button"
                        disabled={pending}
                        aria-label={`Remove exception ${item.date}`}
                        onClick={() => remove(item)}
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
    </section>
  );
}
