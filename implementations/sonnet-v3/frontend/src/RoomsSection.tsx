import { useState, type FormEvent } from "react";
import { createRoom, type Room } from "./api";
import { Field } from "./Field";
import { useFeedback } from "./feedback";
import { text } from "./i18n";
import { integerOrText } from "./integers";

interface RoomsSectionProps {
  rooms: Room[];
  onRegistered: (room: Room) => void;
}

export function RoomsSection({ rooms, onRegistered }: RoomsSectionProps) {
  const { say, track } = useFeedback();
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [capacity, setCapacity] = useState("");

  async function register(event: FormEvent) {
    event.preventDefault();
    const room = await track(() =>
      createRoom({ id, name, capacity: integerOrText(capacity) }),
    );
    if (room !== undefined) {
      onRegistered(room);
      setId("");
      setName("");
      setCapacity("");
      say(text.roomRegistered);
    }
  }

  return (
    <section aria-labelledby="rooms-heading">
      <h2 id="rooms-heading">{text.roomsHeading}</h2>
      <table aria-label={text.roomsTableLabel}>
        <thead>
          <tr>
            <th scope="col">{text.roomIdColumn}</th>
            <th scope="col">{text.roomNameColumn}</th>
            <th scope="col">{text.roomCapacityColumn}</th>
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
      <form onSubmit={(event) => void register(event)}>
        <Field label={text.roomIdLabel} value={id} onChange={setId} />
        <Field label={text.roomNameLabel} value={name} onChange={setName} />
        <Field
          label={text.roomCapacityLabel}
          value={capacity}
          onChange={setCapacity}
          inputMode="numeric"
        />
        <button type="submit">{text.registerRoom}</button>
      </form>
    </section>
  );
}
