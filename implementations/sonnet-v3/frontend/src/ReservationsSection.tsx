import { useEffect, useState } from "react";
import {
  cancelReservation,
  listReservations,
  rescheduleReservation,
  type ReservationChange,
  type Reservation,
  type Room,
} from "./api";
import { useFeedback } from "./feedback";
import { text } from "./i18n";
import { ReservationsDateForm } from "./ReservationsDateForm";
import { RescheduleForm } from "./RescheduleForm";
import { ReservationsTable } from "./ReservationsTable";

interface ReservationsSectionProps {
  rooms: Room[];
  /** The latest booking made elsewhere on the page; the shown date is reloaded when it changes. */
  lastBooked: Reservation | null;
}

export function ReservationsSection({
  rooms,
  lastBooked,
}: ReservationsSectionProps) {
  const { say, track } = useFeedback();
  const [shownDate, setShownDate] = useState<string | null>(null);
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [rescheduling, setRescheduling] = useState<Reservation | null>(null);

  useEffect(() => {
    if (lastBooked === null || lastBooked.date !== shownDate) {
      return;
    }
    void track(() => listReservations(lastBooked.date), { silent: true }).then(
      (loaded) => {
        if (loaded !== undefined) {
          setReservations(loaded);
        }
      },
    );
    // Reload only when a new booking arrives, not when the shown date changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lastBooked]);

  async function show(date: string) {
    const loaded = await track(() => listReservations(date));
    if (loaded !== undefined) {
      setShownDate(date);
      setReservations(loaded);
      if (loaded.length === 0) {
        say(text.noReservations);
      }
    }
  }

  async function cancel(id: string) {
    const cancelled = await track(() => cancelReservation(id));
    if (cancelled !== undefined) {
      setReservations((current) =>
        current.map((r) => (r.id === cancelled.id ? cancelled : r)),
      );
      say(text.cancellationComplete);
    }
  }

  async function reschedule(target: Reservation, change: ReservationChange) {
    const moved = await track(() => rescheduleReservation(target.id, change));
    if (moved !== undefined) {
      setReservations((current) =>
        current.map((r) => (r.id === moved.id ? moved : r)),
      );
      setRescheduling(null);
      say(text.rescheduled);
    }
  }

  return (
    <section aria-labelledby="reservations-heading">
      <h2 id="reservations-heading">{text.reservationsHeading}</h2>
      <ReservationsDateForm onShow={(date) => void show(date)} />
      {reservations.length > 0 && (
        <ReservationsTable
          reservations={reservations}
          rooms={rooms}
          onCancel={(id) => void cancel(id)}
          onReschedule={setRescheduling}
        />
      )}
      {rescheduling !== null && (
        <RescheduleForm
          key={rescheduling.id}
          reservation={rescheduling}
          onSubmit={(change) => void reschedule(rescheduling, change)}
        />
      )}
    </section>
  );
}
