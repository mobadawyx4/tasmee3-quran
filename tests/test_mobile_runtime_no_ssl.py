"""Regression tests for Pyodide mobile_runtime startup without stdlib `ssl`.

Pyodide 0.28.3 unvendored `ssl`, and the offline Android APK intentionally omits
the `ssl`/`libopenssl` wheels. `anyio` 4.9.0 (bundled in Pyodide 0.28.3) eagerly
imports `anyio._core._sockets` -> `import ssl` when `anyio.to_thread` is imported
during `mobile_init()` -> `_install_stubs()`.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MOBILE_PY_DIR = REPO_ROOT / "mobile" / "src" / "py"


def test_mobile_init_succeeds_without_ssl_module(tmp_path: Path) -> None:
    """Simulate Pyodide without `ssl`: `mobile_init()` must succeed cleanly."""
    script = f"""
import asyncio
import importlib.abc
import os
import pathlib
import sys

# Block stdlib `ssl` completely, matching Pyodide without the unvendored ssl wheel.
class _BlockSSL(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname == "ssl" or fullname.startswith("ssl."):
            raise ModuleNotFoundError("No module named 'ssl'", name="ssl")
        return None

sys.meta_path.insert(0, _BlockSSL())
sys.modules.pop("ssl", None)

# If the Pyodide anyio-4.9.0 wheel is built locally, put it first so we exercise
# the exact eager `anyio._core._sockets -> import ssl` path from Pyodide 0.28.3.
pyodide_dir = pathlib.Path({str(REPO_ROOT / "mobile" / "www" / "pyodide")!r})
if pyodide_dir.is_dir():
    for whl in sorted(pyodide_dir.glob("anyio-*.whl")):
        sys.path.insert(0, str(whl))
    for whl in sorted(pyodide_dir.glob("sniffio-*.whl")):
        sys.path.insert(0, str(whl))

sys.path.insert(0, {str(REPO_ROOT)!r})
sys.path.insert(0, {str(MOBILE_PY_DIR)!r})

import mobile_runtime

# Redirect /app, /data, /models, /tmp to a temporary sandbox so host FS is untouched.
sandbox = pathlib.Path({str(tmp_path)!r})
orig_makedirs = os.makedirs
orig_path = pathlib.Path

def _sandbox_path(p):
    s = str(p)
    for prefix in ("/app", "/data", "/models"):
        if s == prefix or s.startswith(prefix + "/"):
            return str(sandbox / s.lstrip("/"))
    return s

def _patched_makedirs(name, mode=0o777, exist_ok=False):
    return orig_makedirs(_sandbox_path(name), mode=mode, exist_ok=exist_ok)

os.makedirs = _patched_makedirs

# Patch LocalStorage to redirect /data/history.db into tmp_path without touching pathlib.Path.
import tasmee3.storage as _storage_mod
_orig_ls_init = _storage_mod.LocalStorage.__init__

def _sandbox_ls_init(self, db_path, *args, **kwargs):
    return _orig_ls_init(self, pathlib.Path(_sandbox_path(db_path)), *args, **kwargs)

_storage_mod.LocalStorage.__init__ = _sandbox_ls_init

result = asyncio.run(mobile_runtime.mobile_init())
assert result == "ok", f"expected 'ok', got {{result!r}}"
assert mobile_runtime._MOBILE_APP is not None
assert "ssl" in sys.modules
assert getattr(sys.modules["ssl"], "__doc__", "").startswith("Minimal ssl stub")

# Verify an explicit `import ssl` (as anyio._core._sockets does) succeeds via the stub.
import ssl
assert hasattr(ssl, "SSLContext")
assert hasattr(ssl, "SSLError")
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (
        f"mobile_init failed without ssl:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


def test_desktop_keeps_real_ssl() -> None:
    """When real `ssl` is available (desktop), `_install_ssl_stub_if_missing` is a no-op."""
    import ssl as real_ssl

    sys.path.insert(0, str(MOBILE_PY_DIR))
    try:
        import mobile_runtime

        mobile_runtime._install_ssl_stub_if_missing()
        assert sys.modules["ssl"] is real_ssl
        assert hasattr(real_ssl, "OPENSSL_VERSION")
    finally:
        if str(MOBILE_PY_DIR) in sys.path:
            sys.path.remove(str(MOBILE_PY_DIR))
