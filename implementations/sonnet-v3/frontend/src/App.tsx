import { useEffect, useState } from "react";
import { listRooms, type Reservation, type Room } from "./api";
import { FeedbackProvider, useFeedback } from "./feedback";
import { FindRoomSection } from "./FindRoomSection";
import { text } from "./i18n";
import { ReservationsSection } from "./ReservationsSection";
import { RoomsSection } from "./RoomsSection";
import { ScheduleSection } from "./ScheduleSection";

function byId(a: Room, b: Room): number {
  return a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
}

function Page() {
  const { track } = useFeedback();
  const [rooms, setRooms] = useState<Room[]>([]);
  const [lastBooked, setLastBooked] = useState<Reservation | null>(null);

  useEffect(() => {
    void track(listRooms).then((loaded) => {
      if (loaded !== undefined) {
        setRooms(loaded);
      }
    });
  }, [track]);

  return (
    <main>
      <h1>{text.appTitle}</h1>
      <RoomsSection
        rooms={rooms}
        onRegistered={(room) => {
          setRooms((current) => [...current, room].sort(byId));
        }}
      />
      <FindRoomSection onBooked={setLastBooked} />
      <ReservationsSection rooms={rooms} lastBooked={lastBooked} />
      <ScheduleSection rooms={rooms} />
    </main>
  );
}

export function App() {
  return (
    <FeedbackProvider>
      <Page />
    </FeedbackProvider>
  );
}
