"""Run the daily rhythm analyzer from an installed command."""

import argparse
import csv
import sys
from pathlib import Path

from daily_rhythm import analyze_usage, read_hourly_usage


def main() -> int:
    """Read the selected CSV and write one report or an input error."""
    parser = argparse.ArgumentParser(
        prog="daily-rhythm",
        description="Find a daily cycle in hourly electricity readings.",
    )
    parser.add_argument("csv", type=Path, help="UTF-8 CSV with timestamp,kwh columns")
    args = parser.parse_args()
    try:
        with args.csv.open(encoding="utf-8", newline="") as stream:
            start_hour, readings = read_hourly_usage(stream)
    except (OSError, ValueError, csv.Error) as error:
        print(f"daily-rhythm: {error}", file=sys.stderr)
        return 2
    print(analyze_usage(start_hour, readings))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
