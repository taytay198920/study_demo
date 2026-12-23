"""Avatar validation and processing (spec §M3)."""

from __future__ import annotations

import io
from collections.abc import Iterable
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from werkzeug.datastructures import FileStorage

from app.utils.timeutil import now


class AvatarError(ValueError):
    """Message is shown to the user verbatim, so keep it English and friendly."""


def _center_crop_square(image: Image.Image) -> Image.Image:
    width, height = image.size
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    return image.crop((left, top, left + side, top + side))


def save_avatar(
    upload: FileStorage | None,
    *,
    user_id: int,
    upload_dir: Path,
    max_bytes: int,
    size: int,
    allowed_extensions: Iterable[str],
) -> str:
    if upload is None or not upload.filename:
        raise AvatarError("Choose an image file to upload.")

    suffix = Path(upload.filename).suffix.lower()
    if suffix not in set(allowed_extensions):
        raise AvatarError(f"Unsupported file type {suffix or '(none)'}. Use JPG, PNG or WEBP.")

    data = upload.read()
    if not data:
        raise AvatarError("The selected file is empty.")
    if len(data) > max_bytes:
        raise AvatarError("Image must be 2 MB or smaller.")

    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise AvatarError("Could not read that image. Please choose a valid JPG, PNG or WEBP file.") from exc

    has_alpha = image.mode in {"RGBA", "LA", "PA"} or (image.mode == "P" and "transparency" in image.info)
    image = image.convert("RGBA" if has_alpha else "RGB")
    image = _center_crop_square(image).resize((size, size), Image.LANCZOS)

    filename = f"u{int(user_id)}_{int(now().timestamp())}.webp"
    upload_dir.mkdir(parents=True, exist_ok=True)
    image.save(upload_dir / filename, "WEBP", quality=88, method=4)
    return filename


def remove_avatar(filename: str | None, upload_dir: Path) -> None:
    """Delete a stored avatar. Never follows paths outside upload_dir."""
    if not filename:
        return
    root = Path(upload_dir).resolve()
    target = (root / Path(filename).name).resolve()
    if not target.is_relative_to(root):
        return
    target.unlink(missing_ok=True)
