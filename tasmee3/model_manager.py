"""First-run model downloader, SHA-256 verifier, and local cache manager for Golden model.tsm."""

from __future__ import annotations

import hashlib
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Optional

from tasmee3.config import (
    MODEL_FILENAME,
    MODEL_NAME,
    MODEL_SHA256,
    MODEL_SIZE_BYTES,
    MODEL_URLS,
    get_model_path,
)


class ModelChecksumError(RuntimeError):
    """Raised when a downloaded or cached model fails SHA-256 verification."""


@dataclass
class DownloadState:
    status: str  # "missing" | "downloading" | "verifying" | "ready" | "error"
    model_name: str = MODEL_NAME
    filename: str = MODEL_FILENAME
    model_path: str = ""
    downloaded_bytes: int = 0
    total_bytes: int = MODEL_SIZE_BYTES
    percent: float = 0.0
    sha256_verified: bool = False
    error: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


def compute_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 hex digest of a file."""
    hasher = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


class ModelManager:
    """Manages local Golden model.tsm verification and resumable first-run download."""

    def __init__(self, model_path: Optional[Path] = None) -> None:
        self._model_path = model_path or get_model_path()
        self._lock = threading.Lock()
        self._verified_in_session = False
        self._state = DownloadState(
            status="missing",
            model_path=str(self._model_path),
            total_bytes=MODEL_SIZE_BYTES,
        )
        self._download_thread: Optional[threading.Thread] = None
        self.refresh_status()

    @property
    def model_path(self) -> Path:
        return self._model_path

    def is_ready(self, verify_checksum: bool = False) -> bool:
        if not self._model_path.exists():
            return False
        if self._model_path.stat().st_size != MODEL_SIZE_BYTES:
            return False
        if verify_checksum and not self._verified_in_session:
            actual = compute_sha256(self._model_path)
            if actual != MODEL_SHA256:
                return False
            self._verified_in_session = True
        return True

    def refresh_status(self) -> DownloadState:
        with self._lock:
            if self._state.status in ("downloading", "verifying"):
                return DownloadState(**asdict(self._state))
            if self._model_path.exists() and self._model_path.stat().st_size == MODEL_SIZE_BYTES:
                self._state.status = "ready"
                self._state.downloaded_bytes = MODEL_SIZE_BYTES
                self._state.total_bytes = MODEL_SIZE_BYTES
                self._state.percent = 100.0
                self._state.sha256_verified = self._verified_in_session
                self._state.error = None
            else:
                self._state.status = "missing"
                self._state.downloaded_bytes = 0
                self._state.percent = 0.0
                self._state.sha256_verified = False
            return DownloadState(**asdict(self._state))

    def get_status(self) -> dict:
        return self.refresh_status().to_dict()

    def ensure_model(
        self,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> Path:
        """Verify existing cached model or download it synchronously."""
        if self._model_path.exists():
            actual_size = self._model_path.stat().st_size
            if actual_size == MODEL_SIZE_BYTES:
                if not self._verified_in_session:
                    with self._lock:
                        self._state.status = "verifying"
                    actual_hash = compute_sha256(self._model_path)
                    if actual_hash == MODEL_SHA256:
                        self._verified_in_session = True
                        with self._lock:
                            self._state.status = "ready"
                            self._state.downloaded_bytes = MODEL_SIZE_BYTES
                            self._state.percent = 100.0
                            self._state.sha256_verified = True
                            self._state.error = None
                        return self._model_path
                    # Corrupted file: remove and re-download
                    self._model_path.unlink(missing_ok=True)
                else:
                    return self._model_path
            else:
                self._model_path.unlink(missing_ok=True)

        import httpx

        self._model_path.parent.mkdir(parents=True, exist_ok=True)
        part_path = self._model_path.with_suffix(".tsm.part")

        last_error: Optional[Exception] = None
        for url in MODEL_URLS:
            part_path.unlink(missing_ok=True)
            with self._lock:
                self._state.status = "downloading"
                self._state.downloaded_bytes = 0
                self._state.total_bytes = MODEL_SIZE_BYTES
                self._state.percent = 0.0
                self._state.error = None
            try:
                hasher = hashlib.sha256()
                downloaded = 0
                with httpx.Client(follow_redirects=True, timeout=60.0) as client:
                    with client.stream("GET", url) as response:
                        response.raise_for_status()
                        total = int(response.headers.get("content-length", MODEL_SIZE_BYTES))
                        with self._lock:
                            self._state.total_bytes = total
                        with part_path.open("wb") as out:
                            for chunk in response.iter_bytes(chunk_size=256 * 1024):
                                if not chunk:
                                    continue
                                out.write(chunk)
                                hasher.update(chunk)
                                downloaded += len(chunk)
                                pct = round((downloaded / total) * 100.0, 2) if total > 0 else 0.0
                                with self._lock:
                                    self._state.downloaded_bytes = downloaded
                                    self._state.percent = min(pct, 99.9)
                                if progress_callback is not None:
                                    progress_callback(downloaded, total)

                with self._lock:
                    self._state.status = "verifying"

                actual_hash = hasher.hexdigest()
                if actual_hash != MODEL_SHA256:
                    part_path.unlink(missing_ok=True)
                    raise ModelChecksumError(
                        f"SHA-256 mismatch from {url}: expected {MODEL_SHA256}, got {actual_hash}."
                    )

                part_path.replace(self._model_path)
                self._verified_in_session = True
                with self._lock:
                    self._state.status = "ready"
                    self._state.downloaded_bytes = MODEL_SIZE_BYTES
                    self._state.total_bytes = MODEL_SIZE_BYTES
                    self._state.percent = 100.0
                    self._state.sha256_verified = True
                    self._state.error = None
                return self._model_path
            except Exception as exc:  # noqa: BLE001
                part_path.unlink(missing_ok=True)
                last_error = exc
                continue

        with self._lock:
            self._state.status = "error"
            self._state.error = str(last_error) if last_error else "Model download failed."
        raise RuntimeError(f"Failed to download model from all mirrors: {last_error}")

    def start_background_download(self) -> dict:
        """Start model download on a background thread if not already ready or running."""
        with self._lock:
            if self._state.status in ("downloading", "verifying"):
                return DownloadState(**asdict(self._state)).to_dict()
            if self._model_path.exists() and self._model_path.stat().st_size == MODEL_SIZE_BYTES:
                self._state.status = "ready"
                self._state.downloaded_bytes = MODEL_SIZE_BYTES
                self._state.percent = 100.0
                return DownloadState(**asdict(self._state)).to_dict()
            self._state.status = "downloading"
            self._state.downloaded_bytes = 0
            self._state.percent = 0.0
            self._state.error = None

        def _worker() -> None:
            try:
                self.ensure_model()
            except Exception:  # noqa: BLE001
                pass

        self._download_thread = threading.Thread(target=_worker, daemon=True)
        self._download_thread.start()
        return self.get_status()
