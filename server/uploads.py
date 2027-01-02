"""Local-only file transfer API. Files are never executed or extracted."""
from __future__ import annotations

import codecs
import os
import re
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

ROOT = Path(__file__).resolve().parent.parent
ALLOWED = {".html", ".md", ".py", ".txt", ".zip"}
MAX_BYTES = 25 * 1024 * 1024
LOCAL_CLIENTS = {"127.0.0.1", "::1", "testclient"}
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]", "testserver"}
RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)),
}
router = APIRouter(prefix="/api/uploads", tags=["uploads"])


def upload_dir() -> Path:
    base = os.getenv("AI_LAB_DATA_DIR")
    return (Path(base) if base else ROOT / "data") / "uploads"


def require_local(request: Request) -> None:
    client = request.client.host if request.client else None
    host = request.headers.get("host", "").strip().lower()
    hostname = host.split("]", 1)[0] + "]" if host.startswith("[") else host.split(":", 1)[0]
    if client not in LOCAL_CLIENTS or hostname not in LOCAL_HOSTS:
        raise HTTPException(403, "Upload consentito solo da localhost")


def safe_name(raw: str) -> str:
    if not raw or len(raw) > 255:
        raise HTTPException(400, "Nome file non valido")
    name = raw.replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(
        char if char.isascii() and (char.isalnum() or char in " ._-()") else "_"
        for char in name
    ).strip(" .")
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(415, "Estensione non consentita")
    stem = name[:-len(suffix)][:100].strip(" .") or "file"
    if stem.split(".")[0].upper() in RESERVED:
        stem = "_" + stem
    return stem + suffix


def check_content(path: Path, suffix: str) -> None:
    if suffix == ".zip":
        if not zipfile.is_zipfile(path):
            raise HTTPException(422, "ZIP non valido")
        try:
            with zipfile.ZipFile(path) as archive:
                entries = archive.infolist()
                if len(entries) > 2000 or sum(entry.file_size for entry in entries) > 250 * 1024 * 1024:
                    raise HTTPException(422, "ZIP troppo grande o con troppi elementi")
                for entry in entries:
                    parts = entry.filename.replace("\\", "/").split("/")
                    if (
                        entry.filename.startswith("/")
                        or ".." in parts
                        or re.match(r"^[A-Za-z]:", entry.filename)
                    ):
                        raise HTTPException(422, "Percorso ZIP non sicuro")
        except (OSError, zipfile.BadZipFile) as exc:
            raise HTTPException(422, "ZIP non leggibile") from exc
        return

    decoder = codecs.getincrementaldecoder("utf-8")("strict")
    try:
        with path.open("rb") as stream:
            while block := stream.read(1024 * 1024):
                if b"\x00" in block:
                    raise HTTPException(422, "File binario non consentito")
                decoder.decode(block)
            decoder.decode(b"", final=True)
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "Il file non e' UTF-8 valido") from exc


def publish(temp: Path, folder: Path, name: str) -> Path:
    stem, suffix = Path(name).stem, Path(name).suffix
    for number in range(1, 10001):
        target = folder / (name if number == 1 else f"{stem} ({number}){suffix}")
        try:
            with target.open("xb") as output, temp.open("rb") as source:
                while block := source.read(1024 * 1024):
                    output.write(block)
            return target
        except FileExistsError:
            continue
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    raise HTTPException(409, "Troppi file con lo stesso nome")


def describe(path: Path) -> dict[str, object]:
    stat = path.stat()
    return {
        "name": path.name,
        "size": stat.st_size,
        "modified": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
    }


@router.get("")
def list_uploads(request: Request) -> dict[str, object]:
    require_local(request)
    folder = upload_dir()
    files = (
        [
            path
            for path in folder.iterdir()
            if path.is_file() and not path.is_symlink() and path.suffix.lower() in ALLOWED
        ]
        if folder.is_dir()
        else []
    )
    files.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return {"max_mb": MAX_BYTES // (1024 * 1024), "files": [describe(path) for path in files[:200]]}


@router.get("/{name}")
def download_upload(name: str, request: Request) -> FileResponse:
    require_local(request)
    filename = safe_name(name)
    if filename != name:
        raise HTTPException(404, "File non trovato")
    folder = upload_dir().resolve()
    path = folder / filename
    if path.is_symlink() or not path.is_file() or path.resolve().parent != folder:
        raise HTTPException(404, "File non trovato")
    return FileResponse(
        path,
        filename=filename,
        media_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post("", status_code=201)
async def add_upload(name: str, request: Request) -> dict[str, object]:
    require_local(request)
    if request.headers.get("x-ai-lab-control") != "1":
        raise HTTPException(403, "X-AI-LAB-Control richiesto")
    filename = safe_name(name)
    folder = upload_dir()
    folder.mkdir(parents=True, exist_ok=True)
    temp = folder / f".{uuid.uuid4().hex}.part"
    try:
        size = 0
        with temp.open("xb") as output:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(413, "Dimensione massima superata")
                output.write(chunk)
        check_content(temp, Path(filename).suffix)
        return describe(publish(temp, folder, filename))
    finally:
        temp.unlink(missing_ok=True)
