"""Excel/CSV import -> normalised rows -> validated TestCase rows.

Handles the real-world messiness of the team's `testcases.csv`:
* leading unnamed index column
* header aliases with different case / spacing / slashes ("Cable/Dongle")
* quoted cells containing bare newlines
* utf-8-sig / gb18030 / latin-1 encodings
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from sqlalchemy import func, select

from ..db import db
from ..models import TestCase

MAX_ROWS = 20_000
MAX_BYTES = 10 * 1024 * 1024
MAX_ERRORS_SHOWN = 200

FIELD_LIMITS = {"unit": 200, "category": 200, "usb_port": 200, "cable_dongle": 200, "steps": 20_000}
REQUIRED_FIELDS = ("unit", "steps")
FIELDS = ("unit", "cable_dongle", "category", "usb_port", "steps", "estimate_minutes")

HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "unit": ("unit", "dut", "device", "machine"),
    "cable_dongle": ("cabledongle", "cable", "dongle", "accessory"),
    "category": ("category", "type", "devicetype", "class"),
    "usb_port": ("usbport", "port", "usb", "connector", "interface"),
    "steps": ("scheduletest", "steps", "teststeps", "testcase", "description", "content", "testcontent"),
    "estimate_minutes": (
        "tsttestimatetime", "tsttestimate", "estimatetime", "estimate", "estimates",
        "estimatemin", "estimateminutes", "estmin", "estminutes",
        "minutes", "minute", "mins", "min", "tstt", "workload", "time", "timemin",
    ),
}
_ALIAS_LOOKUP = {alias: fld for fld, aliases in HEADER_ALIASES.items() for alias in aliases}

ALLOWED_SUFFIXES = {".csv": "csv", ".txt": "csv", ".xlsx": "xlsx", ".xlsm": "xlsx"}


class ImportError_(ValueError):
    """Raised for whole-file problems (bad type, too large, no header)."""


@dataclass
class RowError:
    line: int
    field: str
    message: str

    def as_text(self) -> str:
        return f"row {self.line} [{self.field}]: {self.message}"


@dataclass
class ParseResult:
    rows: list[dict[str, Any]] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    mapping: dict[str, str] = field(default_factory=dict)      # header text -> field
    unmapped: list[str] = field(default_factory=list)
    skipped_empty: int = 0
    truncated: bool = False

    @property
    def ok(self) -> bool:
        return bool(self.rows) and not self.errors

    def error_text(self, limit: int = MAX_ERRORS_SHOWN) -> str:
        shown = self.errors[:limit]
        text = "\n".join(e.as_text() for e in shown)
        if len(self.errors) > limit:
            text += f"\n... and {len(self.errors) - limit} more"
        return text


@dataclass
class ImportOutcome:
    created: list[TestCase] = field(default_factory=list)
    skipped_duplicates: int = 0
    errors: list[RowError] = field(default_factory=list)


def _norm_header(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def map_headers(headers: Iterable[Any]) -> tuple[dict[int, str], dict[str, str], list[str]]:
    """Return (index->field, header->field, unmapped header texts)."""
    index_map: dict[int, str] = {}
    text_map: dict[str, str] = {}
    unmapped: list[str] = []
    taken: set[str] = set()
    for idx, raw in enumerate(headers):
        text = str(raw or "").strip()
        if not text:
            continue  # unnamed index column in testcases.csv
        key = _norm_header(text)
        fld = _ALIAS_LOOKUP.get(key)
        if fld and fld not in taken:
            index_map[idx] = fld
            text_map[text] = fld
            taken.add(fld)
        else:
            unmapped.append(text)
    return index_map, text_map, unmapped


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _clean(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    return text.strip()


def _parse_estimate(raw: Any) -> tuple[float | None, str | None]:
    text = _clean(raw)
    if not text:
        return 0.0, None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(min|mins|minute|minutes|m|分钟)?", text, flags=re.IGNORECASE)
    if not m:
        return None, f"invalid estimate {raw!r}; expected a number of minutes"
    try:
        return float(m.group(1)), None
    except ValueError:  # pragma: no cover - regex guarantees digits
        return None, f"invalid estimate {raw!r}"


def _validate(line_no: int, data: dict[str, Any], errors: list[RowError]) -> dict[str, Any] | None:
    for fld in REQUIRED_FIELDS:
        if not _clean(data.get(fld)):
            errors.append(RowError(line_no, fld, "required value is empty"))
    for fld, limit in FIELD_LIMITS.items():
        value = _clean(data.get(fld))
        if len(value) > limit:
            errors.append(RowError(line_no, fld, f"too long ({len(value)} > {limit} chars)"))
    estimate, err = _parse_estimate(data.get("estimate_minutes"))
    if err:
        errors.append(RowError(line_no, "estimate_minutes", err))
    if any(e.line == line_no for e in errors):
        return None
    return {
        "unit": _clean(data.get("unit")),
        "cable_dongle": _clean(data.get("cable_dongle")),
        "category": _clean(data.get("category")),
        "usb_port": _clean(data.get("usb_port")),
        "steps": _clean(data.get("steps")),
        "estimate_minutes": float(estimate or 0.0),
    }


def parse_csv_text(text: str) -> ParseResult:
    result = ParseResult()
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        headers = next(reader)
    except StopIteration:
        raise ImportError_("file is empty") from None
    index_map, result.mapping, result.unmapped = map_headers(headers)
    if not index_map:
        raise ImportError_("no recognisable header column; expected Unit / Category / Schedule Test ...")

    for offset, raw_row in enumerate(reader):
        line_no = offset + 2  # 1-based, header is row 1
        if offset >= MAX_ROWS:
            result.truncated = True
            break
        if not any(_clean(c) for c in raw_row):
            result.skipped_empty += 1
            continue
        data = {index_map[i]: raw_row[i] for i in index_map if i < len(raw_row)}
        row = _validate(line_no, data, result.errors)
        if row:
            row["_line"] = line_no
            result.rows.append(row)
    return result


def parse_csv_bytes(raw: bytes) -> ParseResult:
    return parse_csv_text(_decode(raw))


def parse_xlsx_bytes(raw: bytes) -> ParseResult:
    from openpyxl import load_workbook

    result = ParseResult()
    try:
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ImportError_(f"cannot read workbook: {exc}") from exc
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        headers = list(next(rows_iter))
    except StopIteration:
        raise ImportError_("workbook is empty") from None
    index_map, result.mapping, result.unmapped = map_headers(headers)
    if not index_map:
        raise ImportError_("no recognisable header row in the workbook")

    for offset, raw_row in enumerate(rows_iter):
        line_no = offset + 2
        if offset >= MAX_ROWS:
            result.truncated = True
            break
        if raw_row is None or not any(_clean(c) for c in raw_row):
            result.skipped_empty += 1
            continue
        data = {index_map[i]: raw_row[i] for i in index_map if i < len(raw_row)}
        row = _validate(line_no, data, result.errors)
        if row:
            row["_line"] = line_no
            result.rows.append(row)
    wb.close()
    return result


def parse_upload(filename: str, raw: bytes) -> ParseResult:
    suffix = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    kind = ALLOWED_SUFFIXES.get(suffix)
    if kind is None:
        raise ImportError_(f"unsupported file type {suffix or filename!r}; use .csv or .xlsx")
    if len(raw) > MAX_BYTES:
        raise ImportError_(f"file too large ({len(raw)} bytes > {MAX_BYTES})")
    return parse_csv_bytes(raw) if kind == "csv" else parse_xlsx_bytes(raw)


def _existing_fingerprints(fingerprints: list[str]) -> set[str]:
    found: set[str] = set()
    for i in range(0, len(fingerprints), 500):
        chunk = fingerprints[i : i + 500]
        found.update(db.session.execute(select(TestCase.fingerprint).where(TestCase.fingerprint.in_(chunk))).scalars())
    return found


def create_cases(rows: list[dict[str, Any]], actor_id: int | None, source_file: str) -> ImportOutcome:
    """Persist parsed rows as TestCases in one transaction (fingerprint dedupe)."""
    outcome = ImportOutcome()
    if not rows:
        return outcome

    fingerprints = [
        TestCase.compute_fingerprint(r["unit"], r["category"], r["usb_port"], r["cable_dongle"], r["steps"])
        for r in rows
    ]
    seen = _existing_fingerprints(fingerprints)
    max_id = int(db.session.execute(select(func.max(TestCase.id))).scalar() or 0)

    fresh: list[dict[str, Any]] = []
    for row, fp in zip(rows, fingerprints, strict=True):
        if fp in seen:
            outcome.skipped_duplicates += 1
            continue
        seen.add(fp)  # dedupe inside the same file too
        max_id += 1
        fresh.append(
            {
                "code": f"TC-{max_id:05d}",
                "unit": row["unit"],
                "cable_dongle": row["cable_dongle"],
                "category": row["category"],
                "usb_port": row["usb_port"],
                "steps": row["steps"],
                "estimate_minutes": row["estimate_minutes"],
                "fingerprint": fp,
                "source_file": source_file[:255],
                "created_by": actor_id,
            }
        )

    batch: list[TestCase] = []
    for payload in fresh:
        case = TestCase(**payload)
        db.session.add(case)
        batch.append(case)
        if len(batch) >= 500:
            db.session.flush()
            outcome.created.extend(batch)
            batch = []
    if batch:
        db.session.flush()
        outcome.created.extend(batch)
    return outcome
