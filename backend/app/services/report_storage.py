"""Secure local artifact storage adapter for generated reports."""

import os
from pathlib import Path
from uuid import UUID, uuid4

from app.core.exceptions import NotFoundError


class ReportArtifactStore:
    """Server-mediated local filesystem storage with an allowlisted root."""

    def __init__(self, root: str | None = None) -> None:
        configured = root or os.environ.get("REPORT_STORAGE_DIR", "storage/reports")
        self.root = Path(configured).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, report_id: UUID, data: bytes, _mime_type: str) -> str:
        if len(data) > 100 * 1024 * 1024:
            raise ValueError("Report artifact exceeds the 100 MiB storage limit.")
        report_dir = (self.root / str(report_id)).resolve()
        if report_dir.parent != self.root:
            raise ValueError("Invalid report storage key.")
        report_dir.mkdir(parents=True, exist_ok=True)
        path = report_dir / "report.bin"
        temporary = report_dir / f".report.bin.{uuid4().hex}.tmp"
        try:
            with temporary.open("xb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        except Exception:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return str(path.relative_to(self.root)).replace("\\", "/")

    def load(self, storage_key: str) -> bytes:
        parts = Path(storage_key).parts
        if len(parts) != 2:
            raise NotFoundError("Report artifact not found.")
        path = (self.root / storage_key).resolve()
        if path == self.root or self.root not in path.parents or not path.is_file():
            raise NotFoundError("Report artifact not found.")
        data = path.read_bytes()
        if len(data) > 100 * 1024 * 1024:
            raise NotFoundError("Report artifact exceeds the storage limit.")
        return data

    def delete(self, storage_key: str) -> None:
        path = (self.root / storage_key).resolve()
        if self.root not in path.parents:
            return
        if path.is_file():
            path.unlink()
        parent = path.parent
        if parent != self.root:
            try:
                parent.rmdir()
            except OSError:
                pass
