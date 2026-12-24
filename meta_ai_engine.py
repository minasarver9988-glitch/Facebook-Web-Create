"""META.AI + Meta Accounts Center Automation Engine (Selenium)."""

from __future__ import annotations

import random
import re
import secrets
import string
import time
from typing import Callable

from selenium import webdriver
from selenium.common.exceptions import StaleElementReferenceException, WebDriverException
from selenium.webdriver.common.by import By

from fb_create_engine import FBCreateBrowserEngine, detect_geo_locale_from_number

META_AUTH_URL = (
    "https://auth.meta.com/?waterfall_id=6a5c4ede-fc46-42e0-834a-ffdaee67a0ee"
    "&redirect_uri=https%3A%2F%2Fauth.meta.com%2Foidc%2F%3Fapp_id%3D1522763855472543"
    "%26redirect_uri%3Dhttps%253A%252F%252Fauth.meta.ai%252Fecto"
    "%26response_type%3Dcode%26scope%3Dopenid%252Blinking"
    "%26state%3DeyJjc3JmX3Rva2VuIjoiR0huaUtsRVBVTzdla1RQaHdVUzlDcHA1SWZsbG83cVhVajlHbXd2eHB2MCIsInJlZGlyZWN0X3RvIjoiaHR0cHM6Ly9tZXRhLmFpL29pZGMvY2FsbGJhY2s%252FZW50cnlwb2ludD1sb2dpbl9sb2dnZWRfb3V0X2xhbmRpbmdfaGVhZGVyJndhdGVyZmFsbF9pZD02YTVjNGVkZS1mYzQ2LTQyZTAtODM0YS1mZmRhZWU2N2EwZWUmc3RhcnRlZF9hdD0xNzk3OTMyNTMyMjY0Iiwic3RhcnRlZF9hdCI6MTc5NzkzMjUzMjI2NCwid2F0ZXJmYWxsX2lkIjoiNmE1YzRlZGUtZmM0Ni00MmUwLTgzNGEtZmZkYWVlNjdhMGVlIiwiZW50cnlwb2ludCI6ImxvZ2luX2xvZ2dlZF9vdXRfbGFuZGluZ19oZWFkZXIifQ%253D%253D"
    "&waterfall_id=6a5c4ede-fc46-42e0-834a-ffdaee67a0ee"
    "&code_challenge=1jJMgZ4KIHrkQM3UscF-Sh0MkAHkJs_D80Af0Gtm0WY"
    "&code_challenge_method=S256&source_app_id=1522763855472543&force_reauth=0"
)
META_ACCOUNTS_CENTER_URL = "https://accountscenter.meta.com/"


