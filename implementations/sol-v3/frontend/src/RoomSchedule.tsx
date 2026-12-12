import { useState, type FormEvent } from "react";
import type { Room, Schedule, CalendarException } from "./contract";
import { formValues, request } from "./api";
import { en } from "./en";
import { Feedback, Field, useFeedback } from "./shared";

export function RoomSchedule({ rooms }: { rooms: Room[] }) {
  const [roomId, setRoomId] = useState("");
  const [schedule, setSchedule] = useState<Schedule | null>(null);
  const state = useFeedback();
  const selected = roomId || rooms[0]?.id || "";

  function show(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void state.run(async () => {
      setSchedule(
        await request<Schedule>(
          `/rooms/${encodeURIComponent(selected)}/schedule`,
        ),
      );
    });
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = formValues(event.currentTarget);
    // Preserve malformed text for server validation rather than silently dropping it.
    const intervals =
      values.opening.trim() === ""
        ? []
        : values.opening.split(",").map((part) => {
            const endpoints = part.trim().split("-");
            return {
              start: endpoints[0]?.trim(),
              end: endpoints.slice(1).join("-").trim(),
            };
          });
    void state.run(async () => {
      await request<CalendarException>(
        `/rooms/${encodeURIComponent(selected)}/exceptions/${encodeURIComponent(values.date)}`,
        { intervals },
        "PUT",
      );
    }, en.exceptionSaved);
  }

  return (
    <div className="schedule-panel">
      <h2>{en.schedule}</h2>
      <form onSubmit={show}>
        <fieldset
          disabled={state.pending || rooms.length === 0}
          className="form-grid date-grid"
        >
          <label>
            <span>{en.scheduleRoom}</span>
            <select
              value={selected}
              onChange={(event) => {
                setRoomId(event.target.value);
                setSchedule(null);
              }}
            >
              {rooms.map((room) => (
                <option key={room.id} value={room.id}>
                  {room.name}
                </option>
              ))}
            </select>
          </label>
          <button>{en.showSchedule}</button>
        </fieldset>
      </form>
      {schedule && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{en.weekday}</th>
                <th>{en.opening}</th>
              </tr>
            </thead>
            <tbody>
              {(Object.keys(en.weekdays) as (keyof typeof en.weekdays)[]).map(
                (day) => (
                  <tr key={day}>
                    <td>{en.weekdays[day]}</td>
                    <td>
                      {schedule.weekly[day]
                        .map((interval) => `${interval.start}–${interval.end}`)
                        .join(", ") || en.closed}
                    </td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
        </div>
      )}
      <form onSubmit={save}>
        <p className="hint">{en.exceptionHint}</p>
        <fieldset
          disabled={state.pending || rooms.length === 0}
          className="form-grid exception-grid"
        >
          <Field
            label={en.exceptionDate}
            name="date"
            type="date"
            min="2000-01-01"
            max="2099-12-31"
            defaultValue="2027-03-17"
          />
          <Field label={en.exceptionOpening} name="opening" required={false} />
          <button>{en.saveException}</button>
        </fieldset>
      </form>
      <Feedback state={state} />
    </div>
  );
}
