"""Report export in the team's own format.

All three formats emit the *same* 10 columns, in the same order as
`testreport.numbers`:

    (index) | Unit | Cable/Dongle | Category | USB port | Schedule Test
            | Test Result | TSTT estimate time | Engineer | Associated Radars/Notes

`.numbers` is produced by copying a header-only template and filling rows with
numbers-parser, then re-opening the file to verify what was written (Numbers
encodes 99 as 99.00000000000001, so numeric comparisons must use a tolerance).
"""

from __future__ import annotations

import csv
import io
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from flask import current_app
from sqlalchemy import select

from ..db import db
from ..models import RESULT_LABELS, PlanItem, TestCase, TestPlan, User
from ..timeutil import to_local, utcnow

# (row key, template header). The first column is the row index; its header cell
# is empty in the team's template.
REPORT_COLUMNS: list[tuple[str, str]] = [
    ("no", ""),
    ("unit", "Unit"),
    ("cable_dongle", "Cable/Dongle"),
    ("category", "Category"),
    ("usb_port", "USB port"),
    ("steps", "Schedule Test"),
    ("result", "Test Result"),
    ("estimate_minutes", "TSTT estimate time"),
    ("engineer", "Engineer"),
    ("notes", "Associated Radars/Notes"),
]
EXPECTED_HEADERS = [title for _, title in REPORT_COLUMNS]
RESULT_COLORS = {"Pass": "198754", "Fail": "DC3545", "Blocked": "FD7E14", "N/A": "6C757D"}
COLUMN_WIDTHS = [6, 14, 16, 18, 16, 80, 12, 12, 16, 34]


class ReportError(RuntimeError):
    pass


# --- rows -------------------------------------------------------------------


def plan_rows(plan_id: int) -> list[dict[str, Any]]:
    stmt = (
        select(PlanItem, TestCase, User)
        .join(TestCase, TestCase.id == PlanItem.case_id)
        .outerjoin(User, User.id == PlanItem.assignee_id)
        .where(PlanItem.plan_id == plan_id)
        .order_by(PlanItem.id)
    )
    rows: list[dict[str, Any]] = []
    for idx, (item, case, user) in enumerate(db.session.execute(stmt), start=1):
        rows.append(
            {
                "no": idx,
                "unit": case.unit,
                "cable_dongle": case.cable_dongle or "",
                "category": case.category,
                "usb_port": case.usb_port,
                "steps": case.steps,
                "result": RESULT_LABELS.get(item.result, "") if item.result else "",
                "estimate_minutes": round(float(case.estimate_minutes or 0.0), 2),
                "engineer": user.name if user else "",
                "notes": item.notes or "",
            }
        )
    return rows


def _get_plan(plan_id: int) -> TestPlan:
    plan = db.session.get(TestPlan, plan_id)
    if plan is None:
        raise ReportError("plan not found")
    return plan


def _slug(value: str, limit: int = 60) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_")
    return (slug or "plan")[:limit]


def report_filename(plan: TestPlan, ext: str) -> str:
    stamp = to_local(utcnow()).strftime("%Y%m%d")
    group = plan.group.name if plan.group else "group"
    return f"{_slug(plan.title)}_{_slug(group)}_{stamp}.{ext}"


# --- csv --------------------------------------------------------------------


def export_csv(plan_id: int) -> tuple[bytes, str]:
    plan = _get_plan(plan_id)
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow(EXPECTED_HEADERS)
    for row in plan_rows(plan_id):
        writer.writerow([row[key] for key, _ in REPORT_COLUMNS])
    return ("\ufeff" + buf.getvalue()).encode("utf-8"), report_filename(plan, "csv")


# --- xlsx -------------------------------------------------------------------


