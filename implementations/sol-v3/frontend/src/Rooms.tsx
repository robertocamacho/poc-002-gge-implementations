import { useEffect, useState, type FormEvent } from "react";
import type { Room, Rooms as RoomList } from "./contract";
import { formValues, request } from "./api";
import { RoomSchedule } from "./RoomSchedule";
import { en } from "./en";
import { Feedback, Field, useFeedback } from "./shared";

export function Rooms() {
  const [rooms, setRooms] = useState<Room[]>([]);
  const state = useFeedback();
  const { run } = state;
  useEffect(() => {
    void run(async () => setRooms((await request<RoomList>("/rooms")).rooms));
  }, [run]);

  function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = formValues(form);
    void state.run(async () => {
      const room = await request<Room>("/rooms", {
        ...values,
        capacity: Number(values.capacity),
      });
      setRooms((current) =>
        [...current, room].sort((a, b) => a.id.localeCompare(b.id)),
      );
      form.reset();
    }, en.registered);
  }
  return (
    <section aria-labelledby="rooms-heading">
      <div className="section-heading">
        <span className="step">01</span>
        <div>
          <h2 id="rooms-heading">{en.rooms}</h2>
          <p>{en.roomsIntro}</p>
        </div>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>{en.roomId}</th>
              <th>{en.name}</th>
              <th>{en.capacity}</th>
            </tr>
          </thead>
          <tbody>
            {rooms.map((room) => (
              <tr key={room.id}>
                <td className="muted">{room.id}</td>
                <td>{room.name}</td>
                <td>{room.capacity}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <form onSubmit={register}>
        <fieldset disabled={state.pending} className="form-grid">
          <Field
            label={en.roomId}
            name="id"
            minLength={2}
            maxLength={32}
            pattern="[a-z0-9]+(-[a-z0-9]+)*"
          />
          <Field label={en.name} name="name" maxLength={80} />
          <Field
            label={en.capacity}
            name="capacity"
            type="number"
            min={1}
            max={200}
            step={1}
          />
          <button type="submit">{en.register}</button>
        </fieldset>
      </form>
      <Feedback state={state} />
      <RoomSchedule rooms={rooms} />
    </section>
  );
}
