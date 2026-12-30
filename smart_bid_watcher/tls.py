import os
import tempfile
from pathlib import Path
from threading import Lock

import certifi

from .config import app_data_dir


# Keep a trusted copy in memory before Windows can clean the EXE extraction dir.
_bundle = Path(certifi.where()).read_bytes()
_lock = Lock()


def ca_path():
    with _lock:
        target = app_data_dir() / "cacert.pem"
        if target.is_file() and target.read_bytes() == _bundle:
            return str(target)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            tmp.write(_bundle)
        try:
            os.replace(tmp.name, target)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        return str(target)


def secure_request(method, url, **kwargs):
    for attempt in range(2):
        path = ca_path()
        try:
            return method(url, verify=path, **kwargs)
        except OSError as exc:
            # Only retry local CA lookup failures, never an ambiguous POST.
            if attempt or "Could not find a suitable TLS CA certificate bundle" not in str(exc):
                raise
