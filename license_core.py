"""Hardware Key (HWID) Licensing, Mother Admin Control & Live Presence for QBrain Facebook Web Create."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import winreg
from email.utils import parsedate_to_datetime
from pathlib import Path

FIREBASE_ROOT = "https://safemarketbd-default-rtdb.firebaseio.com"
LICENSE_NODE = "qbrain_fb_web_licenses"


def get_device_hwid() -> str:
    """Return a stable, hardware-bound Device ID for this Windows PC (XXXX-XXXX-XXXX-XXXX)."""
    machine_guid = ""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Cryptography",
            0,
            winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
        )
        val, _ = winreg.QueryValueEx(key, "MachineGuid")
        machine_guid = str(val).strip()
    except OSError:
        pass
    proc = os.environ.get("PROCESSOR_IDENTIFIER", os.environ.get("COMPUTERNAME", "UNKNOWN"))
    digest = hashlib.sha256(f"{machine_guid}:{proc}".encode("utf-8", errors="ignore")).hexdigest().upper()[:16]
    return f"{digest[0:4]}-{digest[4:8]}-{digest[8:12]}-{digest[12:16]}"


def get_online_utc_timestamp(timeout: float = 5.0) -> float:
    """Fetch true UTC unix timestamp from HTTP Date header to prevent clock tampering."""
    for url in ("https://www.google.com", "https://cloudflare.com"):
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "QBrain/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                hdr = resp.headers.get("Date")
                if hdr:
                    return parsedate_to_datetime(hdr).timestamp()
        except Exception:
            continue
    return time.time()


def is_mother_pc() -> bool:
    """Return True if running on the Mother PC (has .git, .admin_gh_token, or QBRAIN_GH_TOKEN)."""
    if os.environ.get("QBRAIN_GH_TOKEN", "").strip():
        return True
    for base in (Path(__file__).resolve().parent, Path(sys.executable).resolve().parent):
        if (base / ".git").exists() or (base / ".admin_gh_token").is_file():
            return True
    return False


def _firebase_request(path: str, method: str = "GET", data=None):
    url = f"{FIREBASE_ROOT}{path}.json"
    headers = {"Content-Type": "application/json"}
    body = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def check_online_device_license(current_hwid: str) -> tuple[bool, str, dict | None]:
    """Verify client HWID license against Firebase RTDB; Mother PC is always authorized."""
    if is_mother_pc():
        return (
            True,
            "Mother Admin active.",
            {"active": True, "n": "Mother Admin", "client_name": "Mother Admin", "e": 0},
        )
    hwid_clean = (current_hwid or "").strip().upper()
    if not hwid_clean:
        return (False, "Invalid Hardware Key.", None)
    try:
        data = _firebase_request(f"/{LICENSE_NODE}/{hwid_clean}", method="GET")
    except Exception as exc:
        return (False, f"License server unreachable: {exc}", None)
    if not isinstance(data, dict):
        return (False, "License not activated. Send your Hardware Key to Admin.", None)
    if not data.get("active", False):
        return (False, "License blocked or deactivated by Admin.", None)
    exp = data.get("e", 0)
    try:
        exp_ts = float(exp)
    except (TypeError, ValueError):
        exp_ts = 0.0
    if exp_ts > 0 and exp_ts < 4000000000:
        now_ts = get_online_utc_timestamp(timeout=4)
        if now_ts > exp_ts:
            return (False, "License expired! Contact Admin to renew.", None)
    return (True, "License active.", data)


def set_device_license(hwid: str, client_name: str, days: float | None, active: bool = True) -> tuple[bool, str]:
    """Activate, extend, or block a client HWID license in Firebase RTDB."""
    hwid_clean = (hwid or "").strip().upper()
    if not hwid_clean or len(hwid_clean) < 12:
        return (False, "Please enter a valid Hardware Key.")
    now_ts = get_online_utc_timestamp(timeout=4)
    exp_ts = 0 if days is None else int(now_ts + float(days) * 86400)
    payload = {
        "active": bool(active),
        "n": (client_name or "Client").strip() or "Client",
        "client_name": (client_name or "Client").strip() or "Client",
        "e": exp_ts,
        "updated": int(now_ts),
    }
    try:
        _firebase_request(f"/{LICENSE_NODE}/{hwid_clean}", method="PATCH", data=payload)
        label = "Blocked" if not active else ("Unlimited" if days is None else f"{days:g} day(s)")
        return (True, f"Saved {hwid_clean} ({label})")
    except Exception as exc:
        return (False, f"Firebase error: {exc}")


def list_all_licenses() -> dict:
    """Fetch all client HWID licenses from Firebase RTDB."""
    try:
        data = _firebase_request(f"/{LICENSE_NODE}", method="GET")
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def delete_device_license(hwid: str) -> tuple[bool, str]:
    """Permanently delete a client HWID license record from Firebase RTDB."""
    hwid_clean = (hwid or "").strip().upper()
    if not hwid_clean:
        return (False, "Select or enter a Hardware Key to delete.")
    try:
        _firebase_request(f"/{LICENSE_NODE}/{hwid_clean}", method="DELETE")
        return (True, f"Deleted {hwid_clean}")
    except Exception as exc:
        return (False, f"Firebase delete error: {exc}")


def update_client_presence(
    hwid: str,
    online: bool = True,
    running: bool = False,
    session_start: float | None = None,
) -> None:
    """Update live client online/running status and usage duration in Firebase RTDB."""
    if is_mother_pc():
        return
    hwid_clean = (hwid or "").strip().upper()
    if not hwid_clean:
        return
    now_ts = int(time.time())
    payload = {
        "online": bool(online),
        "running": bool(running),
        "last_seen": now_ts,
    }
    if session_start is not None and running:
        payload["run_sec"] = max(0, int(now_ts - session_start))
    elif not running:
        payload["run_sec"] = 0
    try:
        _firebase_request(f"/{LICENSE_NODE}/{hwid_clean}", method="PATCH", data=payload)
    except Exception:
        pass
