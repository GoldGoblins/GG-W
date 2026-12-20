"""Aggregate public mean motions for offline period-conversion exercises.

Run python -m tools.world.build_orbit_periods [active|stations] once per
CelesTrak GP update at most (two hours). See https://celestrak.org/usage-policy.php
and https://celestrak.org/NORAD/documentation/gp-data-formats.php.
Only frequency counts and the UTC date span survive the in-memory import.
"""
import argparse
from collections import Counter
import csv
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import io
import json
from pathlib import Path
import subprocess
import time


DEST = Path(__file__).resolve().parents[2] / "qml/components/engine/RelationCloudOrbitPeriods.js"
GP = "https://celestrak.org/NORAD/elements/gp.php?GROUP={}&FORMAT=CSV"


def fetch(url):
    # CelesTrak requests compression, no redirects and no retries on errors.
    limit = 16_000_000
    result = subprocess.run(
        ["curl", "--disable", "--proto", "=https", "--compressed", "--max-time", "120",
         "--max-filesize", str(limit), "--silent", "--fail", "--write-out", "%{http_code}", url],
        capture_output=True, timeout=130,
    )
    payload, code = result.stdout[:-3], result.stdout[-3:]
    if result.returncode or code != b"200" or not 1 <= len(payload) <= limit:
        raise ValueError(f"CelesTrak GP download failed (HTTP {int(code) if code.isdigit() else 0}, "
                         f"curl {result.returncode}). No retry.")
    return payload


def aggregate(payload, group):
    rows = csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
    if not {"MEAN_MOTION", "EPOCH"} <= set(rows.fieldnames or ()):
        raise ValueError("Missing OMM fields")
    bins = Counter()
    first, last, omitted = date.max, date.min, 0
    for row in rows:
        if None in row or None in row.values():
            raise ValueError("Incomplete OMM record")
        n = Decimal(row["MEAN_MOTION"])
        if not n.is_finite() or n <= 0:
            raise ValueError("Invalid mean motion")
        hundredths = int((100*n).to_integral_value(rounding=ROUND_HALF_UP))
        if not hundredths:
            omitted += 1
            continue
        day = date.fromisoformat(row["EPOCH"][:10])
        first, last = min(first, day), max(last, day)
        bins[hundredths] += 1
    if not bins:
        raise ValueError("No usable GP records")
    periods = [[n/100, bins[n]] for n in sorted(bins)]
    source = dict(group=group, first=first.isoformat(), last=last.isoformat(),
                  count=sum(bins.values()), omitted=omitted)
    return periods, source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=("active", "stations"), default="active", nargs="?")
    group = parser.parse_args().group
    if DEST.exists() and time.time() - DEST.stat().st_mtime < 7200:
        raise SystemExit("Reuse the recent snapshot. CelesTrak GP updates every two hours.")
    url = GP.format(group)
    periods, source = aggregate(fetch(url), group)
    data = (f"// python -m tools.world.build_orbit_periods {group}\n"
            f"// CelesTrak GP CSV {url}\n"
            "// [mean motion rounded to 0.01 revolutions/day, records]. Minutes = 1440 / motion.\n"
            "// first and last are UTC epoch dates. omitted counts records rounded to zero.\n")
    for name, value in (("periodSource", source), ("periods", periods)):
        data += f"export const {name}=" + json.dumps(value, separators=(",", ":"), allow_nan=False) + ";\n"
    DEST.write_text(data, encoding="utf-8", newline="\n")
    print("CelesTrak GP", source, len(periods), "bins,", len(data.encode()), "bytes")


if __name__ == "__main__":
    main()
