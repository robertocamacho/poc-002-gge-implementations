import type { Room } from "./api";
import { text } from "./i18n";

interface AvailableRoomsTableProps {
  rooms: Room[];
  onChoose: (room: Room) => void;
}

export function AvailableRoomsTable({
  rooms,
  onChoose,
}: AvailableRoomsTableProps) {
  return (
    <table aria-label={text.availableRoomsLabel}>
      <thead>
        <tr>
          <th scope="col">{text.roomNameColumn}</th>
          <th scope="col">{text.roomCapacityColumn}</th>
          <th scope="col">{text.actionsColumn}</th>
        </tr>
      </thead>
      <tbody>
        {rooms.map((room) => (
          <tr key={room.id}>
            <td>{room.name}</td>
            <td>{room.capacity}</td>
            <td>
              <button
                type="button"
                aria-label={text.bookRoom(room.name)}
                onClick={() => {
                  onChoose(room);
                }}
              >
                {text.book}
              </button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
