import { useState, type FormEvent } from "react";
import {
  createReservation,
  findAvailableRooms,
  type AvailabilityQuery,
  type NewReservation,
  type Reservation,
  type Room,
} from "./api";
import { AvailabilityForm } from "./AvailabilityForm";
import { AvailableRoomsTable } from "./AvailableRoomsTable";
import { BookingForm } from "./BookingForm";
import { useFeedback } from "./feedback";
import { text } from "./i18n";
import { integerOrText } from "./integers";

interface FindRoomSectionProps {
  onBooked: (reservation: Reservation) => void;
}

interface SearchResult {
  query: AvailabilityQuery;
  rooms: Room[];
}

function newReservation(
  room: Room,
  query: AvailabilityQuery,
  title: string,
): NewReservation {
  const { date, start, end, attendees } = query;
  return {
    room_id: room.id,
    date,
    start,
    end,
    title,
    attendees: integerOrText(attendees),
  };
}

export function FindRoomSection({ onBooked }: FindRoomSectionProps) {
  const { say, track } = useFeedback();
  // Booking uses the search that produced the rooms, not the (possibly edited) form values.
  const [result, setResult] = useState<SearchResult | null>(null);
  const [chosen, setChosen] = useState<Room | null>(null);
  const [title, setTitle] = useState("");

  async function find(query: AvailabilityQuery) {
    const rooms = await track(() => findAvailableRooms(query));
    if (rooms !== undefined) {
      setResult({ query, rooms });
      setChosen(null);
      setTitle("");
      if (rooms.length === 0) {
        say(text.noRooms);
      }
    }
  }

  async function confirm(event: FormEvent) {
    event.preventDefault();
    if (chosen === null || result === null) {
      return;
    }
    const reservation = await track(() =>
      createReservation(newReservation(chosen, result.query, title)),
    );
    if (reservation !== undefined) {
      setResult({
        query: result.query,
        rooms: result.rooms.filter((r) => r.id !== chosen.id),
      });
      setChosen(null);
      setTitle("");
      onBooked(reservation);
      say(text.booked(reservation.date, reservation.start, reservation.end));
    }
  }

  return (
    <section aria-labelledby="find-heading">
      <h2 id="find-heading">{text.findHeading}</h2>
      <AvailabilityForm onSearch={(query) => void find(query)} />
      {result !== null && result.rooms.length > 0 && (
        <AvailableRoomsTable rooms={result.rooms} onChoose={setChosen} />
      )}
      {chosen !== null && (
        <BookingForm
          room={chosen}
          title={title}
          onTitleChange={setTitle}
          onSubmit={(event) => void confirm(event)}
        />
      )}
    </section>
  );
}
