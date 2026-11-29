"""Asia/Dhaka day-boundary helpers (Batch 14, M3).

Codeforces timestamps are stored naive-UTC. The user lives in Asia/Dhaka
(UTC+6, no daylight saving — a fixed +6 offset is exact year-round), so
every "today" / "this week" / "that day" computation must bucket in Dhaka
time, not UTC. A submission at 02:00 Dhaka is the previous UTC day;
bucketing it in UTC puts it on the wrong day for streaks, the heatmap,
the calendar and the weekly archive.

All stored timestamps stay naive-UTC. These helpers only translate at the
boundary where a date (not an instant) is needed.
"""

from datetime import date, datetime, timedelta, timezone

# Asia/Dhaka. No DST in Bangladesh, so a fixed offset is exact and needs
# no tzdata (which is not guaranteed on Windows / Render free).
LOCAL_TZ = timezone(timedelta(hours=6), "Asia/Dhaka")


def to_local_date(ts: datetime) -> date:
    """Dhaka calendar date of a stored naive-UTC timestamp."""
    return ts.replace(tzinfo=timezone.utc).astimezone(LOCAL_TZ).date()


def today_local() -> date:
    """Today's date in Asia/Dhaka."""
    return datetime.now(timezone.utc).astimezone(LOCAL_TZ).date()


def utcnow_naive() -> datetime:
    """Naive-UTC "now" — the Batch 16 (L24) replacement for the
    deprecated stdlib call. Stored timestamps stay naive UTC by design
    (see the module docstring), so the aware value is stripped back to
    naive.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def utcfromtimestamp_naive(ts: float) -> datetime:
    """Naive-UTC datetime for a Unix timestamp — the L24 replacement for
    the deprecated stdlib call.
    """
    return datetime.fromtimestamp(ts, timezone.utc).replace(tzinfo=None)


def local_day_window(day: date) -> tuple[datetime, datetime]:
    """Naive-UTC [start, end) covering one Dhaka calendar day.

    Returned datetimes are naive UTC so they compare directly against the
    stored ``submitted_at`` values.
    """
    start = datetime(day.year, day.month, day.day, tzinfo=LOCAL_TZ)
    end = start + timedelta(days=1)
    utc_start = start.astimezone(timezone.utc).replace(tzinfo=None)
    utc_end = end.astimezone(timezone.utc).replace(tzinfo=None)
    return utc_start, utc_end
