import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { createReservation, findRooms } from "./api";
import { useFeedback } from "./feedback";
import type { Criteria, Room } from "./types";
import { numberOrText } from "./util";

interface Props {
  onBooked: () => void;
}

interface Results {
  criteria: Criteria;
  rooms: Room[];
}

export function FindRoomSection({ onBooked }: Props) {
  const feedback = useFeedback();
  const [form, setForm] = useState<Criteria>({
    date: "",
    start: "",
    end: "",
    attendees: "",
  });
  const [results, setResults] = useState<Results | null>(null);
  const [selected, setSelected] = useState<Room | null>(null);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const titleRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (selected) titleRef.current?.focus();
  }, [selected]);

  const change = (key: keyof Criteria) => (e: { target: { value: string } }) =>
    setForm((current) => ({ ...current, [key]: e.target.value }));

  async function search(event: FormEvent) {
    event.preventDefault();
    const criteria = { ...form };
    setBusy(true);
    feedback.begin();
    try {
      const rooms = await findRooms(criteria);
      setResults({ criteria, rooms });
      setSelected(null);
      setTitle("");
      feedback.succeed(rooms.length === 0 ? "No rooms are available." : "");
    } catch (error) {
      feedback.fail(error);
    } finally {
      setBusy(false);
    }
  }

  async function book(event: FormEvent) {
    event.preventDefault();
    if (!results || !selected) return;
    const { criteria } = results;
    setBusy(true);
    feedback.begin();
    try {
      await createReservation({
        room_id: selected.id,
        date: criteria.date,
        start: criteria.start,
        end: criteria.end,
        title,
        attendees: numberOrText(criteria.attendees),
      });
      setResults({
        criteria,
        rooms: results.rooms.filter((r) => r.id !== selected.id),
      });
      setSelected(null);
      setTitle("");
      feedback.succeed(
        `Booked ${selected.name} on ${criteria.date} from ${criteria.start} to ${criteria.end}.`,
      );
      onBooked();
    } catch (error) {
      feedback.fail(error);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Find a room</h2>
      <form onSubmit={(event) => void search(event)} noValidate>
        <label>
          Date
          <input
            value={form.date}
            onChange={change("date")}
            placeholder="YYYY-MM-DD"
          />
        </label>
        <label>
          Start time
          <input
            value={form.start}
            onChange={change("start")}
            placeholder="HH:MM"
          />
        </label>
        <label>
          End time
          <input
            value={form.end}
            onChange={change("end")}
            placeholder="HH:MM"
          />
        </label>
        <label>
          Attendees
          <input
            value={form.attendees}
            onChange={change("attendees")}
            inputMode="numeric"
          />
        </label>
        <button type="submit" disabled={busy}>
          Find rooms
        </button>
      </form>
      {results && results.rooms.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">Room</th>
              <th scope="col">Capacity</th>
              <th scope="col">Action</th>
            </tr>
          </thead>
          <tbody>
            {results.rooms.map((room) => (
              <tr key={room.id}>
                <td>{room.name}</td>
                <td>{room.capacity}</td>
                <td>
                  <button
                    type="button"
                    aria-label={`Book ${room.name}`}
                    onClick={() => setSelected(room)}
                  >
                    Book
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {selected && (
        <form onSubmit={(event) => void book(event)} noValidate>
          <p>
            Selected room: {selected.name}, {results?.criteria.date}{" "}
            {results?.criteria.start}–{results?.criteria.end}
          </p>
          <label>
            Title
            <input
              ref={titleRef}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              autoComplete="off"
            />
          </label>
          <button type="submit" disabled={busy}>
            Confirm booking
          </button>
        </form>
      )}
    </section>
  );
}
