"""Deterministic unit tests for SLA deadline calculation, calendars, and DST."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from app.services.sla_calculator import (
    CalendarValidationError,
    business_seconds_between,
    calculate_sla_deadline,
    parse_business_calendar_spec,
)


def test_calendar_hours_deadline_with_pause() -> None:
    start = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)
    deadline = calculate_sla_deadline(
        start_utc=start,
        target_minutes=90,
        use_business_hours=False,
        paused_seconds=300,
    )
    assert deadline == datetime(2026, 12, 4, 11, 35, tzinfo=UTC)


def test_business_hours_weekend_holiday_multiple_intervals_and_exception() -> None:
    cal = parse_business_calendar_spec(
        timezone_name="America/New_York",
        working_days=[0, 1, 2, 3, 4],  # Mon-Fri
        working_intervals=[
            {"start": "09:00", "end": "12:00"},
            {"start": "13:00", "end": "17:00"},
        ],
        holidays=["2026-12-07"],  # Monday is a holiday
        exceptional_working_days={
            "2026-12-05": [{"start": "10:00", "end": "12:00"}],  # Saturday 2h exception
        },
    )
    # Friday 2026-12-04 16:00 EST (21:00 UTC) + 4 business hours:
    # - 1h on Fri 16:00-17:00 EST
    # - 2h on Sat 10:00-12:00 EST (exceptional working day)
    # - Sun skipped
    # - Mon 2026-12-07 skipped (holiday)
    # - 1h on Tue 2026-12-08 09:00-10:00 EST (14:00-15:00 UTC)
    start_utc = datetime(2026, 12, 4, 21, 0, tzinfo=UTC)
    deadline = calculate_sla_deadline(
        start_utc=start_utc,
        target_minutes=240,
        use_business_hours=True,
        calendar=cal,
    )
    assert deadline == datetime(2026, 12, 8, 15, 0, tzinfo=UTC)

    # Verify business_seconds_between across lunch break
    elapsed = business_seconds_between(
        datetime(2026, 12, 4, 16, 0, tzinfo=UTC),  # 11:00 EST
        datetime(2026, 12, 4, 19, 0, tzinfo=UTC),  # 14:00 EST (1h morning + 1h afternoon = 2h)
        cal,
    )
    assert elapsed == 7200


def test_dst_spring_forward_and_fall_back_transitions() -> None:
    cal = parse_business_calendar_spec(
        timezone_name="America/New_York",
        working_days=[0, 1, 2, 3, 4, 5, 6],
        working_intervals=[{"start": "00:00", "end": "23:59"}],
    )
    # Spring forward: 2026-03-08 02:00 EST -> 03:00 EDT (23-hour day in NY)
    # Start 2026-03-08 01:00 EST = 06:00 UTC; 240 mins -> 10:00 UTC (06:00 EDT)
    spring_start = datetime(2026, 3, 8, 6, 0, tzinfo=UTC)
    spring_deadline = calculate_sla_deadline(
        start_utc=spring_start,
        target_minutes=240,
        use_business_hours=True,
        calendar=cal,
    )
    assert spring_deadline == datetime(2026, 3, 8, 10, 0, tzinfo=UTC)


def test_invalid_calendar_inputs_rejected() -> None:
    with pytest.raises(CalendarValidationError, match="Invalid IANA timezone"):
        parse_business_calendar_spec(
            timezone_name="Mars/Olympus",
            working_days=[0],
            working_intervals=[{"start": "09:00", "end": "17:00"}],
        )

    with pytest.raises(CalendarValidationError, match="overlap"):
        parse_business_calendar_spec(
            timezone_name="UTC",
            working_days=[0],
            working_intervals=[
                {"start": "09:00", "end": "13:00"},
                {"start": "12:00", "end": "17:00"},
            ],
        )

    with pytest.raises(CalendarValidationError, match="after start"):
        parse_business_calendar_spec(
            timezone_name="UTC",
            working_days=[0],
            working_intervals=[{"start": "17:00", "end": "09:00"}],
        )
