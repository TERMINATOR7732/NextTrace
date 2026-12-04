"""Deterministic, timezone-aware SLA deadline calculator (calendar & business hours)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class CalendarValidationError(ValueError):
    """Raised when a business calendar configuration is invalid."""


@dataclass(frozen=True, slots=True)
class TimeInterval:
    """Half-open local wall-clock interval [start, end) within a single calendar day."""

    start: time
    end: time

    def __post_init__(self) -> None:
        if self.end <= self.start:
            raise CalendarValidationError("Interval end time must be after start time.")


@dataclass(frozen=True, slots=True)
class BusinessCalendarSpec:
    """Validated business calendar used for timezone-aware SLA calculations."""

    timezone_name: str
    working_days: frozenset[int]
    working_intervals: tuple[TimeInterval, ...]
    holidays: frozenset[date] = field(default_factory=frozenset)
    exceptional_working_days: dict[date, tuple[TimeInterval, ...]] = field(default_factory=dict)

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone_name)


def _parse_hhmm(raw: str) -> time:
    parts = raw.strip().split(":")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise CalendarValidationError(f"Invalid HH:MM time format: {raw!r}")
    hour, minute = int(parts[0]), int(parts[1])
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        raise CalendarValidationError(f"Time out of range: {raw!r}")
    return time(hour=hour, minute=minute)


def _parse_intervals(raw_list: list[dict[str, str]]) -> tuple[TimeInterval, ...]:
    if not raw_list:
        raise CalendarValidationError("At least one working interval is required.")
    parsed: list[TimeInterval] = []
    for item in raw_list:
        if not isinstance(item, dict) or "start" not in item or "end" not in item:
            raise CalendarValidationError("Each interval must contain 'start' and 'end'.")
        parsed.append(TimeInterval(start=_parse_hhmm(item["start"]), end=_parse_hhmm(item["end"])))
    parsed.sort(key=lambda iv: iv.start)
    for idx in range(1, len(parsed)):
        if parsed[idx].start < parsed[idx - 1].end:
            raise CalendarValidationError("Working intervals must not overlap.")
    return tuple(parsed)


def parse_business_calendar_spec(
    *,
    timezone_name: str,
    working_days: list[int],
    working_intervals: list[dict[str, str]],
    holidays: list[str] | None = None,
    exceptional_working_days: dict[str, list[dict[str, str]]] | None = None,
) -> BusinessCalendarSpec:
    """Validate and construct a BusinessCalendarSpec."""
    try:
        ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise CalendarValidationError(f"Invalid IANA timezone: {timezone_name!r}") from exc

    if not working_days:
        raise CalendarValidationError("At least one working weekday (0-6) is required.")
    for day in working_days:
        if not isinstance(day, int) or isinstance(day, bool) or day < 0 or day > 6:
            raise CalendarValidationError(f"Invalid weekday index: {day!r}")

    intervals = _parse_intervals(working_intervals)

    parsed_holidays: set[date] = set()
    for h_str in holidays or []:
        try:
            parsed_holidays.add(date.fromisoformat(h_str))
        except ValueError as exc:
            raise CalendarValidationError(f"Invalid holiday date: {h_str!r}") from exc

    parsed_exceptions: dict[date, tuple[TimeInterval, ...]] = {}
    for d_str, iv_list in (exceptional_working_days or {}).items():
        try:
            exc_date = date.fromisoformat(d_str)
        except ValueError as exc:
            raise CalendarValidationError(f"Invalid exceptional working date: {d_str!r}") from exc
        parsed_exceptions[exc_date] = _parse_intervals(iv_list)

    return BusinessCalendarSpec(
        timezone_name=timezone_name,
        working_days=frozenset(working_days),
        working_intervals=intervals,
        holidays=frozenset(parsed_holidays),
        exceptional_working_days=parsed_exceptions,
    )


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _intervals_for_local_date(
    calendar: BusinessCalendarSpec, local_day: date
) -> tuple[TimeInterval, ...]:
    if local_day in calendar.exceptional_working_days:
        return calendar.exceptional_working_days[local_day]
    if local_day in calendar.holidays:
        return ()
    if local_day.weekday() not in calendar.working_days:
        return ()
    return calendar.working_intervals


def _local_interval_to_utc(
    local_day: date, interval: TimeInterval, tz: ZoneInfo
) -> tuple[datetime, datetime]:
    start_local = datetime.combine(local_day, interval.start, tzinfo=tz)
    end_local = datetime.combine(local_day, interval.end, tzinfo=tz)
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def advance_business_seconds(
    start_utc: datetime,
    seconds_to_add: int,
    calendar: BusinessCalendarSpec,
) -> datetime:
    """Advance from start_utc by seconds_to_add within calendar working intervals."""
    if seconds_to_add <= 0:
        return ensure_utc(start_utc)

    remaining = int(seconds_to_add)
    cursor_utc = ensure_utc(start_utc)
    tz = calendar.tz
    current_local_date = cursor_utc.astimezone(tz).date()

    # Guard against degenerate calendars with > 3650 days (~10 years)
    for _ in range(3650):
        for interval in _intervals_for_local_date(calendar, current_local_date):
            iv_start_utc, iv_end_utc = _local_interval_to_utc(
                current_local_date, interval, tz
            )
            if iv_end_utc <= cursor_utc:
                continue
            effective_start = max(cursor_utc, iv_start_utc)
            available = int((iv_end_utc - effective_start).total_seconds())
            if available <= 0:
                continue
            if remaining <= available:
                return effective_start + timedelta(seconds=remaining)
            remaining -= available
            cursor_utc = iv_end_utc
        current_local_date += timedelta(days=1)

    raise CalendarValidationError("Unable to compute business-hours deadline within 10 years.")


def business_seconds_between(
    start_utc: datetime,
    end_utc: datetime,
    calendar: BusinessCalendarSpec,
) -> int:
    """Count business seconds elapsed between start_utc and end_utc."""
    s_utc = ensure_utc(start_utc)
    e_utc = ensure_utc(end_utc)
    if e_utc <= s_utc:
        return 0

    tz = calendar.tz
    cur_date = s_utc.astimezone(tz).date()
    end_date = e_utc.astimezone(tz).date()
    total = 0

    while cur_date <= end_date:
        for interval in _intervals_for_local_date(calendar, cur_date):
            iv_start_utc, iv_end_utc = _local_interval_to_utc(cur_date, interval, tz)
            overlap_start = max(s_utc, iv_start_utc)
            overlap_end = min(e_utc, iv_end_utc)
            if overlap_end > overlap_start:
                total += int((overlap_end - overlap_start).total_seconds())
        cur_date += timedelta(days=1)
    return total


def calculate_sla_deadline(
    *,
    start_utc: datetime,
    target_minutes: int,
    use_business_hours: bool,
    calendar: BusinessCalendarSpec | None = None,
    paused_seconds: int = 0,
) -> datetime:
    """Calculate an SLA deadline in UTC from start_utc + target_minutes + paused_seconds."""
    base = ensure_utc(start_utc)
    total_seconds = max(0, int(target_minutes) * 60) + max(0, int(paused_seconds))
    if not use_business_hours:
        return base + timedelta(seconds=total_seconds)
    if calendar is None:
        raise CalendarValidationError(
            "Business calendar is required when use_business_hours is enabled."
        )
    return advance_business_seconds(base, total_seconds, calendar)


def calendar_from_snapshot(snapshot: dict[str, Any]) -> BusinessCalendarSpec | None:
    """Reconstruct BusinessCalendarSpec from a policy snapshot dict if present."""
    cal_data = snapshot.get("calendar")
    if not isinstance(cal_data, dict):
        return None
    return parse_business_calendar_spec(
        timezone_name=str(cal_data["timezone"]),
        working_days=list(cal_data["working_days"]),
        working_intervals=list(cal_data["working_intervals"]),
        holidays=list(cal_data.get("holidays", [])),
        exceptional_working_days=dict(cal_data.get("exceptional_working_days", {})),
    )
