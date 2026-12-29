"""Report export in the team's own 10-column format, all three file types."""

from __future__ import annotations

import csv
import io

from tsm.db import db
from tsm.models import User
from tsm.services import exporter
from tsm.views.execute import _submit

EXPECTED_HEADERS = [
    "", "Unit", "Cable/Dongle", "Category", "USB port", "Schedule Test",
    "Test Result", "TSTT estimate time", "Engineer", "Associated Radars/Notes",
]


def _record_some(seeded):
    """Record results through the real code path (versions + timestamps authentic)."""
    for idx, item in enumerate(seeded["items"]):
        actor = db.session.get(User, item.assignee_id)
        result = ("pass", "fail", "blocked", "na")[idx % 4]
        notes = "s125565 does not enumerate" if result == "fail" else None
        _submit(actor, item.id, result, notes, None, "127.0.0.1")


def test_csv_matches_the_report_template(app, seeded):
    _record_some(seeded)
    payload, filename = exporter.export_csv(seeded["plan"].id)
    assert payload.startswith(b"\xef\xbb\xbf")
    assert filename.endswith(".csv")
    text = payload.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text, newline="")))
    assert rows[0] == EXPECTED_HEADERS
    assert len(rows) == len(seeded["items"]) + 1
    assert {r[6] for r in rows[1:]} == {"Pass", "Fail", "Blocked", "N/A"}
    assert "\r\n" in text  # Excel/Numbers friendly
    first_case = seeded["cases"][0]
    assert rows[1][1] == first_case.unit
    assert float(rows[1][7]) == first_case.estimate_minutes


def test_multiline_cells_survive_csv(app, seeded):
    seeded["cases"][0].steps = "line one\nline two"
    db.session.commit()
    payload, _ = exporter.export_csv(seeded["plan"].id)
    rows = list(csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline="")))
    assert rows[1][5] == "line one\nline two"


def test_xlsx_reads_back(app, seeded):
    from openpyxl import load_workbook

    _record_some(seeded)
    payload, filename = exporter.export_xlsx(seeded["plan"].id)
    assert filename.endswith(".xlsx")
    wb = load_workbook(io.BytesIO(payload))
    ws = wb["Test Report"]
    assert [c.value or "" for c in ws[1]] == EXPECTED_HEADERS
    assert ws.freeze_panes == "A2"
    assert ws.max_row == len(seeded["items"]) + 1
    first_case = seeded["cases"][0]
    assert ws.cell(row=2, column=2).value == first_case.unit
    assert ws.cell(row=2, column=8).value == first_case.estimate_minutes
    # result cells are colour coded
    assert ws.cell(row=2, column=7).font.color.rgb.endswith("198754")


def test_numbers_template_is_built_header_only(app, seeded):
    template = exporter.build_report_template()
    assert template.exists()
    from numbers_parser import Document

    table = Document(str(template)).sheets[0].tables[0]
    assert table.num_rows == 1
    assert [(table.cell(0, c).value or "") for c in range(10)] == EXPECTED_HEADERS


def test_numbers_export_roundtrip(app, seeded):
    from numbers_parser import Document

    _record_some(seeded)
    path, filename = exporter.export_numbers(seeded["plan"].id)
    try:
        assert filename.endswith(".numbers")
        table = Document(str(path)).sheets[0].tables[0]
        assert table.num_rows == len(seeded["items"]) + 1
        assert [(table.cell(0, c).value or "") for c in range(10)] == EXPECTED_HEADERS

        first_case = seeded["cases"][0]
        assert table.cell(1, 1).value == first_case.unit
        assert table.cell(1, 4).value == first_case.usb_port
        # Numbers stores 10 as 10.000000000000002 - compare with a tolerance
        assert abs(float(table.cell(1, 7).value) - first_case.estimate_minutes) < 1e-6
        assert table.cell(1, 6).value == "Pass"
        assert table.cell(1, 8).value  # engineer name
        # the Fail row carries its notes
        assert "s125565" in str(table.cell(2, 9).value)
        # row numbers are 1..N
        assert [table.cell(r, 0).value for r in (1, 2)] == [1.0, 2.0]
    finally:
        path.unlink(missing_ok=True)


def test_export_filename_is_slugged(app, seeded):
    seeded["plan"].title = "Round 3 / X123a:BIO (final)"
    db.session.commit()
    _, filename = exporter.export_csv(seeded["plan"].id)
    assert filename.startswith("Round_3_X123a_BIO_final_USB_Test_")
    assert " " not in filename and "/" not in filename


def test_export_endpoints(client, login, seeded):
    login("lead")
    plan_id = seeded["plan"].id
    resp = client.get(f"/plans/{plan_id}/export.csv")
    assert resp.status_code == 200
    assert "attachment" in resp.headers["Content-Disposition"]
    assert resp.data.startswith(b"\xef\xbb\xbf")

    resp = client.get(f"/plans/{plan_id}/export.xlsx")
    assert resp.status_code == 200
    assert resp.data[:2] == b"PK"

    resp = client.get(f"/plans/{plan_id}/export.numbers")
    assert resp.status_code == 200
    assert resp.data[:4] == b"PK\x03\x04"  # .numbers is a zip container
    resp.close()  # releases the streamed temp file


def test_unknown_export_format_404s(client, login, seeded):
    login("lead")
    assert client.get(f"/plans/{seeded['plan'].id}/export.pdf").status_code == 404


def test_other_group_cannot_export(client, login, seeded):
    login("outsider")
    assert client.get(f"/plans/{seeded['plan'].id}/export.csv").status_code == 403


def test_export_of_empty_plan_has_only_headers(app, seeded):
    from tsm.services import plans as plan_service

    plan = plan_service.create_plan(title="Empty", group_id=seeded["group"].id, created_by=None)
    db.session.commit()
    payload, _ = exporter.export_csv(plan.id)
    rows = list(csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline="")))
    assert len(rows) == 1
    assert rows[0] == EXPECTED_HEADERS
