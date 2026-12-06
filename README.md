# Daily Rhythm

Daily Rhythm helps energy analysts check whether one meter has a repeatable
daily cycle and see which UTC hours are usually busier. The demo uses
synthetic hourly electricity readings. A fragment of the daily input:

```csv
timestamp,kwh
2026-01-01T07:00:00Z,2
2026-01-01T08:00:00Z,8
```

With that pattern repeated for seven days, the command reports a 24-hour
period, active hours 08–19 UTC, and quiet hours 20–07 UTC.
[Run and verify the demo](#run-and-verify-the-demo).

## Run and verify the demo

Use CPython 3.12.x and a POSIX shell with `mktemp` and `diff`. The demo and
tests were verified with CPython 3.12.3. From the repository root, build and
install the self-contained command in a temporary directory, then run it
outside the source checkout. The build uses the Python standard library.

```sh
project_dir=$PWD
demo_dir=$(mktemp -d)
mkdir "$demo_dir/bin"
python3.12 -B -m zipapp src \
  -p '/usr/bin/env python3.12' -o "$demo_dir/bin/daily-rhythm"

(
  set -e
  cd "$demo_dir"
  for case_name in daily constant short; do
    ./bin/daily-rhythm "$project_dir/examples/$case_name.csv" > "$case_name.txt"
    cat "$case_name.txt"
    diff -u "$project_dir/examples/$case_name.txt" "$case_name.txt"
  done
)
```

All three comparisons should succeed. The second input reports a constant
load across 144 readings. The third reports 5 readings and asks for at least
144. Run the full test suite from the repository root:

```sh
python3.12 -B -m unittest discover -s tests -v
```

## Input and output

- Supply a UTF-8 CSV with the exact header `timestamp,kwh`. Timestamps use
  `YYYY-MM-DDTHH:00:00Z` in chronological order at consecutive UTC hours.
  Consumption must be finite and nonnegative. Each CSV describes one meter.
- A valid input produces a text report on stdout and exits with code `0`.
  The result can be a daily cycle, a constant load, insufficient readings,
  or a series with no clear daily cycle. An input or usage error exits with
  code `2` and writes the error to stderr.
- When a daily cycle is found, the report also says whether the active window
  passed its consistency check. Window endpoints name inclusive UTC hours.
  The interval `20-07` crosses midnight.

## Why period and active hours are checked separately

A 12-hour pattern also matches itself at 24 hours. The
[analyzer](src/daily_rhythm.py) compares correlations of successive hourly
changes at lags from 12 to 36 hours, using the same overlap length for each.
It prefers the shortest lag when correlations agree to 12 decimal places.
With at least 144 readings, it reports a daily cycle if the best lag is
23–25 hours and its correlation is at least 0.80. The
[tests](tests/test_cli.py) include a 12-hour repeat, a linear trend, and
patterns that actually repeat after 23 and 25 hours.

A strong repeat can occur with too little evidence about specific hours.
The analyzer looks at every circular 12-hour window on each complete UTC
date. A window qualifies when the difference between its load and the other
half is at least 10% of that day's total on at least seven dates and a
strict majority of complete dates. It returns the qualifying window with the
largest mean contrast. Partial UTC dates contribute to period estimation.
The thresholds are heuristics for regular hourly readings.
