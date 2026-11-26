"""Shared UTC and time-interval utilities for deterministic scheduling."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a datetime to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def local_date_time_to_utc(target_date: date, target_time: time, tz_name: str) -> datetime:
    """Interpret a local date and time in tz_name and convert to UTC."""
    tz = ZoneInfo(tz_name)
    local_dt = datetime.combine(target_date, target_time, tzinfo=tz)
    return local_dt.astimezone(UTC)


def utc_now() -> datetime:
    """Return the current UTC timestamp."""
    return datetime.now(UTC)


def merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    """Merge overlapping or adjacent [start, end] UTC intervals."""
    if not intervals:
        return []
    sorted_intervals = sorted(
        ((ensure_utc(s), ensure_utc(e)) for s, e in intervals if e > s),
        key=lambda item: item[0],
    )
    if not sorted_intervals:
        return []

    merged: list[tuple[datetime, datetime]] = [sorted_intervals[0]]
    for start, end in sorted_intervals[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def intervals_overlap(
    start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime
) -> bool:
    """Return True if [start_a, end_a) overlaps [start_b, end_b)."""
    return ensure_utc(start_a) < ensure_utc(end_b) and ensure_utc(start_b) < ensure_utc(end_a)


def interval_is_covered(
    target_start: datetime,
    target_end: datetime,
    merged_availability: list[tuple[datetime, datetime]],
) -> bool:
    """Return True if [target_start, target_end] lies completely inside one merged slot."""
    ts = ensure_utc(target_start)
    te = ensure_utc(target_end)
    return any(avail_start <= ts and te <= avail_end for avail_start, avail_end in merged_availability)


def overlap_minutes(
    start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime
) -> int:
    """Return overlapping duration in whole minutes between two intervals."""
    s = max(ensure_utc(start_a), ensure_utc(start_b))
    e = min(ensure_utc(end_a), ensure_utc(end_b))
    if e <= s:
        return 0
    return int((e - s).total_seconds() // 60)


def total_interval_minutes(intervals: list[tuple[datetime, datetime]]) -> int:
    """Return total duration in whole minutes across merged intervals."""
    return sum(int((e - s).total_seconds() // 60) for s, e in merge_intervals(intervals))


def subtract_intervals(
    base_intervals: list[tuple[datetime, datetime]],
    occupied_intervals: list[tuple[datetime, datetime]],
) -> int:
    """Return remaining minutes in base_intervals after removing occupied_intervals."""
    merged_base = merge_intervals(base_intervals)
    merged_occ = merge_intervals(occupied_intervals)
    total = total_interval_minutes(merged_base)
    occupied_overlap = sum(
        overlap_minutes(bs, be, os_, oe)
        for bs, be in merged_base
        for os_, oe in merged_occ
    )
    return max(0, total - occupied_overlap)
