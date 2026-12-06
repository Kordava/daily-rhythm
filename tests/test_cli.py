"""Verify daily rhythm reports and input handling through the command entry point."""

import subprocess
import sys
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
MIDNIGHT = datetime(2026, 1, 27, tzinfo=UTC)


class DailyRhythmCLI(unittest.TestCase):
    """Check observable command behavior against independent synthetic inputs."""

    def run_csv(self, content: str) -> subprocess.CompletedProcess[str]:
        """Run the command in a temporary directory with a supplied CSV."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "meter.csv"
            path.write_text(content, encoding="utf-8")
            return subprocess.run(
                [sys.executable, "-B", str(PROJECT / "src"), str(path)],
                cwd=directory,
                capture_output=True,
                text=True,
                timeout=5,
            )

    def run_readings(self, readings: list[float], start: datetime = MIDNIGHT) -> str:
        """Run consecutive readings and return a successful text report."""
        rows = ["timestamp,kwh"]
        for offset, reading in enumerate(readings):
            hour = start + timedelta(hours=offset)
            rows.append(f"{hour:%Y-%m-%dT%H:00:00Z},{reading}")
        result = self.run_csv("\n".join(rows) + "\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def test_examples(self):
        """Match every demonstration report to its checked-in expected output."""
        examples = PROJECT / "examples"
        for name in ("daily", "constant", "short"):
            with self.subTest(name=name):
                result = self.run_csv((examples / f"{name}.csv").read_text(encoding="utf-8"))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, "")
                self.assertEqual(result.stdout, (examples / f"{name}.txt").read_text(encoding="utf-8"))

    def test_midnight_window_with_partial_days_across_months(self):
        """Use full UTC dates to find a different active window that crosses midnight."""
        start = MIDNIGHT + timedelta(hours=5)
        readings = [1 if 8 <= (5 + i) % 24 < 20 else 8 for i in range(8 * 24)]
        self.assertEqual(
            self.run_readings(readings, start),
            "Daily cycle\nPeriod: 24 hours\nActive hours (UTC): 20-07\nQuiet hours (UTC): 08-19\n",
        )

    def test_minimum_and_constant_precedence(self):
        """Require six complete cycles' worth of readings before reporting a constant load."""
        self.assertEqual(
            self.run_readings([2] * 143),
            "Insufficient observations\nReadings: 143 (need at least 144)\n",
        )
        self.assertEqual(
            self.run_readings([2] * 144),
            "Constant load\nAll 144 readings have the same value.\n",
        )

    def test_period_without_seven_full_calendar_days(self):
        """Report a daily period without claiming an active window from partial dates."""
        start = MIDNIGHT + timedelta(hours=5)
        readings = [8 if 8 <= (5 + i) % 24 <= 19 else 1 for i in range(7 * 24)]
        self.assertEqual(
            self.run_readings(readings, start),
            "Daily cycle\nPeriod: 24 hours\nNo active window met the full-day consistency check.\n",
        )

    def test_small_contrast_leaves_active_hours_unconfirmed(self):
        """Keep the daily estimate when its repeatable contrast falls below ten percent."""
        readings = ([11] * 12 + [10] * 12) * 7
        self.assertIn("No active window met", self.run_readings(readings))

    def test_near_daily_lags(self):
        """Report the measured lag on either side of twenty-four hours."""
        for lag in (23, 25):
            with self.subTest(lag=lag):
                readings = [8 if i % lag < 12 else 1 for i in range(144)]
                self.assertEqual(
                    self.run_readings(readings),
                    f"Daily cycle\nPeriod: {lag} hours\nNo active window met the full-day consistency check.\n",
                )

    def test_shorter_repeat_and_linear_trend(self):
        """Reject a twelve-hour repeat and a steady upward trend as daily cycles."""
        series = {"twelve-hour repeat": ([1] * 6 + [5] * 6) * 14, "trend": list(range(168))}
        for name, readings in series.items():
            with self.subTest(name=name):
                self.assertEqual(
                    self.run_readings(readings),
                    "No clear daily cycle\nHourly changes did not show a strong near-daily repeat.\n",
                )

    def test_input_errors_have_no_stdout_report(self):
        """Reject irregular timestamps, invalid numbers and malformed CSV before producing a report."""
        header = "timestamp,kwh\n"
        first = "2026-01-01T00:00:00Z,1\n"
        cases = {
            "gap": ("2026-01-01T02:00:00Z,1\n", "consecutive UTC hour"),
            "duplicate": (first, "consecutive UTC hour"),
            "offset": ("2026-01-01T01:00:00+00:00,1\n", "expected a UTC hour"),
            "nonfinite": ("2026-01-01T01:00:00Z,NaN\n", "finite nonnegative"),
            "negative": ("2026-01-01T01:00:00Z,-1\n", "finite nonnegative"),
            "missing column": ("2026-01-01T01:00:00Z\n", "expected a timestamp and kwh"),
            "unclosed quote": ('"2026-01-01T01:00:00Z,1\n', "unexpected end of data"),
        }
        for name, (last, message) in cases.items():
            with self.subTest(name=name):
                result = self.run_csv(header + first + last)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn(message, result.stderr)
