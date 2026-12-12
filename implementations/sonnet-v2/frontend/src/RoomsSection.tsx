import { useState } from "react";
import type { FormEvent } from "react";
import { createRoom } from "./api";
import { useFeedback } from "./feedback";
import type { Room } from "./types";
import { numberOrText } from "./util";

interface Props {
  rooms: Room[];
  onRegistered: () => Promise<void>;
}

export function RoomsSection({ rooms, onRegistered }: Props) {
  const feedback = useFeedback();
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [capacity, setCapacity] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    feedback.begin();
    try {
      const room = await createRoom({
        id,
        name,
        capacity: numberOrText(capacity),
      });
      await onRegistered();
      feedback.succeed(`Registered room ${room.name}.`);
      setId("");
      setName("");
      setCapacity("");
    } catch (error) {
      feedback.fail(error);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Rooms</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Id</th>
            <th scope="col">Name</th>
            <th scope="col">Capacity</th>
          </tr>
        </thead>
        <tbody>
          {rooms.map((room) => (
            <tr key={room.id}>
              <td>{room.id}</td>
              <td>{room.name}</td>
              <td>{room.capacity}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <form onSubmit={(event) => void submit(event)} noValidate>
        <label>
          Room ID
          <input
            value={id}
            onChange={(e) => setId(e.target.value)}
            autoComplete="off"
          />
        </label>
        <label>
          Name
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            autoComplete="off"
          />
        </label>
        <label>
          Capacity
          <input
            value={capacity}
            onChange={(e) => setCapacity(e.target.value)}
            inputMode="numeric"
            autoComplete="off"
          />
        </label>
        <button type="submit" disabled={busy}>
          Register room
        </button>
      </form>
    </section>
  );
}
