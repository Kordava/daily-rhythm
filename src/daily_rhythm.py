"""Read hourly electricity measurements and report evidence of a daily cycle."""

import csv
import math
import statistics
from datetime import datetime, timedelta
from itertools import pairwise
from typing import TextIO

HOURS_PER_DAY = 24
HALF_DAY = HOURS_PER_DAY // 2
MINIMUM_READINGS = 6 * HOURS_PER_DAY
MINIMUM_WINDOW_DAYS = 7
MINIMUM_DAY_CONTRAST = 0.10
MINIMUM_CORRELATION = 0.80
ONE_HOUR = timedelta(hours=1)


def read_hourly_usage(stream: TextIO) -> tuple[int, list[float]]:
    """Validate consecutive UTC hour boundaries and return the first hour and readings."""
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != ["timestamp", "kwh"]:
        raise ValueError("expected the header timestamp,kwh")

    start_hour = 0
    previous = None
    readings = []
    for row in reader:
        line = reader.line_num
        if len(row) != 2:
            raise ValueError(f"line {line}: expected a timestamp and kwh")
        raw_timestamp, raw_usage = row
        try:
            timestamp = datetime.fromisoformat(raw_timestamp)
            if raw_timestamp != f"{timestamp.date().isoformat()}T{timestamp.hour:02d}:00:00Z":
                raise ValueError
        except ValueError:
            raise ValueError(
                f"line {line}: expected a UTC hour in YYYY-MM-DDTHH:00:00Z format"
            ) from None
        if previous is None:
            start_hour = timestamp.hour
        elif timestamp - previous != ONE_HOUR:
            raise ValueError(f"line {line}: expected the next consecutive UTC hour")

        try:
            usage = float(raw_usage)
            if not math.isfinite(usage) or usage < 0:
                raise ValueError
        except ValueError:
            raise ValueError(f"line {line}: kwh must be a finite nonnegative number") from None
        readings.append(usage)
        previous = timestamp
    return start_hour, readings


def estimate_daily_period(readings: list[float]) -> int | None:
    """Return a near-daily lag when hourly changes correlate most strongly at that lag."""
    changes = [later - earlier for earlier, later in pairwise(readings)]
    scale = max(map(abs, changes))
    changes = [change / scale for change in changes]
    shortest_lag, longest_lag = 12, 36
    reference = changes[longest_lag:]
    best_lag, best_score = 0, -1.0
    for lag in range(shortest_lag, longest_lag + 1):
        earlier = changes[longest_lag - lag : len(changes) - lag]
        try:
            score = round(statistics.correlation(reference, earlier), 12)
        except statistics.StatisticsError:
            continue
        if score > best_score:
            best_lag, best_score = lag, score
    near_daily = HOURS_PER_DAY - 1 <= best_lag <= HOURS_PER_DAY + 1
    if near_daily and best_score >= MINIMUM_CORRELATION:
        return best_lag
    return None


def find_active_window(start_hour: int, readings: list[float]) -> int | None:
    """Find a circular twelve-hour window that repeatedly carries more load."""
    first_midnight = -start_hour % HOURS_PER_DAY
    full_days = (len(readings) - first_midnight) // HOURS_PER_DAY
    if full_days < MINIMUM_WINDOW_DAYS:
        return None

    supporting_days = [0] * HOURS_PER_DAY
    contrast_sums = [0.0] * HOURS_PER_DAY
    for offset in range(first_midnight, first_midnight + full_days * HOURS_PER_DAY, HOURS_PER_DAY):
        day = readings[offset : offset + HOURS_PER_DAY]
        scale = max(day)
        if scale == 0:
            continue
        day = [reading / scale for reading in day]
        total = math.fsum(day)
        window = math.fsum(day[:HALF_DAY])
        for hour in range(HOURS_PER_DAY):
            contrast = round(2 * window / total - 1, 12)
            if contrast >= MINIMUM_DAY_CONTRAST:
                supporting_days[hour] += 1
            contrast_sums[hour] += contrast
            window += day[(hour + HALF_DAY) % HOURS_PER_DAY] - day[hour]

    required_days = max(MINIMUM_WINDOW_DAYS, full_days // 2 + 1)
    eligible = (hour for hour, support in enumerate(supporting_days) if support >= required_days)
    return max(eligible, key=contrast_sums.__getitem__, default=None)


def format_window(start: int) -> str:
    """Format the inclusive clock-hour labels of a circular half-day."""
    end = (start + HALF_DAY - 1) % HOURS_PER_DAY
    return f"{start:02d}-{end:02d}"


def analyze_usage(start_hour: int, readings: list[float]) -> str:
    """Explain a daily cycle or the reason the readings do not establish one."""
    count = len(readings)
    if count < MINIMUM_READINGS:
        return f"Insufficient observations\nReadings: {count} (need at least {MINIMUM_READINGS})"
    if min(readings) == max(readings):
        return f"Constant load\nAll {count} readings have the same value."
    period = estimate_daily_period(readings)
    if period is None:
        return "No clear daily cycle\nHourly changes did not show a strong near-daily repeat."
    result = f"Daily cycle\nPeriod: {period} hours"
    start = find_active_window(start_hour, readings)
    if start is None:
        return f"{result}\nNo active window met the full-day consistency check."
    quiet_start = (start + HALF_DAY) % HOURS_PER_DAY
    return (
        f"{result}\nActive hours (UTC): {format_window(start)}"
        f"\nQuiet hours (UTC): {format_window(quiet_start)}"
    )
