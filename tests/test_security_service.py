from app.services.security import (
    hash_answer,
    hash_password,
    normalize_answer,
    password_problems,
    verify_answer,
    verify_password,
)


def test_password_hash_roundtrip_and_salt_uniqueness():
    hashed = hash_password("secret123")
    assert hashed != "secret123"
    assert verify_password("secret123", hashed)
    assert not verify_password("wrong", hashed)
    assert hash_password("secret123") != hashed  # unique salt


def test_verify_password_with_missing_hash_is_false():
    assert verify_password("x", None) is False


def test_normalize_answer_collapses_case_and_whitespace():
    assert normalize_answer("  The   MATRIX ") == "the matrix"
    assert normalize_answer("RED") == normalize_answer("red")


def test_answer_roundtrip_is_case_insensitive():
    hashed = hash_answer("  Budy  ")
    assert verify_answer("budy", hashed)
    assert verify_answer("BUDY", hashed)
    assert not verify_answer("buddy", hashed)
    assert verify_answer("x", None) is False


def test_password_problems_rejects_weak_values():
    problems = password_problems("0000", employee_id="12345", name_en="Loren")
    assert any("0000" in p for p in problems)

    assert password_problems("short", employee_id="12345", name_en="Loren")
    assert password_problems("12345", employee_id="12345", name_en="Loren")
    assert password_problems("loren", employee_id="12345", name_en="Loren")
    assert password_problems("Loren", employee_id="12345", name_en="Loren")


def test_password_problems_accepts_strong_value():
    assert password_problems("Str0ng-pass", employee_id="12345", name_en="Loren") == []


def test_password_problems_rejects_overlong_value():
    problems = password_problems("a" * 129, employee_id="12345", name_en="Loren")
    assert any("128 characters or fewer" in p for p in problems)
    assert password_problems("a" * 128, employee_id="12345", name_en="Loren") == []
