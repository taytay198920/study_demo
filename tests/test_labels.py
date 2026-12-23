from app.utils import labels


def test_roles_are_stable_strings():
    assert (labels.Role.ADMIN, labels.Role.DRI, labels.Role.MEMBER) == ("admin", "dri", "member")
    assert labels.ROLE_LABELS["dri"] == "DRI"


def test_result_labels_match_report_template():
    assert labels.CASE_RESULT_LABELS == {"pass": "Pass", "fail": "Fail", "blocked": "Blocked", "na": "N/A"}


def test_five_preset_security_questions():
    assert len(labels.SECURITY_QUESTIONS) == 5
    assert "What is your favorite color?" in labels.SECURITY_QUESTIONS
    assert all(len(q) <= 255 for q in labels.SECURITY_QUESTIONS)


def test_open_task_statuses():
    assert labels.TaskStatus.OPEN == (labels.TaskStatus.DRAFT, labels.TaskStatus.IN_PROGRESS)
