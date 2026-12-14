from __future__ import annotations

import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Iterator

# Load optional local .env file without overriding existing environment variables
_DOTENV_PATH = Path(__file__).resolve().parent.parent / ".env"
if _DOTENV_PATH.is_file():
    for _raw in _DOTENV_PATH.read_text(encoding="utf-8").splitlines():
        _line = _raw.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            _k = _k.strip()
            _v = _v.strip().strip('"').strip("'")
            if _k and _k not in os.environ:
                os.environ[_k] = _v

os.environ.setdefault("PAWLENS_TMP_DIR", str(Path(tempfile.gettempdir()) / "pawlens_tmp"))
if "PAWLENS_FFMPEG_BIN" not in os.environ and shutil.which("ffmpeg"):
    os.environ["PAWLENS_FFMPEG_BIN"] = shutil.which("ffmpeg") or "ffmpeg"
if "PAWLENS_FFPROBE_BIN" not in os.environ and shutil.which("ffprobe"):
    os.environ["PAWLENS_FFPROBE_BIN"] = shutil.which("ffprobe") or "ffprobe"
os.environ["NO_PROXY"] = "127.0.0.1,localhost"
os.environ["no_proxy"] = "127.0.0.1,localhost"

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.main import app  # noqa: E402


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    path = REPO_ROOT / "tests" / "fixtures"
    assert path.is_dir(), f"Missing fixtures directory: {path}"
    return path


@pytest.fixture()
def tmp_d_dir() -> Iterator[Path]:
    root = Path(os.environ["PAWLENS_TMP_DIR"]) / f"pytest_{uuid.uuid4().hex[:10]}"
    root.mkdir(parents=True, exist_ok=True)
    try:
        yield root
    finally:
        import shutil

        shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    Path(os.environ["PAWLENS_TMP_DIR"]).mkdir(parents=True, exist_ok=True)
    with TestClient(app) as tc:
        yield tc


@pytest.fixture(scope="session")
def live_server_url() -> Iterator[str]:
    Path(os.environ["PAWLENS_TMP_DIR"]).mkdir(parents=True, exist_ok=True)
    port = _find_free_port()
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 15.0
    ready = False
    with httpx.Client(timeout=5.0, trust_env=False) as http:
        while time.monotonic() < deadline:
            try:
                resp = http.get(f"{base_url}/api/health")
                if resp.status_code == 200:
                    ready = True
                    break
            except Exception:
                pass
            time.sleep(0.2)

    if not ready:
        server.should_exit = True
        thread.join(timeout=3.0)
        raise RuntimeError(f"Live Uvicorn server failed to start on {base_url}")

    try:
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)
