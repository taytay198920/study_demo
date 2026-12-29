"""CSV/XLSX parsing and validation against the team's real sample file."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from tsm.services import importer

SAMPLE = Path(__file__).resolve().parent.parent / "testcases.csv"


def test_real_sample_parses():
    parsed = importer.parse_csv_bytes(SAMPLE.read_bytes())
    assert parsed.errors == []
    assert len(parsed.rows) == 2
    first = parsed.rows[0]
    assert first["unit"] == "X123a:BIO"
    assert first["category"] == "Docking Station"
    assert first["usb_port"] == "USB-C/TB #1"
    assert first["cable_dongle"] == "/"
    assert first["estimate_minutes"] == 99.0
    # quoted cell with an embedded newline must survive as one row
    assert "\n" in parsed.rows[1]["steps"]


def test_header_aliases_and_unnamed_index_column():
    csv_text = ',Unit,Cable/Dongle,Category,USB port,Schedule Test,TSTT estimate time\n1,X1,/,Hub,USB-A #1,plug in,30\n'
    parsed = importer.parse_csv_text(csv_text)
    assert parsed.errors == []
    assert parsed.mapping["Cable/Dongle"] == "cable_dongle"
    assert parsed.mapping["Schedule Test"] == "steps"
    assert parsed.rows[0]["estimate_minutes"] == 30.0


def test_alternative_header_names():
    csv_text = "DUT,Type,Port,Accessory,Test Steps,Estimate (min)\nX1,Reader,USB-C #2,A214,do the thing,45\n"
    parsed = importer.parse_csv_text(csv_text)
    assert parsed.errors == []
    assert parsed.rows[0]["unit"] == "X1"
    assert parsed.rows[0]["category"] == "Reader"
    assert parsed.rows[0]["estimate_minutes"] == 45.0


def test_missing_required_fields_are_reported():
    csv_text = "Unit,Category,USB port,Schedule Test,TSTT estimate time\n,Hub,USB-A #1,steps here,10\n"
    parsed = importer.parse_csv_text(csv_text)
    assert parsed.rows == []
    assert any(e.field == "unit" for e in parsed.errors)


def test_bad_estimate_is_an_error():
    csv_text = "Unit,Category,Schedule Test,TSTT estimate time\nX1,Hub,steps,not-a-number\n"
    parsed = importer.parse_csv_text(csv_text)
    assert parsed.rows == []
    assert any(e.field == "estimate_minutes" for e in parsed.errors)


def test_overlong_value_is_an_error():
    csv_text = "Unit,Category,Schedule Test,TSTT estimate time\n" + "X" * 250 + ",Hub,steps,10\n"
    parsed = importer.parse_csv_text(csv_text)
    assert parsed.rows == []
    assert any("too long" in e.message for e in parsed.errors)


def test_empty_rows_are_skipped():
    csv_text = "Unit,Category,Schedule Test,TSTT estimate time\nX1,Hub,steps,10\n,,,\nX2,Hub,steps,10\n"
    parsed = importer.parse_csv_text(csv_text)
    assert parsed.skipped_empty == 1
    assert len(parsed.rows) == 2


def test_gbk_encoding_falls_back():
    csv_text = "Unit,Category,Schedule Test,TSTT estimate time\nX1,读卡器,插入并枚举,10\n"
    parsed = importer.parse_csv_bytes(csv_text.encode("gb18030"))
    assert parsed.errors == []
    assert parsed.rows[0]["category"] == "读卡器"


def test_unsupported_extension_rejected():
    with pytest.raises(importer.ImportError_):
        importer.parse_upload("cases.numbers", b"whatever")


def test_empty_file_rejected():
    with pytest.raises(importer.ImportError_):
        importer.parse_upload("cases.csv", b"")


def test_create_cases_dedupes_by_fingerprint(db, seeded):
    rows = [
        {"unit": "X1", "category": "Hub", "usb_port": "USB-A #1", "cable_dongle": "/", "steps": "brand new case", "estimate_minutes": 10.0},
        {"unit": "X1", "category": "Hub", "usb_port": "USB-A #1", "cable_dongle": "/", "steps": "brand new case", "estimate_minutes": 10.0},
    ]
    outcome = importer.create_cases(rows, seeded["users"]["lead"].id, "fixture.csv")
    db.session.commit()
    assert len(outcome.created) == 1  # duplicate inside the same file
    again = importer.create_cases(rows, seeded["users"]["lead"].id, "fixture.csv")
    db.session.commit()
    assert again.created == []
    assert again.skipped_duplicates == 2


def test_codes_are_sequential(db, seeded):
    rows = [
        {"unit": f"X{i}", "category": "Hub", "usb_port": "USB-A #1", "cable_dongle": "/", "steps": f"case {i}", "estimate_minutes": 5.0}
        for i in range(3)
    ]
    outcome = importer.create_cases(rows, None, "f.csv")
    db.session.commit()
    codes = [c.code for c in outcome.created]
    assert codes == sorted(codes)
    assert all(c.startswith("TC-") for c in codes)


def test_xlsx_roundtrip(db, seeded):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["Unit", "Cable/Dongle", "Category", "USB port", "Schedule Test", "TSTT estimate time"])
    ws.append(["X123a:BIO", "/", "Docking Station", "USB-C/TB #1", "plug and enumerate", 42])
    buf = io.BytesIO()
    wb.save(buf)

    parsed = importer.parse_upload("cases.xlsx", buf.getvalue())
    assert parsed.errors == []
    assert parsed.rows[0]["estimate_minutes"] == 42.0
    outcome = importer.create_cases(parsed.rows, None, "cases.xlsx")
    db.session.commit()
    assert len(outcome.created) == 1


def test_import_page_requires_lead_or_admin(client, login, seeded):
    login("member")
    assert client.get("/cases/import").status_code == 403


def test_import_upload_flow(client, login, seeded, db):
    from tsm.models import TestCase

    login("lead")
    before = db.session.query(TestCase).count()
    csv_text = "Unit,Cable/Dongle,Category,USB port,Schedule Test,TSTT estimate time\nNEW1,/,Hub,USB-A #9,new steps,12\n"
    resp = client.post(
        "/cases/import",
        data={"file": (io.BytesIO(csv_text.encode()), "new.csv")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    assert db.session.query(TestCase).count() == before + 1


def test_import_preview_does_not_write(client, login, seeded, db):
    from tsm.models import TestCase

    login("lead")
    before = db.session.query(TestCase).count()
    csv_text = "Unit,Category,Schedule Test,TSTT estimate time\nPRE1,Hub,preview steps,12\n"
    resp = client.post(
        "/cases/import",
        data={"file": (io.BytesIO(csv_text.encode()), "p.csv"), "preview": "1"},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    assert b"Rows parsed" in resp.data
    assert db.session.query(TestCase).count() == before


def test_import_with_errors_writes_nothing(client, login, seeded, db):
    from tsm.models import TestCase

    login("lead")
    before = db.session.query(TestCase).count()
    csv_text = "Unit,Category,Schedule Test,TSTT estimate time\n,Hub,steps,abc\n"
    resp = client.post(
        "/cases/import",
        data={"file": (io.BytesIO(csv_text.encode()), "bad.csv")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert db.session.query(TestCase).count() == before