class MetaAIEngine:
    """Handles the 24-step Meta AI signup + Accounts Center + 2FA SMS resend workflow."""

    def __init__(self, base: FBCreateBrowserEngine) -> None:
        self.base = base

    def _body(self, driver: webdriver.Chrome) -> str:
        try:
            return self.base._norm_text(driver.find_element(By.TAG_NAME, "body").text)
        except WebDriverException:
            return ""

    def _click_text(self, driver: webdriver.Chrome, markers: tuple[str, ...], exact_only: bool = False) -> bool:
        xpath = "//button | //div[@role='button'] | //a[@role='button'] | //a | //span[@role='button']"
        for el in driver.find_elements(By.XPATH, xpath):
            try:
                if not el.is_displayed():
                    continue
                lbl = self.base._norm_text(el.text or el.get_attribute("aria-label") or "")
                if not lbl:
                    continue
                matched = any(lbl == m for m in markers) if exact_only else any(m in lbl for m in markers)
                if matched:
                    self.base._click_safe(driver, el)
                    return True
            except StaleElementReferenceException:
                continue
        if not exact_only:
            for el in driver.find_elements(By.XPATH, "//span | //div"):
                try:
                    if not el.is_displayed():
                        continue
                    lbl = self.base._norm_text(el.text or "")
                    if lbl and any(lbl == m or (len(lbl) < 50 and m in lbl) for m in markers):
                        self.base._click_safe(driver, el)
                        return True
                except StaleElementReferenceException:
                    continue
        return False

    def _click_back_arrow(self, driver: webdriver.Chrome) -> bool:
        for xp in (
            "//button[@aria-label='Back' or @aria-label='Go back'] | //div[@role='button' and (@aria-label='Back' or @aria-label='Go back')]",
            "//svg[contains(@aria-label, 'Back')]/ancestor::*[@role='button' or self::button][1]",
            "//*[name()='svg']/ancestor::button[1]",
        ):
            for el in driver.find_elements(By.XPATH, xp):
                try:
                    if el.is_displayed():
                        rect = el.rect
                        if rect.get("y", 999) < 120 and rect.get("x", 999) < 120:
                            self.base._click_safe(driver, el)
                            return True
                except Exception:
                    continue
        return False

    def _handle_common_popups(self, driver: webdriver.Chrome, body_l: str) -> bool:
        if "allow the use of cookies" in body_l or "allow all cookies" in body_l:
            if self._click_text(driver, ("allow all cookies",)):
                time.sleep(0.4)
                return True
        if "welcome to meta ai" in body_l:
            if self._click_text(driver, ("continue",), exact_only=True):
                time.sleep(0.4)
                return True
        return False

    def _select_birth_year_and_password(self, driver: webdriver.Chrome, pw: str) -> bool:
        year_target = str(random.randint(1995, 2005))
        # Try native <select> or custom dropdown for Year
        for sel in driver.find_elements(By.TAG_NAME, "select"):
            try:
                if not sel.is_displayed():
                    continue
                opts = [o.text.strip() for o in sel.find_elements(By.TAG_NAME, "option")]
                if any(o in opts for o in ("1995", "2000", "2005")):
                    from selenium.webdriver.support.ui import Select
                    Select(sel).select_by_visible_text(year_target)
                    break
            except Exception:
                continue
        else:
            # Custom dropdown: click Year field / combobox and pick year
            for xp in (
                "//*[normalize-space(text())='Year']/ancestor::div[1]//*[@role='combobox' or @role='button' or self::button]",
                "//div[@role='combobox' and contains(., '19')]",
                "//button[contains(., '19') or contains(., '20')]",
            ):
                el = self.base._find_first_visible(driver, [(By.XPATH, xp)])
                if el is not None:
                    self.base._click_safe(driver, el)
                    time.sleep(0.35)
                    for opt in driver.find_elements(By.XPATH, f"//*[normalize-space(text())='{year_target}']"):
                        try:
                            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", opt)
                            self.base._click_safe(driver, opt)
                            time.sleep(0.2)
                            break
                        except Exception:
                            continue
                    break

        pw_el = self.base._find_first_visible(
            driver,
            [(By.CSS_SELECTOR, "input[type='password']"), (By.XPATH, "//input[@aria-label='Password' or @placeholder='Password']")],
        )
        if pw_el is not None and not (pw_el.get_attribute("value") or "").strip():
            self.base._human_type(pw_el, pw)
            time.sleep(0.2)
        return self._click_text(driver, ("continue",), exact_only=True)

    def _run_2fa_resend_phase(
        self,
        driver: webdriver.Chrome,
        number: str,
        twofa_resend: int,
        stop_event,
        on_screen_update,
        device_index: int,
    ) -> int:
        total_2fa_sent = 0
        driver.get(META_ACCOUNTS_CENTER_URL)
        time.sleep(1.5)
        deadline = time.time() + 180.0
        selected_indices: set[int] = set()
        current_resends = 0
        max_2fa_resends = max(10, min(12, twofa_resend or 10))

        while time.time() < deadline and not stop_event.is_set():
            body_l = self._body(driver)
            if not body_l:
                time.sleep(0.3)
                continue
            if self._handle_common_popups(driver, body_l):
                continue

            if "login and security" in body_l and "two-factor authentication" not in body_l:
                self._click_text(driver, ("login and security",))
                time.sleep(0.8)
                continue

            if "two-factor authentication" in body_l and "get started" not in body_l and "authentication app" not in body_l:
                self._click_text(driver, ("two-factor authentication",))
                time.sleep(0.8)
                continue

            if "set up extra protection" in body_l or "get started" in body_l:
                if self._click_text(driver, ("get started",)):
                    time.sleep(0.8)
                    continue

            if "sms or whatsapp" in body_l and "continue" in body_l:
                self._click_text(driver, ("sms or whatsapp",))
                time.sleep(0.3)
                self._click_text(driver, ("continue",), exact_only=True)
                time.sleep(0.8)
                continue

            if "select or add a phone number" in body_l:
                # Find selectable phone number rows (excluding "Add phone number")
                rows = []
                for el in driver.find_elements(By.XPATH, "//*[@role='radio' or @role='button' or @role='listitem' or self::label]"):
                    try:
                        if not el.is_displayed():
                            continue
                        t = self.base._norm_text(el.text or "")
                        if ("+" in t or any(ch.isdigit() for ch in t)) and "add phone" not in t:
                            rows.append(el)
                    except Exception:
                        continue
                next_idx = next((i for i in range(len(rows)) if i not in selected_indices), None)
                if next_idx is None:
                    break
                selected_indices.add(next_idx)
                current_resends = 0
                self.base._click_safe(driver, rows[next_idx])
                time.sleep(0.3)
                self._click_text(driver, ("next",), exact_only=True)
                time.sleep(1.0)
                continue

            if "enter confirmation code" in body_l or "resend code" in body_l:
                if current_resends < max_2fa_resends:
                    if self._click_text(driver, ("resend code",)):
                        current_resends += 1
                        total_2fa_sent += 1
                        self.base._emit_screen(
                            driver, on_screen_update, device_index, number,
                            f"Resending 2FA {current_resends}/{max_2fa_resends}...", force=True
                        )
                        time.sleep(1.2)
                        continue
                else:
                    # Done 10-12 resends for this number; go back to check if 2nd number exists
                    self._click_back_arrow(driver)
                    time.sleep(0.8)
                    continue

            time.sleep(0.25)

        return total_2fa_sent

    def _gen_pw(self) -> str:
        chars = string.ascii_letters + string.digits
        return "".join(secrets.choice(chars) for _ in range(10)) + "@24"

    def run_meta_ai(
        self,
        driver: webdriver.Chrome,
        number: str,
        custom_password: str,
        resend_count: int,
        resend_delay_sec: float,
        stop_event,
        otp_provider: Callable[[str], str | None] | None = None,
        next_number_provider: Callable[[str, str], str | None] | None = None,
        on_screen_update=None,
        device_index: int = 0,
    ) -> tuple[str, str, bool, str, str, str]:
        formatted, _ = detect_geo_locale_from_number(number)
        pw = custom_password or self._gen_pw()
        driver.get(META_AUTH_URL)

        deadline = time.time() + 180.0
        resent = 0
        otp_done = False

        while time.time() < deadline and not stop_event.is_set():
            body_l = self._body(driver)
            if not body_l:
                time.sleep(0.25)
                continue

            if self._handle_common_popups(driver, body_l):
                continue

            # Step 1: Meta AI landing -> "Log in"
            if "ask meta ai anything" in body_l or ("meta ai" in body_l and "log in" in body_l and "use mobile number" not in body_l):
                if self._click_text(driver, ("log in",), exact_only=True):
                    time.sleep(0.8)
                    continue

            # Step 2: "Log in or create an account" -> "Use mobile number or email [address]"
            if "use mobile number or email" in body_l:
                if self._click_text(driver, ("use mobile number or email",)):
                    time.sleep(0.8)
                    continue

            # Step 3: "What's your mobile number or email address?"
            if "what's your mobile number or email" in body_l:
                inp = self.base._find_first_visible(
                    driver,
                    [(By.CSS_SELECTOR, "input[type='tel'], input[type='text'], input")],
                )
                if inp is not None:
                    if not (inp.get_attribute("value") or "").strip():
                        self.base._human_type(inp, formatted)
                        time.sleep(0.2)
                    self._click_text(driver, ("continue",), exact_only=True)
                    time.sleep(0.8)
                    continue

            # Step 4: "Get started on Meta AI" -> birth year (1995-2005) + password + Continue
            if "get started on meta ai" in body_l or ("date of birth" in body_l and "password" in body_l):
                if self._select_birth_year_and_password(driver, pw):
                    time.sleep(1.0)
                    continue

            # Step 5: "Edit your Meta AI details" -> Confirm
            if "edit your meta ai details" in body_l:
                if self._click_text(driver, ("confirm",), exact_only=True):
                    time.sleep(1.0)
                    continue

            # Step 8/9: Popups during resend ("Try again later" / "Confirmation code sent")
            if "requested too many codes" in body_l or "try again later" in body_l:
                self._click_text(driver, ("ok",), exact_only=True)
                time.sleep(0.5)
                break

            if "confirmation code sent" in body_l:
                self._click_text(driver, ("ok",), exact_only=True)
                time.sleep(0.4)
                continue

            # Step 6/7/10: "Confirm your account" -> Send code again (resend_count) + OTP
            if "confirm your account" in body_l or "send code again" in body_l:
                if resent < resend_count:
                    if self._click_text(driver, ("send code again",)):
                        resent += 1
                        self.base._emit_screen(
                            driver, on_screen_update, device_index, number,
                            f"Resending {resent}/{resend_count}...", force=True
                        )
                        time.sleep(max(1.0, min(resend_delay_sec, 6.0)))
                        continue
                # Check OTP if provider configured
                if otp_provider is not None and not otp_done:
                    code = otp_provider(number)
                    if code:
                        otp_done = True
                        inp = self.base._find_first_visible(driver, [(By.CSS_SELECTOR, "input")])
                        if inp is not None:
                            self.base._human_type(inp, code)
                            time.sleep(0.2)
                        self._click_text(driver, ("continue",), exact_only=True)
                        time.sleep(1.5)
                        break
                # No OTP arrived -> clear & return so new browser/UA/MAC/IMEI starts with new number
                self.base.clear_browser_data(driver)
                return ("FOUND" if resent > 0 else "UNKNOWN", f"Meta AI OTP Sent ({resent}/{resend_count} | Pass: {pw})", resent > 0, pw, "", "")

            time.sleep(0.2)

        # If OTP confirmed, run Phase 2 (Accounts Center Add Contact) & Phase 3 (2FA Resend)
        if otp_done:
            driver.get(META_ACCOUNTS_CENTER_URL)
            time.sleep(1.5)
            sec_num = next_number_provider(number, "Meta AI Phase 1 OTP Confirmed") if next_number_provider else None
            ac_deadline = time.time() + 120.0
            added_sec = False
            while sec_num and time.time() < ac_deadline and not stop_event.is_set():
                body_l = self._body(driver)
                if not body_l:
                    time.sleep(0.3)
                    continue
                if self._handle_common_popups(driver, body_l):
                    continue
                if "temporary error sending your confirmation text" in body_l:
                    break
                if "1 profile" in body_l or ("meta account" in body_l and "login and security" in body_l and not added_sec):
                    if self._click_text(driver, ("1 profile", re.sub(r"\D+", "", number)[-6:])):
                        time.sleep(0.7)
                        continue
                if "your account" in body_l and "add more" in body_l:
                    if self._click_text(driver, (re.sub(r"\D+", "", number)[-6:], "+")):
                        time.sleep(0.7)
                        continue
                if "add or edit contact info" in body_l:
                    self._click_text(driver, ("add or edit contact info",))
                    time.sleep(0.7)
                    continue
                if "add new contact info" in body_l and "add mobile number" not in body_l:
                    self._click_text(driver, ("add new contact info",))
                    time.sleep(0.5)
                    continue
                if "add mobile number" in body_l and "enter mobile number" not in body_l:
                    self._click_text(driver, ("add mobile number",))
                    time.sleep(0.7)
                    continue
                if "enter mobile number" in body_l:
                    inp = self.base._find_first_visible(driver, [(By.CSS_SELECTOR, "input")])
                    if inp is not None and not (inp.get_attribute("value") or "").strip():
                        sec_fmt, _ = detect_geo_locale_from_number(sec_num)
                        self.base._human_type(inp, sec_fmt)
                        added_sec = True
                    self._click_text(driver, ("next",), exact_only=True)
                    time.sleep(1.0)
                    continue
                if "enter your confirmation code" in body_l:
                    c2 = otp_provider(sec_num) if otp_provider else None
                    if c2:
                        inp = self.base._find_first_visible(driver, [(By.CSS_SELECTOR, "input")])
                        if inp is not None:
                            self.base._human_type(inp, c2)
                        self._click_text(driver, ("next",), exact_only=True)
                        time.sleep(1.0)
                        break
                    self._click_back_arrow(driver)
                    time.sleep(0.7)
                    continue
                time.sleep(0.25)

            twofa_sent = self._run_2fa_resend_phase(driver, number, 10, stop_event, on_screen_update, device_index)
            self.base.clear_browser_data(driver)
            return ("APPROVED", f"Meta AI Complete (OTP+2FA Resent: {twofa_sent} | Pass: {pw})", True, pw, "", "")

        self.base.clear_browser_data(driver)
        return ("FOUND" if resent > 0 else "UNKNOWN", f"Meta AI Finished ({resent}/{resend_count} | Pass: {pw})", resent > 0, pw, "", "")
