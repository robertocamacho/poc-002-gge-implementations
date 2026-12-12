"""Office-local opening interval operations, without clock or timezone conversion."""

from backend.validation import WEEKDAYS


def default_weekly() -> dict[str, list[dict[str, str]]]:
    return {day: [{"start": "08:00", "end": "20:00"}] for day in WEEKDAYS}


def merged(intervals: list[dict[str, str]]) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for interval in intervals:
        if result and result[-1]["end"] == interval["start"]:
            result[-1]["end"] = interval["end"]
        else:
            result.append(dict(interval))
    return result


def contains(intervals: list[dict[str, str]], start: str, end: str) -> bool:
    return any(item["start"] <= start and end <= item["end"] for item in merged(intervals))


def subtract(intervals: list[dict[str, str]], busy: list[dict[str, str]]) -> list[dict[str, str]]:
    result = []
    for interval in merged(intervals):
        cursor = interval["start"]
        for reservation in busy:
            if reservation["end"] <= cursor:
                continue
            if reservation["start"] >= interval["end"]:
                break
            if cursor < reservation["start"]:
                result.append({"start": cursor, "end": reservation["start"]})
            cursor = max(cursor, reservation["end"])
        if cursor < interval["end"]:
            result.append({"start": cursor, "end": interval["end"]})
    return result
