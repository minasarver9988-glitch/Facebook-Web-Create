"""Headless JSON-lines bridge between Electron UI and FBCreateBrowserEngine."""

from __future__ import annotations

import json
import queue
import re
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent
OTP_RECEIVED_FILE = BASE_DIR / "otp_received.txt"
UID_PASS_COOKIE_FILE = BASE_DIR / "uid_pass_cookie.txt"

from fb_create_engine import (
    FBCreateBrowserEngine,
    REG_ENDPOINTS,
    parse_numbers,
    resolve_accept_language,
)
from instagram_engine import InstagramEngine
from meta_ai_engine import MetaAIEngine


def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    raw = sys.stdin.readline()
    if not raw:
        return
    cfg = json.loads(raw)
    numbers = parse_numbers(cfg.get("numbers", ""))
    if not numbers:
        emit({"type": "log", "level": "WARN", "text": "No valid phone numbers provided."})
        return

    threads = max(1, min(30, int(cfg.get("threads", 3))))
    reg_url = REG_ENDPOINTS.get(cfg.get("endpoint", ""), "https://www.facebook.com/reg/?_rdr")
    lang_choice = cfg.get("lang", "Mix Language (All)")
    resend_count = max(0, min(50, int(cfg.get("resend_count", 5))))
    resend_delay = max(1.0, float(cfg.get("resend_delay", 8)))
    custom_pw = str(cfg.get("custom_pass", "")).strip()
    headless = bool(cfg.get("headless", False))
    nexor_api_key = str(cfg.get("nexor_api_key", "")).strip()
    auto_confirm_otp = bool(cfg.get("auto_confirm_otp", True))
    container_hwnd_cfg = int(cfg.get("container_hwnd") or 0)
    main_hwnd_cfg = int(cfg.get("main_hwnd") or 0)
    mobile_virtual = bool(cfg.get("mobile_virtual", True))
    separate_profile = bool(cfg.get("separate_profile", True))
    use_proxy = bool(cfg.get("use_proxy", False))
    raw_proxies = str(cfg.get("proxies", "") or "")
    proxy_list: list[str] = []
    if use_proxy:
        if raw_proxies.strip():
            proxy_list = [ln.strip() for ln in raw_proxies.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        else:
            pf = BASE_DIR / "proxies.txt"
            if pf.is_file():
                proxy_list = [ln.strip() for ln in pf.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    proxy_idx = [0]
    proxy_lock = threading.Lock()

    def _next_proxy() -> str | None:
        if not proxy_list:
            return None
        with proxy_lock:
            p = proxy_list[proxy_idx[0] % len(proxy_list)]
            proxy_idx[0] += 1
            return p

    q: queue.Queue[str] = queue.Queue()
    for n in numbers:
        q.put(n)

    engine = FBCreateBrowserEngine()
    meta_engine = MetaAIEngine(engine)
    ig_engine = InstagramEngine(engine)
    stop_ev = threading.Event()
    embed_lock = threading.Lock()
    file_lock = threading.Lock()
    slot_hwnds: dict[int, int] = {}
    try:
        OTP_RECEIVED_FILE.touch(exist_ok=True)
    except Exception:
        pass
    def _bg_cleanup() -> None:
        try:
            tmp_root = Path(tempfile.gettempdir())
            for old_dir in tmp_root.glob("fb_create_*"):
                if old_dir.is_dir():
                    shutil.rmtree(old_dir, ignore_errors=True)
        except Exception:
            pass
    threading.Thread(target=_bg_cleanup, daemon=True).start()

    try:
        from selenium.webdriver.chrome.options import Options as _COpts
        from selenium.webdriver.common.driver_finder import DriverFinder as _DF
        from selenium.webdriver.chrome.service import Service as _CSvc
        engine._chromedriver_path = _DF(_CSvc(), _COpts()).get_driver_path()
    except Exception:
        pass
    proxy_status = f"ON ({len(proxy_list)})" if use_proxy and proxy_list else ("ON (0 - EMPTY!)" if use_proxy else "OFF")
    emit({"type": "log", "level": "INFO", "text": f"Started {threads} devices | Numbers: {len(numbers)} | Lang: {lang_choice} | Proxy: {proxy_status}"})
    if use_proxy and not proxy_list:
        emit({"type": "log", "level": "WARN", "text": "Proxy is ON but proxies.txt is empty! Open Proxy -> Setup and Generate proxies."})

    def _layout_watcher() -> None:
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            last_size = (0, 0)
            while not stop_ev.is_set():
                parent_hwnd = container_hwnd_cfg or user32.FindWindowW(None, "QBrain — Multi-Browser Container")
                main_hwnd = main_hwnd_cfg or user32.FindWindowW(None, "QBrain Facebook Web Create — ULTRA FAST")
                if not parent_hwnd:
                    time.sleep(0.4)
                    continue
                rect = wintypes.RECT()
                user32.GetClientRect(parent_hwnd, ctypes.byref(rect))
                cw = max(400, rect.right - rect.left)
                ch = max(240, rect.bottom - rect.top)
                cols = max(7, threads)
                slot_w = max(120, (cw - 12) // cols)
                slot_h = max(200, ch - 62)

                with embed_lock:
                    for k in [k for k, h in slot_hwnds.items() if not user32.IsWindow(h)]:
                        del slot_hwnds[k]
                    used = set(slot_hwnds.values())

                found: list[int] = []
                def _cb(hwnd: int, _lp: int) -> bool:
                    if hwnd in (parent_hwnd, main_hwnd) or hwnd in used or not user32.IsWindowVisible(hwnd):
                        return True
                        buf = ctypes.create_unicode_buffer(256)
                        user32.GetClassNameW(hwnd, buf, 256)
                        if buf.value == "Chrome_WidgetWin_1":
                            found.append(hwnd)
                    return True
                user32.EnumWindows(EnumWindowsProc(_cb), 0)

                resized = (cw, ch) != last_size
                last_size = (cw, ch)
                with embed_lock:
                    for hwnd in found:
                        free_slot = next((i for i in range(threads) if i not in slot_hwnds), None)
                        if free_slot is None:
                            break
                        slot_hwnds[free_slot] = hwnd
                        style = (user32.GetWindowLongW(hwnd, -16) & ~0x00C00000 & ~0x00040000) | 0x40000000
                        user32.SetWindowLongW(hwnd, -16, style)
                        user32.SetParent(hwnd, parent_hwnd)
                        sx = 6 + (free_slot % cols) * slot_w
                        user32.MoveWindow(hwnd, sx, 56, slot_w - 4, slot_h, True)
                    if resized:
                        for s_idx, hwnd in list(slot_hwnds.items()):
                            sx = 6 + (s_idx % cols) * slot_w
                            user32.MoveWindow(hwnd, sx, 56, slot_w - 4, slot_h, True)
                time.sleep(0.4)
        except Exception:
            pass

    if False and not headless:
        threading.Thread(target=_layout_watcher, daemon=True).start()

    def embed_chrome(idx: int) -> None:
        return

    def worker(idx: int) -> None:
        while not stop_ev.is_set():
            try:
                num = q.get_nowait()
            except queue.Empty:
                break
            driver = None
            try:
                proxy = _next_proxy()
                if proxy:
                    hp = ":".join(proxy.split(":")[:2])
                    emit({"type": "proxy", "device": f"D{idx+1}", "detail": f"Connected → {hp}"})
                accept_lang = resolve_accept_language(lang_choice, num, idx)
                driver = engine.create_driver(
                    index=idx,
                    thread_count=threads,
                    headless=True,
                    separate_profile=separate_profile,
                    incognito=(False if proxy else True),
                    proxy=proxy,
                    accept_lang=accept_lang,
                    mobile_virtual=mobile_virtual,
                )
                frame_stop = threading.Event()
                if not headless:
                    def _stream_frames(d=driver, s_idx=idx, f_stop=frame_stop) -> None:
                        while not f_stop.is_set() and not stop_ev.is_set():
                            try:
                                b64 = d.get_screenshot_as_base64()
                                if b64:
                                    emit({"type": "frame", "slot": s_idx, "img": b64})
                            except Exception:
                                break
                            time.sleep(0.35)
                    threading.Thread(target=_stream_frames, daemon=True).start()
                def _next_num(old_num: str, reason: str) -> str | None:
                    emit({"type": "result", "number": old_num, "status": "UNKNOWN", "detail": reason})
                    try:
                        return q.get_nowait()
                    except queue.Empty:
                        return None

                def _otp_cb(target_num: str, pw_used: str = "") -> str | None:
                    if not nexor_api_key:
                        return None
                    pw_save = pw_used or custom_pw or "Auto"
                    digits = re.sub(r"\D+", "", target_num)
                    url = (
                        f"https://nexor-iprn.com/api/sms/message"
                        f"?client_key={urllib.parse.quote(nexor_api_key)}&number={digits}"
                    )
                    emit({"type": "log", "level": "INFO", "text": f"[D{idx+1}] Polling Nexor OTP for {digits}..."})
                    deadline = time.time() + 45.0
                    logged_err = False
                    while time.time() < deadline and not stop_ev.is_set():
                        try:
                            req = urllib.request.Request(
                                url,
                                headers={
                                    "User-Agent": "QBrain/1.0",
                                    "Authorization": f"Bearer {nexor_api_key}",
                                },
                            )
                            with urllib.request.urlopen(req, timeout=8) as resp:
                                raw_body = resp.read().decode("utf-8", errors="ignore")
                            data = json.loads(raw_body) if raw_body.strip() else {}
                            if isinstance(data, dict) and isinstance(data.get("data"), dict):
                                inner = data["data"]
                            else:
                                inner = data if isinstance(data, dict) else {}
                            msg_txt = str(
                                inner.get("msg")
                                or inner.get("message")
                                or inner.get("sms")
                                or inner.get("text")
                                or ""
                            )
                            m = re.search(r"\b(\d{5,8})\b", msg_txt)
                            if m:
                                otp_code = m.group(1)
                                emit({"type": "otp_received", "number": target_num, "otp": otp_code})
                                emit({"type": "log", "level": "INFO", "text": f"[D{idx+1}] OTP Received ({digits}): {otp_code}"})
                                try:
                                    with file_lock:
                                        with open(OTP_RECEIVED_FILE, "a", encoding="utf-8") as f:
                                            f.write(f"{digits} | {pw_save} | {otp_code}\n")
                                    emit({"type": "log", "level": "INFO", "text": f"[D{idx+1}] Saved to otp_received.txt: {digits} | {pw_save} | {otp_code}"})
                                except Exception as fe:
                                    emit({"type": "log", "level": "ERR", "text": f"[D{idx+1}] Save otp_received.txt failed: {fe}"})
                                if auto_confirm_otp:
                                    return otp_code
                                return None
                        except urllib.error.HTTPError as he:
                            if he.code == 404:
                                pass
                            elif he.code in (401, 403):
                                try:
                                    err_body = he.read().decode("utf-8", errors="ignore")[:120]
                                except Exception:
                                    err_body = ""
                                emit({"type": "log", "level": "ERR", "text": f"[D{idx+1}] Nexor HTTP {he.code} ({digits}): {err_body or he.reason}"})
                                return None
                            elif not logged_err:
                                logged_err = True
                                emit({"type": "log", "level": "WARN", "text": f"[D{idx+1}] Nexor HTTP {he.code} ({digits})"})
                        except Exception as exc:
                            if not logged_err:
                                logged_err = True
                                emit({"type": "log", "level": "WARN", "text": f"[D{idx+1}] Nexor error ({digits}): {str(exc)[:100]}"})
                        time.sleep(2.0)
                    emit({"type": "log", "level": "WARN", "text": f"[D{idx+1}] Nexor OTP timeout for {digits} (45s)"})
                    return None

                if reg_url == "meta://auth.meta.ai":
                    status, detail, _ok, pw_out, uid_out, ck_out = meta_engine.run_meta_ai(
                        driver=driver,
                        number=num,
                        custom_password=custom_pw,
                        resend_count=resend_count,
                        resend_delay_sec=resend_delay,
                        stop_event=stop_ev,
                        otp_provider=_otp_cb if nexor_api_key else None,
                        next_number_provider=_next_num,
                        on_screen_update=lambda _d, _i, n, txt: emit({"type": "progress", "number": n, "detail": txt}) if "resend" in (txt or "").lower() else None,
                        device_index=idx,
                    )
                elif reg_url == "ig://instagram.signup":
                    status, detail, _ok, pw_out, uid_out, ck_out = ig_engine.run_instagram(
                        driver=driver,
                        number=num,
                        custom_password=custom_pw,
                        resend_count=resend_count,
                        resend_delay_sec=resend_delay,
                        stop_event=stop_ev,
                        otp_provider=_otp_cb if nexor_api_key else None,
                        on_screen_update=lambda _d, _i, n, txt: emit({"type": "progress", "number": n, "detail": txt}) if "resend" in (txt or "").lower() else None,
                        device_index=idx,
                    )
                else:
                    status, detail, _ok, pw_out, uid_out, ck_out = engine.run_fb_create(
                        driver=driver,
                        number=num,
                        reg_url=reg_url,
                        custom_password=custom_pw,
                        resend_count=resend_count,
                        resend_delay_sec=resend_delay,
                        stop_event=stop_ev,
                        otp_provider=_otp_cb if nexor_api_key else None,
                        next_number_provider=_next_num,
                        on_screen_update=lambda _d, _i, n, txt: emit({"type": "progress", "number": n, "detail": txt}) if "resend" in (txt or "").lower() else None,
                    )
                if uid_out and ck_out:
                    with file_lock:
                        with open(UID_PASS_COOKIE_FILE, "a", encoding="utf-8") as f:
                            f.write(f"{uid_out} | {pw_out} | {ck_out}\n")
                emit({"type": "result", "number": num, "status": status, "detail": detail})
            except Exception as exc:
                emit({"type": "result", "number": num, "status": "ERROR", "detail": str(exc)[:120]})
            finally:
                try:
                    frame_stop.set()
                except Exception:
                    pass
                if driver is not None:
                    tmp_dir = getattr(driver, "_qbrain_temp_dir", None)
                    try:
                        driver.quit()
                    except Exception:
                        pass
                    if tmp_dir:
                        shutil.rmtree(tmp_dir, ignore_errors=True)
                q.task_done()

    ws = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(threads)]
    for t in ws:
        t.start()
    for t in ws:
        t.join()
    emit({"type": "done"})


if __name__ == "__main__":
    main()
