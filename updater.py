"""GitHub Auto-Updater for QBrain Facebook Web Create."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
LOCAL_VERSION_FILE = BASE_DIR / "version.json"
GITHUB_RAW_BASE = "https://raw.githubusercontent.com/minasarver9988-glitch/Facebook-Web-Create/main"


def _parse_ver(v: str) -> tuple[int, ...]:
    parts: list[int] = []
    for p in str(v).strip().split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def get_local_version() -> str:
    try:
        if LOCAL_VERSION_FILE.is_file():
            data = json.loads(LOCAL_VERSION_FILE.read_text(encoding="utf-8"))
            return str(data.get("version", "1.0.0")).strip()
    except Exception:
        pass
    return "1.0.0"


def check_for_update(timeout: float = 6.0) -> tuple[bool, str, list[str]]:
    """Return (has_update, remote_version, files_to_download)."""
    local_ver = get_local_version()
    import time
    url = f"{GITHUB_RAW_BASE}/version.json?t={int(time.time() * 1000)}"
    req = urllib.request.Request(url, headers={"User-Agent": "QBrain-Updater/1.0", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    remote_ver = str(data.get("version", "")).strip()
    files = [str(f) for f in data.get("files", []) if str(f).strip()]
    has_update = bool(remote_ver) and _parse_ver(remote_ver) > _parse_ver(local_ver)
    return has_update, remote_ver or local_ver, files


def download_and_apply_update(files: list[str], timeout: float = 15.0) -> tuple[bool, str]:
    """Download updated files from GitHub main branch and overwrite local files."""
    if not files:
        files = [
            "main.py",
            "fb_create_engine.py",
            "sky_weather_engine.py",
            "updater.py",
            "requirements.txt",
            "START.bat",
            "INSTALL_CLIENT.bat",
            "version.json",
        ]
    downloaded: dict[Path, bytes] = {}
    for rel in files:
        clean_rel = rel.replace("\\", "/").lstrip("/")
        if ".." in clean_rel:
            continue
        import time
        url = f"{GITHUB_RAW_BASE}/{clean_rel}?t={int(time.time() * 1000)}"
        req = urllib.request.Request(url, headers={"User-Agent": "QBrain-Updater/1.0", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            downloaded[BASE_DIR / clean_rel] = resp.read()

    for target_path, content in downloaded.items():
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(content)

    return True, f"Updated {len(downloaded)} file(s)"


def apply_update(files: list[str], timeout: float = 15.0) -> bool:
    """Wrapper returning True/False for Electron UI updater."""
    ok, _msg = download_and_apply_update(files, timeout=timeout)
    return bool(ok)


def restart_application() -> None:
    """Launch a fresh instance of main.py using the current Python interpreter."""
    python_exe = sys.executable
    main_py = str(BASE_DIR / "main.py")
    creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen([python_exe, main_py], cwd=str(BASE_DIR), creationflags=creation_flags)
