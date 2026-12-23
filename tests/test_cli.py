from app.models import Group, User
from app.utils.labels import Role


def test_init_db_creates_admin(app, db_session):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["init-db", "--admin-id", "0000", "--admin-name", "Admin"])
    assert result.exit_code == 0, result.output
    admin = db_session.query(User).filter_by(employee_id="0000").one()
    assert admin.role == Role.ADMIN
    assert admin.check_password("0000")
    assert admin.must_change_password is True
    assert "created" in result.output.lower()


def test_init_db_is_idempotent(app, db_session):
    runner = app.test_cli_runner()
    runner.invoke(args=["init-db"])
    second = runner.invoke(args=["init-db"])
    assert second.exit_code == 0
    assert "already exists" in second.output.lower()
    assert db_session.query(User).filter_by(employee_id="0000").count() == 1


def test_init_db_generates_report_template(app, db_session):
    from numbers_parser import Document

    runner = app.test_cli_runner()
    result = runner.invoke(args=["init-db"])
    assert result.exit_code == 0, result.output
    template = app.config["REPORT_TEMPLATE_PATH"]
    assert template.exists()
    table = Document(str(template)).sheets[0].tables[0]
    assert table.num_rows == 1
    header = table.rows(values_only=True)[0]
    assert header[1] == "Unit" and header[6] == "Test Result" and header[9] == "Associated Radars/Notes"


def test_create_user_command(app, db_session):
    group = Group(name="Docking")
    db_session.add(group)
    db_session.commit()
    runner = app.test_cli_runner()
    result = runner.invoke(args=[
        "create-user", "--employee-id", "1001", "--name", "Loren", "--role", "member",
        "--group", "Docking",
    ])
    assert result.exit_code == 0, result.output
    user = db_session.query(User).filter_by(employee_id="1001").one()
    assert user.role == Role.MEMBER and user.group_id == group.id
    assert user.check_password("0000") and user.must_change_password is True


def test_create_user_command_reports_errors(app, db_session):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["create-user", "--employee-id", "1001", "--name", "Loren",
                                 "--role", "member"])
    assert result.exit_code != 0
    assert "group" in result.output.lower()


def test_make_report_template_command(app):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["make-report-template"])
    assert result.exit_code == 0, result.output
    assert app.config["REPORT_TEMPLATE_PATH"].exists()


def test_make_report_template_reports_missing_source(app):
    app.config["REPORT_TEMPLATE_SOURCE"] = app.config["ASSET_DIR"] / "does-not-exist.numbers"
    runner = app.test_cli_runner()
    result = runner.invoke(args=["make-report-template", "--force",
                                 "--dest", str(app.config["ASSET_DIR"] / "other.numbers")])
    assert result.exit_code != 0
    assert "not found" in result.output.lower()