def export_xlsx(plan_id: int) -> tuple[bytes, str]:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    plan = _get_plan(plan_id)
    wb = Workbook()
    ws = wb.active
    ws.title = "Test Report"
    ws.append(EXPECTED_HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="E9ECEF")
        cell.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(EXPECTED_HEADERS))}1"

    keys = [key for key, _ in REPORT_COLUMNS]
    result_col = keys.index("result") + 1
    steps_col = keys.index("steps") + 1
    for row in plan_rows(plan_id):
        ws.append([row[key] for key in keys])
        result_cell = ws.cell(row=ws.max_row, column=result_col)
        color = RESULT_COLORS.get(str(result_cell.value))
        if color:
            result_cell.font = Font(color=color, bold=True)
        ws.cell(row=ws.max_row, column=steps_col).alignment = Alignment(wrap_text=True, vertical="top")

    for idx, width in enumerate(COLUMN_WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue(), report_filename(plan, "xlsx")


# --- numbers ----------------------------------------------------------------


def template_paths() -> tuple[Path, Path]:
    return Path(current_app.config["REPORT_TEMPLATE_SOURCE"]), Path(current_app.config["REPORT_TEMPLATE_PATH"])


def build_report_template() -> Path:
    """Create the header-only .numbers template from the team's sample report."""
    from numbers_parser import Document

    source, target = template_paths()
    if not source.exists():
        raise ReportError(f"report template source not found: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)

    doc = Document(str(target))
    table = doc.sheets[0].tables[0]
    if table.num_rows > 1:
        # numbers-parser signature: delete_row(num_rows=<how many>, start_row=<index>)
        table.delete_row(num_rows=table.num_rows - 1, start_row=1)
    doc.save(str(target))
    _verify_template_headers(target)
    return target


def ensure_report_template() -> Path:
    _, target = template_paths()
    if not target.exists():
        return build_report_template()
    return target


def _verify_template_headers(path: Path) -> list[str]:
    from numbers_parser import Document

    table = Document(str(path)).sheets[0].tables[0]
    found = [(table.cell(0, c).value or "") for c in range(len(EXPECTED_HEADERS))]
    if found != EXPECTED_HEADERS:
        raise ReportError(
            "Report template header mismatch: "
            f"expected {EXPECTED_HEADERS}, found {found}"
        )
    return found


def _numbers_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, float):
        return round(value, 2)
    return value


def export_numbers(plan_id: int) -> tuple[Path, str]:
    """Fill the template and return (path to a temp .numbers file, filename).

    The caller streams the file and deletes it afterwards.
    """
    from numbers_parser import Document

    plan = _get_plan(plan_id)
    template = ensure_report_template()
    _verify_template_headers(template)

    handle = tempfile.NamedTemporaryFile(suffix=".numbers", delete=False)
    handle.close()
    target = Path(handle.name)
    shutil.copyfile(template, target)

    rows = plan_rows(plan_id)
    doc = Document(str(target))
    table = doc.sheets[0].tables[0]
    if rows:
        table.add_row(num_rows=len(rows))
    for r, row in enumerate(rows, start=1):
        for c, (key, _) in enumerate(REPORT_COLUMNS):
            table.write(r, c, _numbers_value(row[key]))
    doc.save(str(target))

    _verify_numbers_output(target, rows)
    return target, report_filename(plan, "numbers")


def _verify_numbers_output(path: Path, rows: list[dict[str, Any]]) -> None:
    """Re-open the written file and check shape + a sample of cells."""
    from numbers_parser import Document

    table = Document(str(path)).sheets[0].tables[0]
    if table.num_rows != len(rows) + 1:
        raise ReportError(f"written report has {table.num_rows} rows, expected {len(rows) + 1}")
    if table.num_cols < len(EXPECTED_HEADERS):
        raise ReportError(f"written report has {table.num_cols} columns, expected {len(EXPECTED_HEADERS)}")
    for r, row in enumerate(rows[:20], start=1):
        written_unit = table.cell(r, 1).value or ""
        if written_unit != row["unit"]:
            raise ReportError(f"row {r} Unit mismatch: {written_unit!r} != {row['unit']!r}")
        written_est = table.cell(r, 7).value
        if written_est is not None and abs(float(written_est) - row["estimate_minutes"]) > 1e-6:
            raise ReportError(f"row {r} estimate mismatch: {written_est} != {row['estimate_minutes']}")


FORMATS = {
    "csv": export_csv,
    "xlsx": export_xlsx,
    "numbers": export_numbers,
}
