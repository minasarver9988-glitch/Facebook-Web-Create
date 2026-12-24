"""Instagram Signup & OTP Resend Automation Engine (Selenium)."""

from __future__ import annotations

import time
from typing import Callable

from selenium import webdriver
from selenium.common.exceptions import StaleElementReferenceException, WebDriverException
from selenium.webdriver.common.by import By

from fb_create_engine import (
    CONFIRM_MARKERS,
    DIDNT_RECEIVE_MARKERS,
    FBCreateBrowserEngine,
    NEXT_LABELS,
    RESEND_OPTION_MARKERS,
    detect_geo_locale_from_number,
)

IG_SIGNUP_PHONE_URL = "https://www.instagram.com/accounts/signup/phone"
IG_SIGNUP_BTN_MARKERS: tuple[str, ...] = (
    "sign up", "iscriviti", "regístrate", "s'inscrire", "registrieren", "cadastre-se", "kaydol", "daftar", "সাইন আপ", "साइन अप", "регистрация", "تسجيل",
)
IG_ERROR_MARKERS: tuple[str, ...] = (
    "something went wrong", "please try again later", "qualcosa è andato storto", "riprova più tardi",
    "algo salió mal", "une erreur s'est produite", "etwas ist schiefgelaufen", "algo deu errado",
    "bir sorun oluştu", "terjadi kesalahan", "حدث خطأ ما", "কিছু ভুল হয়েছে", "कुछ गड़बड़ हो गई", "произошла ошибка",
)


class InstagramEngine:
    """Handles Instagram phone signup, error rotation, and confirmation code resend."""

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
                    if lbl and any(lbl == m or (len(lbl) < 48 and m in lbl) for m in markers):
                        self.base._click_safe(driver, el)
                        return True
                except StaleElementReferenceException:
                    continue
        return False

    def run_instagram(
        self,
        driver: webdriver.Chrome,
        number: str,
        custom_password: str,
        resend_count: int,
        resend_delay_sec: float,
        stop_event,
        otp_provider: Callable[[str], str | None] | None = None,
        on_screen_update=None,
        device_index: int = 0,
    ) -> tuple[str, str, bool, str, str, str]:
        formatted, _ = detect_geo_locale_from_number(number)
        pw = custom_password or "QBrain@24"
        driver.get(IG_SIGNUP_PHONE_URL)

        deadline = time.time() + 180.0
        resent = 0
        typed_num = False

        while time.time() < deadline and not stop_event.is_set():
            body_l = self._body(driver)
            if not body_l:
                time.sleep(0.25)
                continue

            # Screen 1: Allow all cookies (all 12 languages)
            self.base._dismiss_cookie_consent(driver)
            if "allow the use of cookies" in body_l or "allow all cookies" in body_l:
                if self._click_text(driver, ("allow all cookies",)):
                    time.sleep(0.5)
                    continue

            # Screen 2: Share everyday moments -> sign up (any language)
            if "open instagram" in body_l or ("instagram" in body_l and any(s in body_l for s in IG_SIGNUP_BTN_MARKERS)):
                if self._click_text(driver, IG_SIGNUP_BTN_MARKERS, exact_only=True):
                    time.sleep(0.8)
                    continue

            # Screen 4: Something went wrong -> clear & rotate UA/MAC/Model/IMEI (any language)
            if any(em in body_l for em in IG_ERROR_MARKERS):
                self.base.clear_browser_data(driver)
                return ("BLOCKED", "IG: Something went wrong (rotating fingerprint)", False, pw, "", "")

            # Screen 5 & 6: Enter the confirmation code -> I didn't get the code -> Resend confirmation code (all languages)
            if (
                any(cm in body_l for cm in CONFIRM_MARKERS)
                or any(dm in body_l for dm in DIDNT_RECEIVE_MARKERS)
                or any(rm in body_l for rm in RESEND_OPTION_MARKERS)
            ):
                while resent < resend_count and not stop_event.is_set():
                    if self._click_text(driver, RESEND_OPTION_MARKERS):
                        resent += 1
                        self.base._emit_screen(
                            driver, on_screen_update, device_index, number,
                            f"Resending {resent}/{resend_count}...", force=True
                        )
                        time.sleep(max(1.0, min(resend_delay_sec, 6.0)))
                        continue
                    if self._click_text(driver, DIDNT_RECEIVE_MARKERS):
                        time.sleep(0.7)
                        continue
                    time.sleep(0.4)

                if otp_provider is not None:
                    code = otp_provider(number)
                    if code:
                        inp = self.base._find_first_visible(driver, [(By.CSS_SELECTOR, "input")])
                        if inp is not None:
                            self.base._human_type(inp, code)
                            time.sleep(0.2)
                        self._click_text(driver, NEXT_LABELS, exact_only=True)
                        time.sleep(1.5)

                self.base.clear_browser_data(driver)
                return ("FOUND", f"IG SMS OTP Sent (Resent: {resent}/{resend_count})", True, pw, "", "")

            # Screen 3: What's your mobile number? (all languages)
            if "what's your mobile number" in body_l or "mobile number" in body_l or self.base._find_first_visible(driver, [(By.CSS_SELECTOR, "input[name='phoneNumber'], input[type='tel']")]) is not None:
                inp = self.base._find_first_visible(
                    driver,
                    [(By.CSS_SELECTOR, "input[name='phoneNumber'], input[type='tel'], input[type='text'], input")],
                )
                if inp is not None:
                    if not typed_num or not (inp.get_attribute("value") or "").strip():
                        self.base._human_type(inp, formatted)
                        typed_num = True
                        time.sleep(0.25)
                    self._click_text(driver, NEXT_LABELS, exact_only=True)
                    time.sleep(1.0)
                    continue

            time.sleep(0.2)

        self.base.clear_browser_data(driver)
        return ("UNKNOWN", "IG Timeout", False, pw, "", "")
