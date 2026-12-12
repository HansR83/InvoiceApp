"""File storage on the uploads volume, outside the web root. Files are served only through
authenticated API endpoints."""
import os
import uuid
from pathlib import Path

from app.config import get_settings
from app.core.errors import AppError

# Magic bytes per allowed type. SVG is not allowed (it can carry scripts).
SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/webp": (b"RIFF",),
    "application/pdf": (b"%PDF-",),
}
EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "application/pdf": "pdf"}


def sniff(data: bytes) -> str | None:
    for mime, sigs in SIGNATURES.items():
        if any(data.startswith(s) for s in sigs):
            if mime == "image/webp" and data[8:12] != b"WEBP":
                continue
            return mime
    return None


def validate_upload(data: bytes, allowed: set[str], max_bytes: int | None = None) -> str:
    limit = max_bytes or get_settings().max_upload_mb * 1024 * 1024
    if not data:
        raise AppError(422, "empty_file", "Het bestand is leeg.")
    if len(data) > limit:
        raise AppError(413, "file_too_large", f"Het bestand is te groot (maximaal {limit // (1024 * 1024)} MB).")
    mime = sniff(data)
    if mime not in allowed:
        nice = ", ".join(sorted(EXTENSIONS[m].upper() for m in allowed))
        raise AppError(415, "file_type", f"Dit bestandstype is niet toegestaan. Toegestaan: {nice}.")
    return mime


def root() -> Path:
    return Path(get_settings().upload_dir)


def save(data: bytes, subdir: str, mime: str) -> str:
    """Store bytes under a random name; returns the path relative to the upload root."""
    rel = Path(subdir) / f"{uuid.uuid4().hex}.{EXTENSIONS[mime]}"
    full = root() / rel
    full.parent.mkdir(parents=True, exist_ok=True)
    tmp = full.with_suffix(".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, full)
    return str(rel)


def resolve(rel: str) -> Path:
    full = (root() / rel).resolve()
    if root().resolve() not in full.parents:
        raise AppError(400, "bad_path", "Ongeldig bestandspad.")
    return full


def read(rel: str) -> bytes:
    return resolve(rel).read_bytes()


def delete(rel: str) -> None:
    """Only for non-financial files such as a replaced logo."""
    try:
        resolve(rel).unlink()
    except FileNotFoundError:
        pass
