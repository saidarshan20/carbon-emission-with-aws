"""Strict UTF-8 CSV input; no spreadsheet formulas or arbitrary files are executed."""

import csv
import io


class InputError(ValueError):
    """A file cannot be interpreted as the expected input contract."""


def read_csv(data: bytes, required_fields: tuple[str, ...], *, max_rows: int = 10000) -> list[dict]:
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InputError("Upload a UTF-8 CSV. Benchmark files use a separate inspection workflow.") from exc
    if "\x00" in content:
        raise InputError("CSV contains null bytes.")
    try:
        reader = csv.DictReader(io.StringIO(content, newline=""), strict=True)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)):
            raise InputError("Duplicate CSV column names are not allowed.")
        missing = sorted(set(required_fields) - set(headers))
        if missing:
            raise InputError("Missing CSV columns: " + ", ".join(missing))
        rows = []
        for row in reader:
            if len(rows) >= max_rows:
                raise InputError(f"CSV exceeds the {max_rows:,} record limit.")
            if None in row or any(value is None for value in row.values()):
                raise InputError(f"CSV record {len(rows) + 1} has a different number of fields than the header.")
            rows.append({key: value.strip() for key, value in row.items()})
    except csv.Error as exc:
        raise InputError(f"Malformed CSV: {exc}") from exc
    if not rows:
        raise InputError("CSV must contain at least one activity or factor record.")
    return rows
