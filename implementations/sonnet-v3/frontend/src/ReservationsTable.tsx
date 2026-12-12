import type { Reservation, Room } from "./api";
import { text } from "./i18n";

interface ReservationsTableProps {
  reservations: Reservation[];
  rooms: Room[];
  onCancel: (id: string) => void;
  onReschedule: (reservation: Reservation) => void;
}

function roomLabel(rooms: Room[], roomId: string): string {
  const room = rooms.find((candidate) => candidate.id === roomId);
  return room === undefined ? roomId : `${room.name} (${room.id})`;
}

export function ReservationsTable({
  reservations,
  rooms,
  onCancel,
  onReschedule,
}: ReservationsTableProps) {
  return (
    <table aria-label={text.reservationsTableLabel}>
      <thead>
        <tr>
          <th scope="col">{text.roomColumn}</th>
          <th scope="col">{text.startColumn}</th>
          <th scope="col">{text.endColumn}</th>
          <th scope="col">{text.titleColumn}</th>
          <th scope="col">{text.attendeesColumn}</th>
          <th scope="col">{text.statusColumn}</th>
          <th scope="col">{text.actionsColumn}</th>
        </tr>
      </thead>
      <tbody>
        {reservations.map((reservation) => (
          <tr key={reservation.id}>
            <td>{roomLabel(rooms, reservation.room_id)}</td>
            <td>{reservation.start}</td>
            <td>{reservation.end}</td>
            <td>{reservation.title}</td>
            <td>{reservation.attendees}</td>
            <td>{reservation.status}</td>
            <td>
              {reservation.status === "active" && (
                <>
                  <button
                    type="button"
                    aria-label={text.rescheduleReservation(reservation.title)}
                    onClick={() => {
                      onReschedule(reservation);
                    }}
                  >
                    {text.reschedule}
                  </button>
                  <button
                    type="button"
                    aria-label={text.cancelReservation(reservation.title)}
                    onClick={() => {
                      onCancel(reservation.id);
                    }}
                  >
                    {text.cancel}
                  </button>
                </>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
