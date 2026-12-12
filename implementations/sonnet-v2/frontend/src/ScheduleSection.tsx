import { useState } from "react";
import type { FormEvent } from "react";
import { getSchedule, listExceptions, saveException } from "./api";
import { useFeedback } from "./feedback";
import type { CalendarException, Room, WeeklySchedule } from "./types";
import { WEEKDAYS } from "./types";
import { describeIntervals, parseOpening } from "./util";

interface Props {
  rooms: Room[];
}

interface Shown {
  roomId: string;
  weekly: WeeklySchedule;
  exceptions: CalendarException[];
}

function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function ScheduleSection({ rooms }: Props) {
  const feedback = useFeedback();
  const [chosen, setChosen] = useState("");
  const [shown, setShown] = useState<Shown | null>(null);
  const [date, setDate] = useState("");
  const [opening, setOpening] = useState("");
  const [busy, setBusy] = useState(false);

  const roomId = chosen || rooms[0]?.id || "";

  async function load(id: string): Promise<void> {
    const [weekly, exceptions] = await Promise.all([
      getSchedule(id),
      listExceptions(id),
    ]);
    setShown({ roomId: id, weekly, exceptions });
  }

  async function show(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    feedback.begin();
    try {
      await load(roomId);
      feedback.succeed("");
    } catch (error) {
      feedback.fail(error);
    } finally {
      setBusy(false);
    }
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    feedback.begin();
    const intervals = parseOpening(opening);
    if (intervals === null) {
      feedback.fail(
        new Error(
          "The exception opening must look like 09:00-12:00, 14:00-18:00, or be empty for closed.",
        ),
      );
      return;
    }
    setBusy(true);
    try {
      await saveException(roomId, date, intervals);
      await load(roomId);
      feedback.succeed("Exception saved.");
    } catch (error) {
      feedback.fail(error);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Room schedule</h2>
      <form onSubmit={(event) => void show(event)} noValidate>
        <label>
          Schedule room
          <select value={roomId} onChange={(e) => setChosen(e.target.value)}>
            {rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {room.name}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" disabled={busy || roomId === ""}>
          Show schedule
        </button>
      </form>
      {shown && (
        <>
          <table>
            <caption>Weekly opening hours</caption>
            <thead>
              <tr>
                <th scope="col">Weekday</th>
                <th scope="col">Opening</th>
              </tr>
            </thead>
            <tbody>
              {WEEKDAYS.map((day) => (
                <tr key={day}>
                  <th scope="row">{capitalize(day)}</th>
                  <td>{describeIntervals(shown.weekly[day])}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {shown.exceptions.length > 0 && (
            <table>
              <caption>Exceptions</caption>
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Opening</th>
                </tr>
              </thead>
              <tbody>
                {shown.exceptions.map((exception) => (
                  <tr key={exception.date}>
                    <td>{exception.date}</td>
                    <td>{describeIntervals(exception.intervals)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
      <form onSubmit={(event) => void save(event)} noValidate>
        <label>
          Exception date
          <input
            value={date}
            onChange={(e) => setDate(e.target.value)}
            placeholder="YYYY-MM-DD"
          />
        </label>
        <label>
          Exception opening
          <input
            value={opening}
            onChange={(e) => setOpening(e.target.value)}
            placeholder="09:00-12:00, 14:00-18:00"
          />
        </label>
        <button type="submit" disabled={busy || roomId === ""}>
          Save exception
        </button>
      </form>
    </section>
  );
}
