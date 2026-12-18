"""Compare two BOM exports and report changes by designator."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import sys
from typing import Any


def _read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(text.splitlines(), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError(f"{path}: missing CSV header")
    headers = [header.strip() for header in reader.fieldnames if header is not None]
    rows: list[dict[str, str]] = []
    for row in reader:
        cleaned = {
            (key.strip() if key else ""): (value or "").strip()
            for key, value in row.items()
            if key is not None
        }
        if any(value for value in cleaned.values()):
            rows.append(cleaned)
    return headers, rows


def _natural_key(value: str) -> list[object]:
    return [
        (0, int(part)) if part.isdigit() else (1, part.casefold())
        for part in re.split(r"(\d+)", value)
    ]


def _index_bom(
    path: Path,
    headers: list[str],
    rows: list[dict[str, str]],
    designator_column: str,
) -> tuple[dict[str, dict[str, str]], list[str]]:
    header_map = {header.casefold(): header for header in headers}
    actual_key = header_map.get(designator_column.casefold())
    if actual_key is None:
        raise ValueError(f"{path}: designator column {designator_column!r} was not found; headers: {', '.join(headers)}")

    indexed: dict[str, dict[str, str]] = {}
    duplicates: list[str] = []
    for row_number, row in enumerate(rows, 2):
        designators = [part for part in re.split(r"[,;\s]+", row.get(actual_key, "")) if part]
        if not designators:
            continue
        values = {key.casefold(): value for key, value in row.items()}
        for designator in designators:
            normalized = designator.strip().upper()
            if normalized in indexed:
                duplicates.append(f"{path}:{row_number}: duplicate designator {normalized}")
            else:
                indexed[normalized] = values
    return indexed, duplicates


def compare_boms(
    old_path: Path,
    new_path: Path,
    designator_column: str,
    requested_columns: list[str] | None,
) -> dict[str, Any]:
    old_headers, old_rows = _read_rows(old_path)
    new_headers, new_rows = _read_rows(new_path)
    old_index, old_duplicates = _index_bom(old_path, old_headers, old_rows, designator_column)
    new_index, new_duplicates = _index_bom(new_path, new_headers, new_rows, designator_column)
    if old_duplicates or new_duplicates:
        raise ValueError("\n".join(old_duplicates + new_duplicates))

    old_header_map = {header.casefold(): header for header in old_headers}
    new_header_map = {header.casefold(): header for header in new_headers}
    if requested_columns:
        compare_keys = [column.casefold() for column in requested_columns]
        missing = [column for column in requested_columns if column.casefold() not in old_header_map or column.casefold() not in new_header_map]
        if missing:
            raise ValueError("comparison columns must appear in both files: " + ", ".join(missing))
    else:
        compare_keys = sorted(
            (set(old_header_map) & set(new_header_map)) - {designator_column.casefold()}
        )
    if not compare_keys:
        raise ValueError("no shared comparison columns found; pass --columns explicitly")

    added: list[str] = []
    removed: list[str] = []
    changed: list[dict[str, Any]] = []
    common = old_index.keys() & new_index.keys()
    for designator in sorted(new_index.keys() - old_index.keys(), key=_natural_key):
        added.append(designator)
    for designator in sorted(old_index.keys() - new_index.keys(), key=_natural_key):
        removed.append(designator)
    for designator in sorted(common, key=_natural_key):
        changes = []
        for column in compare_keys:
            before = old_index[designator].get(column, "")
            after = new_index[designator].get(column, "")
            if before != after:
                display_name = new_header_map.get(column, old_header_map.get(column, column))
                changes.append({"column": display_name, "old": before, "new": after})
        if changes:
            changed.append({"designator": designator, "changes": changes})
    return {
        "old_file": str(old_path),
        "new_file": str(new_path),
        "designator_column": designator_column,
        "compared_columns": [new_header_map.get(column, old_header_map.get(column, column)) for column in compare_keys],
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged_count": len(common) - len(changed),
        "summary": {"added": len(added), "removed": len(removed), "changed": len(changed), "unchanged": len(common) - len(changed)},
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bom-review",
        description="Compare two CSV BOM exports by reference designator.",
    )
    parser.add_argument("old", type=Path, help="previous BOM CSV/TSV export")
    parser.add_argument("new", type=Path, help="new BOM CSV/TSV export")
    parser.add_argument("--designator-column", default="Designator", help="column containing reference designators")
    parser.add_argument("--columns", help="comma-separated fields to compare; default is all shared fields except designators")
    parser.add_argument("--json", action="store_true", help="print a machine-readable JSON report")
    return parser


def main() -> int:
    args = _parser().parse_args()
    for path in (args.old, args.new):
        if not path.is_file():
            print(f"bom-review: file not found: {path}", file=sys.stderr)
            return 2
    columns = [part.strip() for part in args.columns.split(",") if part.strip()] if args.columns else None
    try:
        report = compare_boms(args.old, args.new, args.designator_column, columns)
    except (OSError, UnicodeError, ValueError, csv.Error) as exc:
        print(f"bom-review: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    summary = report["summary"]
    print(f"BOM change summary: +{summary['added']} added, -{summary['removed']} removed, ~{summary['changed']} changed, ={summary['unchanged']} unchanged")
    if report["added"]:
        print("Added: " + ", ".join(report["added"]))
    if report["removed"]:
        print("Removed: " + ", ".join(report["removed"]))
    for item in report["changed"]:
        print(f"Changed {item['designator']}:")
        for change in item["changes"]:
            print(f"  {change['column']}: {change['old']!r} -> {change['new']!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
