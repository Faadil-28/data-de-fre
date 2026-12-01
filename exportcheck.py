"""Compare two CSV exports before loading them into a warehouse."""

import argparse
import csv
import json
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from html import escape
from pathlib import Path


def is_numeric(value):
    try:
        return Decimal(value).is_finite()
    except InvalidOperation:
        return False


def profile(path, delimiter):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        header = next(reader, None)
        if not header or any(not name.strip() for name in header):
            raise ValueError(f"{path.name}: missing column name or header")
        if len(set(header)) != len(header):
            raise ValueError(f"{path.name}: duplicate column name")
        missing, numbers = Counter(), Counter()
        rows = 0
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f"{path.name}: expected {len(header)} fields at line {reader.line_num}, got {len(row)}")
            rows += 1
            for name, field in zip(header, row):
                value = field.strip()
                if not value:
                    missing[name] += 1
                elif is_numeric(value):
                    numbers[name] += 1
    return {
        "file": path.name, "rows": rows,
        "columns": {name: {"blank": missing[name], "numeric": numbers[name]} for name in header},
    }


def compare(before, after, threshold):
    findings = []

    def record(level, rule, column, detail):
        findings.append(dict(level=level, rule=rule, column=column, detail=detail))

    if not after["rows"]:
        record("error", "empty_export", None, "Current export contains a header and zero records.")
    for name, old in before["columns"].items():
        new = after["columns"].get(name)
        if new is None:
            record("error", "removed_column", name, "Present in the baseline only.")
            continue
        old_filled = before["rows"] - old["blank"]
        new_filled = after["rows"] - new["blank"]
        if old_filled and old["numeric"] == old_filled and new["numeric"] < new_filled:
            count = new_filled - new["numeric"]
            record("error", "numeric_drift", name, f"{count} nonblank values no longer parse as finite numbers.")
        if before["rows"] and after["rows"]:
            # Compare exact fractions, including at the configured boundary.
            difference = (new["blank"] * before["rows"] - old["blank"] * after["rows"]) * 100
            denominator = before["rows"] * after["rows"]
            if difference > 0 and difference >= threshold * denominator:
                record("error", "blank_increase", name, f"Blank rate increased by {difference / denominator:.2f} percentage points.")
    for name in after["columns"]:
        if name not in before["columns"]:
            record("info", "added_column", name, "New in the current export.")
    return dict(baseline=before, current=after, blank_threshold_pp=threshold,
                status="review" if any(f["level"] == "error" for f in findings) else "pass",
                findings=findings)


def html_report(report):
    def cell(value):
        return escape(str(value))

    before, after = report["baseline"], report["current"]
    rows = "".join(
        f"<tr><td>{cell(f['level'])}</td><td>{cell(f['rule'])}</td>"
        f"<td>{cell(f['column'] or 'Entire export')}</td><td>{cell(f['detail'])}</td></tr>"
        for f in report["findings"]
    ) or '<tr><td colspan="4">No drift rules triggered.</td></tr>'
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>ExportCheck report</title>
<style>body{{max-width:56rem;margin:4rem auto;padding:0 1rem;color:#102f38;font:1rem/1.55 system-ui}}
h1{{line-height:1.15}}th,td{{text-align:left;padding:.6rem;border-bottom:1px solid #becdca}}
th{{background:#edf6f2}}section{{overflow-x:auto}}table{{width:100%;border-collapse:collapse}}</style>
<main><header>ExportCheck</header><h1>{'Review before loading' if report['status']=='review' else 'Checks passed'}</h1>
<p>Baseline: <b>{cell(before['file'])}</b> ({before['rows']:,} rows).<br>
Current: <b>{cell(after['file'])}</b> ({after['rows']:,} rows).</p>
<p>Blank-rate alert threshold: {report['blank_threshold_pp']} percentage points.</p>
<section><table><caption>Comparison findings</caption><thead><tr><th>Level</th><th>Rule</th>
<th>Column</th><th>Evidence</th></tr></thead><tbody>{rows}</tbody></table></section></main></html>"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--delimiter", choices=[",", ";", "|"], default=",")
    parser.add_argument("--blank-threshold", type=int, default=10, metavar="PP",
                        help="minimum increase in percentage points to flag (default: 10)")
    parser.add_argument("--format", choices=["json", "html"], default="json")
    parser.add_argument("--fail-on-drift", action="store_true", help="exit 1 for review findings")
    args = parser.parse_args(argv)
    if not 0 <= args.blank_threshold <= 100:
        parser.error("--blank-threshold must be between 0 and 100")
    try:
        baseline = profile(args.baseline, args.delimiter)
        current = profile(args.current, args.delimiter)
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        parser.exit(2, f"Input error: {exc}\n")
    result = compare(baseline, current, args.blank_threshold)
    print(html_report(result) if args.format == "html" else json.dumps(result, indent=2))
    return int(args.fail_on_drift and result["status"] == "review")


if __name__ == "__main__":
    sys.exit(main())
