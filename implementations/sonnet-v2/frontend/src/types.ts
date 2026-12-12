export interface Room {
  id: string;
  name: string;
  capacity: number;
}

export interface Reservation {
  id: string;
  room_id: string;
  date: string;
  start: string;
  end: string;
  title: string;
  attendees: number;
  status: "active" | "cancelled";
}

export interface Criteria {
  date: string;
  start: string;
  end: string;
  attendees: string;
}

export interface Interval {
  start: string;
  end: string;
}

export const WEEKDAYS = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
] as const;

export type WeeklySchedule = Record<(typeof WEEKDAYS)[number], Interval[]>;

export interface CalendarException {
  date: string;
  intervals: Interval[];
}
