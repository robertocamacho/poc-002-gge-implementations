import { useState, type FormEvent } from "react";
import { getSchedule, saveException, type Room, type Schedule } from "./api";
import { ExceptionForm } from "./ExceptionForm";
import { useFeedback } from "./feedback";
import { text } from "./i18n";
import { parseIntervals } from "./intervals";
import { WeeklyScheduleTable } from "./WeeklyScheduleTable";

interface ScheduleSectionProps {
  rooms: Room[];
}

export function ScheduleSection({ rooms }: ScheduleSectionProps) {
  const { say, track } = useFeedback();
  const [chosenId, setChosenId] = useState("");
  const [schedule, setSchedule] = useState<Schedule | null>(null);
  const roomId = chosenId || rooms[0]?.id || "";

  async function show(event: FormEvent) {
    event.preventDefault();
    const loaded = await track(() => getSchedule(roomId));
    if (loaded !== undefined) {
      setSchedule(loaded);
    }
  }

  async function save(date: string, opening: string) {
    const saved = await track(() =>
      saveException(roomId, date, parseIntervals(opening)),
    );
    if (saved !== undefined) {
      say(text.exceptionSaved);
    }
  }

  return (
    <section aria-labelledby="schedule-heading">
      <h2 id="schedule-heading">{text.scheduleHeading}</h2>
      <form onSubmit={(event) => void show(event)}>
        <div className="field">
          <label htmlFor="schedule-room">{text.scheduleRoomLabel}</label>
          <select
            id="schedule-room"
            value={roomId}
            onChange={(event) => {
              setChosenId(event.target.value);
              setSchedule(null);
            }}
          >
            {rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {room.name}
              </option>
            ))}
          </select>
        </div>
        <button type="submit">{text.showSchedule}</button>
      </form>
      {schedule !== null && <WeeklyScheduleTable schedule={schedule} />}
      <ExceptionForm onSave={(date, opening) => void save(date, opening)} />
    </section>
  );
}
