import io

import pytest
from PIL import Image
from werkzeug.datastructures import FileStorage

from app.services.avatars import AvatarError, remove_avatar, save_avatar

ALLOWED = {".jpg", ".jpeg", ".png", ".webp"}


def _file_storage(data: bytes, filename: str) -> FileStorage:
    return FileStorage(stream=io.BytesIO(data), filename=filename)


def _png(width=400, height=200, color=(200, 30, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, "PNG")
    return buffer.getvalue()


def test_save_avatar_crops_and_resizes_to_webp(tmp_path):
    name = save_avatar(
        _file_storage(_png(), "photo.png"),
        user_id=7,
        upload_dir=tmp_path,
        max_bytes=2 * 1024 * 1024,
        size=256,
        allowed_extensions=ALLOWED,
    )
    path = tmp_path / name
    assert path.exists()
    assert name.startswith("u7_") and name.endswith(".webp")
    with Image.open(path) as image:
        assert image.format == "WEBP"
        assert image.size == (256, 256)


def test_save_avatar_rejects_bad_extension(tmp_path):
    with pytest.raises(AvatarError) as excinfo:
        save_avatar(
            _file_storage(b"GIF89a....", "anim.gif"),
            user_id=1, upload_dir=tmp_path, max_bytes=2 * 1024 * 1024,
            size=256, allowed_extensions=ALLOWED,
        )
    assert "Unsupported file type" in str(excinfo.value)


def test_save_avatar_rejects_oversized_file(tmp_path):
    with pytest.raises(AvatarError) as excinfo:
        save_avatar(
            _file_storage(_png(1200, 1200), "big.png"),
            user_id=1, upload_dir=tmp_path, max_bytes=1024,
            size=256, allowed_extensions=ALLOWED,
        )
    assert "smaller" in str(excinfo.value)


def test_save_avatar_rejects_corrupt_image(tmp_path):
    with pytest.raises(AvatarError) as excinfo:
        save_avatar(
            _file_storage(b"not an image at all", "fake.png"),
            user_id=1, upload_dir=tmp_path, max_bytes=2 * 1024 * 1024,
            size=256, allowed_extensions=ALLOWED,
        )
    assert "Could not read" in str(excinfo.value)


def test_save_avatar_rejects_missing_file(tmp_path):
    with pytest.raises(AvatarError):
        save_avatar(
            FileStorage(stream=io.BytesIO(b""), filename=""),
            user_id=1, upload_dir=tmp_path, max_bytes=2 * 1024 * 1024,
            size=256, allowed_extensions=ALLOWED,
        )


def test_remove_avatar_deletes_file_and_is_idempotent(tmp_path):
    name = save_avatar(
        _file_storage(_png(), "p.png"),
        user_id=2, upload_dir=tmp_path, max_bytes=2 * 1024 * 1024,
        size=256, allowed_extensions=ALLOWED,
    )
    assert (tmp_path / name).exists()
    remove_avatar(name, tmp_path)
    assert not (tmp_path / name).exists()
    remove_avatar(name, tmp_path)  # no exception
    remove_avatar(None, tmp_path)  # no exception


def test_remove_avatar_cannot_escape_upload_dir(tmp_path):
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    remove_avatar("../outside.txt", tmp_path)
    assert outside.exists()
    outside.unlink()
