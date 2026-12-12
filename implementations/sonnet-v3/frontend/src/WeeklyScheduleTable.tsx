import { WEEKDAYS, type Schedule } from "./api";
import { text } from "./i18n";
import { formatIntervals } from "./intervals";

export function WeeklyScheduleTable({ schedule }: { schedule: Schedule }) {
  return (
    <table aria-label={text.scheduleTableLabel}>
      <thead>
        <tr>
          <th scope="col">{text.weekdayColumn}</th>
          <th scope="col">{text.openingColumn}</th>
        </tr>
      </thead>
      <tbody>
        {WEEKDAYS.map((day) => (
          <tr key={day}>
            <th scope="row">{text.weekdays[day]}</th>
            <td>
              {schedule.weekly[day].length === 0
                ? text.closed
                : formatIntervals(schedule.weekly[day])}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
