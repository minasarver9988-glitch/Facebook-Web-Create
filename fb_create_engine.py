"""Facebook Web Create - Browser Automation Engine (Selenium)."""

from __future__ import annotations

import os
import random
import re
import secrets
import shutil
import string
import tempfile
import threading
import time
import zipfile
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import StaleElementReferenceException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select

COUNTRY_CODE_TO_LANG: dict[str, str] = {
    "39": "it-IT,it;q=0.9,en;q=0.8",
    "44": "en-GB,en;q=0.9",
    "1": "en-US,en;q=0.9",
    "33": "fr-FR,fr;q=0.9,en;q=0.8",
    "49": "de-DE,de;q=0.9,en;q=0.8",
    "34": "es-ES,es;q=0.9,en;q=0.8",
    "351": "pt-PT,pt;q=0.9,en;q=0.8",
    "55": "pt-BR,pt;q=0.9,en;q=0.8",
    "31": "nl-NL,nl;q=0.9,en;q=0.8",
    "32": "fr-BE,nl-BE;q=0.9,en;q=0.8",
    "880": "bn-BD,bn;q=0.9,en;q=0.8",
    "91": "en-IN,hi;q=0.9,en;q=0.8",
    "62": "id-ID,id;q=0.9,en;q=0.8",
    "60": "ms-MY,ms;q=0.9,en;q=0.8",
    "90": "tr-TR,tr;q=0.9,en;q=0.8",
    "966": "ar-SA,ar;q=0.9,en;q=0.8",
    "971": "ar-AE,ar;q=0.9,en;q=0.8",
}

LANGUAGE_OPTIONS: dict[str, str] = {
    "Mix Language (All)": "MIX",
    "Auto (From Number)": "AUTO",
    "English (en-US)": "en-US,en;q=0.9",
    "Italiano (it-IT)": "it-IT,it;q=0.9,en;q=0.8",
    "বাংলা (bn-BD)": "bn-BD,bn;q=0.9,en;q=0.8",
    "Español (es-ES)": "es-ES,es;q=0.9,en;q=0.8",
    "Français (fr-FR)": "fr-FR,fr;q=0.9,en;q=0.8",
    "Deutsch (de-DE)": "de-DE,de;q=0.9,en;q=0.8",
    "Português (pt-PT)": "pt-PT,pt;q=0.9,en;q=0.8",
    "Türkçe (tr-TR)": "tr-TR,tr;q=0.9,en;q=0.8",
    "Indonesian (id-ID)": "id-ID,id;q=0.9,en;q=0.8",
    "العربية (ar-SA)": "ar-SA,ar;q=0.9,en;q=0.8",
    "हिन्दी (hi-IN)": "hi-IN,hi;q=0.9,en;q=0.8",
    "Русский (ru-RU)": "ru-RU,ru;q=0.9,en;q=0.8",
}
_MIX_LANG_POOL: tuple[str, ...] = tuple(
    v for v in LANGUAGE_OPTIONS.values() if v not in ("MIX", "AUTO")
)


def resolve_accept_language(lang_choice: str, number: str, worker_index: int = 0) -> str:
    """Resolve Accept-Language from Mix, Auto, or a specific selected language."""
    val = LANGUAGE_OPTIONS.get(lang_choice, "MIX")
    if val == "MIX":
        return _MIX_LANG_POOL[(worker_index + random.randint(0, len(_MIX_LANG_POOL) - 1)) % len(_MIX_LANG_POOL)]
    if val == "AUTO":
        return detect_geo_locale_from_number(number)[1]
    return val

FIRST_NAMES = (
    "Alexander", "Samantha", "Benjamin", "Victoria", "Jonathan", "Christina",
    "Nicholas", "Rebecca", "Sebastian", "Gabriella", "Christopher", "Elizabeth",
    "Nathaniel", "Stephanie", "Harrison", "Catherine",
)
LAST_NAMES = (
    "Thompson", "Anderson", "Campbell", "Mitchell", "Sullivan", "Robinson",
    "Harrison", "Richardson", "Peterson", "Henderson", "Reynolds", "Hamilton",
    "Williams", "Martinez", "Davidson", "Morrison",
)

MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

# All-Language Detection Engine (Italiano, English, Español, Français, Deutsch, Português, Türkçe, Indonesian, Arabic, Bengali, Hindi, Russian)
CONFIRM_MARKERS: tuple[str, ...] = (
    "enter the confirmation code", "enter the code from your sms", "we sent an sms to", "we sent via sms to",
    "we sent a code to", "enter the 5-digit code", "enter the 6-digit code",
    # Italiano
    "inserisci il codice di conferma", "inserisci il codice a 5 cifre", "abbiamo inviato un sms",
    "abbiamo inviato un codice", "codice di conferma",
    # Español / Français / Deutsch / Português
    "introduce el código de confirmación", "ingresa el código", "hemos enviado un código",
    "saisissez le code de confirmation", "entrez le code", "nous avons envoyé un code",
    "gib den bestätigungscode ein", "bestätigungscode eingeben", "wir haben einen code",
    "insira o código de confirmação", "inserir o código de confirmação", "código de confirmação", "digite o código", "enviamos um código",
    # Türkçe / Indonesian / Arabic / Bengali / Hindi / Russian
    "onay kodunu gir", "doğrulama kodunu gir", "masukkan kode konfirmasi", "kode konfirmasi",
    "أدخل رمز التأكيد", "إدخال رمز التأكيد", "أدخل الرمز", "কনফার্মেশন কোড লিখুন", "নিশ্চিতকরণ কোড", "কোডটি লিখুন",
    "पुष्टिकरण कोड", "कन्फ़र्मेशन कोड डालें", "введите код подтверждения",
)

BLOCK_MARKERS: tuple[str, ...] = (
    "we couldn't create an account", "couldn't create an account", "temporarily blocked",
    "try again later", "something went wrong", "account has been disabled", "we suspended your account",
    # Italiano
    "non ci è stato possibile creare un account", "non è stato possibile creare un account", "impossibile creare un account", "temporaneamente bloccato",
    "riprova più tardi", "qualcosa è andato storto", "account è stato disabilitato",
    # Other languages
    "no pudimos crear una cuenta", "no se pudo crear", "nous n'avons pas pu créer", "impossible de créer un compte", "es konnte kein konto erstellt werden", "wir konnten kein konto erstellen",
    "não foi possível criar uma conta", "hesap oluşturulamadı", "senin için bir hesap oluşturamadık", "kami tidak dapat membuat akun", "kami tidak bisa membuat akun",
    "تعذر إنشاء حساب", "تعذر إنشاء حساب لك", "تعذّر إنشاء حساب لك", "हम आपके लिए अकाउंट नहीं बना सके", "আমরা আপনার জন্য কোনো অ্যাকাউন্ট তৈরি করতে পারিনি", "অ্যাকাউন্ট তৈরি করতে পারিনি", "অ্যাকাউন্ট তৈরি করা যায়নি", "не удалось создать аккаунт",
)

RESEND_STOP_MARKERS: tuple[str, ...] = (
    "couldn't send code", "an error occurred while trying to resend", "try again later",
    "impossibile inviare il codice", "si è verificato un errore durante il reinvio", "riprova più tardi",
    "no se pudo enviar el código", "impossible d'envoyer le code", "code konnte nicht gesendet werden",
    "não foi possível enviar o código", "kod gönderilemedi", "tidak dapat mengirim kode",
)

ALREADY_ACCOUNT_MARKERS: tuple[str, ...] = (
    "already an account", "existing account",
    "esiste già un account", "hai già un account",
    "ya existe una cuenta", "un compte existe déjà", "bereits ein konto",
    "já existe uma conta", "zaten bir hesap var", "sudah ada akun",
)

SAVE_LOGIN_MARKERS: tuple[str, ...] = (
    "save your login info", "salvare le informazioni di accesso", "salva le informazioni di accesso",
    "guardar tu información de inicio", "enregistrer vos informations de connexion",
    "anmeldeinformationen speichern", "salvar suas informações de login",
    "giriş bilgilerini kaydet", "simpan info login", "حفظ معلومات تسجيل الدخول", "लॉग इन क्रेडेंशियल सेव करें", "сохранить данные для входа", "আপনার লগ ইনের তথ্য সেভ করবেন",
)

DOB_POPUP_MARKERS: tuple[str, ...] = (
    "setting your date of birth", "setting your birthday", "data di nascita che stai impostando", "stai impostando la tua data di nascita",
    "impostando la data di nascita", "configurando tu fecha de nacimiento", "fecha de nacimiento se definirá",
    "définissez votre date de naissance", "défini votre date de naissance", "geburtsdatum auf",
    "definindo sua data de nascimento", "definir a tua data de nascimento", "doğum tarihini", "mengatur tanggal lahir", "تعيين تاريخ ميلادك", "सेट कर रहे हैं", "дата рождения будет установлена", "নিজের জন্মদিন", "জন্মদিন",
)

AGE_PAGE_MARKERS: tuple[str, ...] = (
    "how old are you", "quanti anni hai", "cuántos años tienes", "qué edad tienes", "introduce tu edad real", "quel âge avez-vous", "que idade tens",
    "wie alt bist du", "quantos anos você tem", "kaç yaşındasın", "berapa usia anda", "berapakah usia anda", "masukkan usia anda yang sebenarnya",
    "كم عمرك", "आपकी उम्र कितनी है", "আপনার বয়স কত", "আপনার বয়স কত", "আপনার আসল বয়স লিখুন", "আপনার আসল বয়স লিখুন", "сколько вам лет",
)

SMS_OPTION_MARKERS: tuple[str, ...] = (
    "send code via sms", "invia codice tramite sms", "invia il codice tramite sms",
    "invia codice via sms", "enviar código por sms", "envoyer le code par sms",
    "code per sms senden", "enviar código via sms", "kodu sms ile gönder", "sms ile kod gönder",
    "kirim kode melalui sms", "إرسال الرمز عبر sms", "إرسال الرمز عبر رسالة sms", "إعادة إرسال الرمز في رسالة sms", "sms पर कोड भेजें", "sms पर फिर से कोड भेजें", "отправить код в sms", "повторно отправить код в sms", "এসএমএস-এর মাধ্যমে কোড পাঠান", "sms-এর মাধ্যমে কোড",
)

DIDNT_RECEIVE_MARKERS: tuple[str, ...] = (
    "didn't get the code", "didn't receive the code",
    "non ho ricevuto il codice", "non hai ricevuto il codice",
    "no recibí el código", "no he recibido el código", "je n'ai pas reçu le code", "ich habe den code nicht erhalten", "ich habe keinen code erhalten",
    "não recebi o código", "kodu almadım", "saya tidak menerima kode", "saya tidak mendapatkan kode",
    "لم أتلق الرمز", "لم أحصل على الرمز", "मुझे कोड नहीं मिला", "я не получил(-а) код", "я не получил код", "আমি কোড পাইনি", "কোডটি পাইনি", "কোড পাইনি",
)

RESEND_OPTION_MARKERS: tuple[str, ...] = (
    "resend code to sms", "resend confirmation code",
    "invia di nuovo il codice tramite sms", "invia nuovamente il codice tramite sms", "invia nuovamente il codice", "invia di nuovo il codice",
    "reenviar código por sms", "renvoyer le code par sms", "code erneut per sms senden",
    "reenviar código via sms", "reenviar código por sms", "kodu sms ile tekrar gönder", "kirim ulang kode ke sms",
    "إعادة إرسال الرمز", "sms पर फिर से कोड भेजें", "повторно отправить код в sms", "এসএমএস-এ আবার কোড পাঠান", "কনফার্মেশন কোড আবার পাঠান", "কোড আবার পাঠান",
)

AGREE_PAGE_MARKERS: tuple[str, ...] = (
    "agree to facebook's terms", "accetta le condizioni e le normative", "accetta i termini e le normative di facebook",
    "accetti i termini", "acepta las condiciones", "accepter les conditions", "conditions générales et les politiques", "politiques de facebook",
    "nutzungsbedingungen von facebook", "concorda com os termos",
    "facebook'un koşullarını", "setujui ketentuan facebook", "setujui ketentuan dan kebijakan facebook", "শর্তাবলী ও নীতিমালার সাথে সম্মত হন",
)

NAME_ERR_MARKERS: tuple[str, ...] = (
    "name policies", "how short first names", "what's your first name", "what's your surname", "valid name",
    "normative sui nomi", "quanto possono essere brevi", "qual è il tuo nome", "qual è il tuo cognome",
    "políticas de nombres", "politique relative aux noms", "namensrichtlinien", "políticas de nomes",
    "استخدام الاسم المستخدم في الحياة اليومية",
)

NUM_ERR_MARKERS: tuple[str, ...] = (
    "recently used to verify", "try a different number", "please enter a valid mobile number",
    "recentemente usato", "prova a usare un altro numero", "utilizzato di recente per verificare", "inserisci un numero di cellulare valido",
    "se ha usado hace poco", "usa un número distinto", "se usó recientemente para verificar", "intenta con otro número", "utilisé récemment pour vérifier", "utilisé pour vérifier un autre compte", "essayer un autre numéro",
    "utilizado recentemente para verificar", "experimenta um número diferente",
    "kürzlich verwendet", "usado recentemente para verificar",
    "সাম্প্রতিক ব্যবহৃত হয়েছে", "সাম্প্রতিক ব্যবহৃত হয়েছে", "অন্য নাম্বার চেষ্টা করুন", "অন্য নম্বর চেষ্টা করুন",
    "doğrulamak için kullanıldı", "farklı bir numara dene",
    "baru-baru ini digunakan untuk memverifikasi akun lain", "cobalah nomor yang lain",
    "تم استخدام رقم الهاتف", "يرجى تجربة رقم مختلف", "अन्य नंबर का उपयोग करें", "किसी और खाते को सत्यापित करने के लिए किया गया था", "попробуйте другой номер", "связан с другим аккаунтом",
)

EMAIL_PAGE_MARKERS: tuple[str, ...] = (
    "what's your email", "enter your email", "apa email anda", "email harus diisi",
    "qual è il tuo indirizzo email", "cuál es tu correo", "adresse e-mail", "e-posta adresin nedir",
)

SIGNUP_MOBILE_BTN_MARKERS: tuple[str, ...] = (
    "sign up with mobile", "use your mobile number", "daftar dengan nomor ponsel",
    "iscriviti con il numero", "registrarte con tu número", "cep telefonu numaranla kaydol",
)

NOT_NOW_LABELS: tuple[str, ...] = (
    "not now", "non ora", "ahora no", "pas maintenant", "plus tard", "jetzt nicht", "agora não", "şimdi değil", "nanti saja", "lain kali", "ليس الآن", "अभी नहीं", "এখন নয়", "এখন নয়", "এখন না",
)

NEXT_LABELS: tuple[str, ...] = (
    "next", "avanti", "siguiente", "suivant", "weiter", "seguinte", "avançar", "ileri", "berikutnya", "التالي", "आगे बढ़ें", "পরবর্তী", "далее",
)

CONTINUE_LABELS: tuple[str, ...] = (
    "continue", "continua", "continuar", "continuer", "weiter", "devam et", "devam", "lanjutkan", "lanjut", "متابعة", "जारी रखें", "চালিয়ে যান", "продолжить",
)

ACTION_BTN_MARKERS: tuple[str, ...] = (
    "submit", "invia", "enviar", "envoyer", "senden", "gönder", "kirim",
    "get started", "inizia", "empezar", "commencer", "démarrer", "los geht's", "começar", "başla", "mulai", "بدء الاستخدام", "शुरू करें", "начать", "শুরু করা যাক",
    "create new account", "crea nuovo account", "crear cuenta nueva", "créer un compte",
    "sign up", "iscriviti", "registrati", "regístrate", "s'inscrire", "registrieren", "cadastre-se", "kaydol", "daftar",
    "i agree", "accetto", "acepto", "j'accepte", "j’accepte", "ich stimme zu", "concordo", "kabul ediyorum", "saya setuju", "أوافق", "मैं सहमत हूँ", "принимаю", "আমি সম্মত",
    "skip", "salta", "omitir", "ignorer", "überspringen", "pular", "atla", "lewati",
    "accept", "accetta", "aceptar", "accepter", "akzeptieren", "aceitar", "kabul et", "terima", "موافق", "сохранить",
) + NEXT_LABELS + CONTINUE_LABELS + NOT_NOW_LABELS

EXCLUDE_BTN_MARKERS: tuple[str, ...] = (
    "log in", "login", "accedi", "iniciar sesión", "se connecter", "anmelden", "entrar", "giriş yap", "masuk", "লগ ইন",
    "already have", "hai già un account", "ya tienes una cuenta", "vous avez déjà",
    "cancel", "annulla", "cancelar", "annuler", "abbrechen", "iptal", "batal",
    "find my account", "trova il mio account", "buscar mi cuenta", "chercher mon compte", "encontrar a minha conta", "hesabımı bul", "cari akun saya", "আমার অ্যাকাউন্টটি খুঁজে দিন", "বাতিল করুন",
    "daftar dengan email", "sign up with email", "gunakan tanggal lahir",
)

GENDER_FEMALE_MARKERS: tuple[str, ...] = ("female", "donna", "mujer", "femme", "weiblich", "feminino", "kadın", "perempuan", "أنثى", "মহিলা", "महिला")
GENDER_MALE_MARKERS: tuple[str, ...] = ("male", "uomo", "hombre", "homme", "männlich", "masculino", "erkek", "laki-laki", "ذكر", "পুরুষ", "पुरुष")

REG_ENDPOINTS: dict[str, str] = {
    "Mobile Web (m.facebook.com/reg)": "https://m.facebook.com/reg/",
    "Desktop Web (www.facebook.com/reg)": "https://www.facebook.com/reg/",
    "META.AI (auth.meta.com)": "meta://auth.meta.ai",
    "Instagram (instagram.com/accounts/signup/phone)": "ig://instagram.signup",
    "Reg Auto OTP: m.facebook": "https://m.facebook.com/reg/",
    "Reg Auto OTP: Official Facebook": "https://www.facebook.com/reg/",
}

MOBILE_USER_AGENTS: tuple[str, ...] = (
    "Mozilla/5.0 (Linux; Android 14; SM-S928B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 13; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 14; SM-A546E) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 13; Pixel 7 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 14; CPH2581) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 13; 23117RA68G) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 13; V2250) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36",
)

DESKTOP_USER_AGENTS: tuple[str, ...] = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 11.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
)


def detect_geo_locale_from_number(number: str) -> tuple[str, str]:
    """Return (+E164_number, Accept-Language) matched to calling code."""
    digits = re.sub(r"[^\d]", "", number.strip())
    if digits.startswith("00"):
        digits = digits[2:]
    formatted = f"+{digits}" if digits else number.strip()
    accept_lang = "en-US,en;q=0.9"
    for code in sorted(COUNTRY_CODE_TO_LANG.keys(), key=len, reverse=True):
        if digits.startswith(code):
            accept_lang = COUNTRY_CODE_TO_LANG[code]
            break
    return formatted, accept_lang


def parse_numbers(raw_text: str) -> list[str]:
    """Extract unique, non-empty phone numbers from raw text."""
    seen: set[str] = set()
    result: list[str] = []
    for line in raw_text.splitlines():
        cleaned = line.strip()
        if not cleaned:
            continue
        if cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def generate_random_password(length: int = 12) -> str:
    """Generate a strong random password for account registration."""
    alphabet = string.ascii_letters + string.digits + "!@#$"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def find_chrome_executable() -> str | None:
    """Locate Google Chrome executable on Windows."""
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return shutil.which("chrome") or shutil.which("chrome.exe")


def compute_grid_window_rect(
    index: int, total_windows: int, screen_w: int, screen_h: int
) -> tuple[int, int, int, int]:
    """Compute (x, y, width, height) to tile visible Chrome windows neatly inside screen."""
    usable_h = max(400, screen_h - 48)
    if total_windows <= 18:
        cols = max(1, min(total_windows, 6))
    else:
        cols = max(6, min(8, (total_windows + 2) // 3))
    rows = max(1, (total_windows + cols - 1) // cols)
    w = max(160, screen_w // cols)
    h = max(180, usable_h // rows)
    col = index % cols
    row = (index // cols) % rows
    x = min(col * w, max(0, screen_w - w))
    y = min(row * h, max(0, usable_h - h))
    return x, y, w, h


def _parse_proxy_parts(proxy_str: str) -> tuple[str, str, str | None, str | None, str]:
    """Parse proxy formats: scheme://host:port, host:port, or host:port:user:pass."""
    raw = proxy_str.strip()
    scheme = "http"
    if "://" in raw:
        scheme, rest = raw.split("://", 1)
    else:
        rest = raw

    if "@" in rest:
        auth, hostport = rest.rsplit("@", 1)
        user, pwd = auth.split(":", 1)
        host, port = hostport.rsplit(":", 1)
        return host, port, user, pwd, scheme

    parts = rest.split(":")
    if len(parts) == 2:
        return parts[0], parts[1], None, None, scheme
    if len(parts) >= 4:
        return parts[0], parts[1], parts[2], parts[3], scheme
    return rest, "", None, None, scheme


def _create_proxy_auth_extension(
    host: str, port: str, user: str, pwd: str, target_dir: str
) -> str:
    """Create a minimal Chrome extension zip to supply proxy credentials."""
    manifest_json = """{
  "version": "1.0.0",
  "manifest_version": 2,
  "name": "Proxy Auth Helper",
  "permissions": ["proxy", "tabs", "unlimitedStorage", "storage", "<all_urls>", "webRequest", "webRequestBlocking"],
  "background": {"scripts": ["background.js"]},
  "minimum_chrome_version": "22.0.0"
}"""
    background_js = f"""
var config = {{
  mode: "fixed_servers",
  rules: {{
    singleProxy: {{ scheme: "http", host: "{host}", port: parseInt({port}) }},
    bypassList: ["localhost"]
  }}
}};
chrome.proxy.settings.set({{value: config, scope: "regular"}}, function() {{}});
chrome.webRequest.onAuthRequired.addListener(
  function(details) {{ return {{ authCredentials: {{ username: "{user}", password: "{pwd}" }} }}; }},
  {{urls: ["<all_urls>"]}},
  ["blocking"]
);
"""
    zip_path = os.path.join(target_dir, "proxy_auth_ext.zip")
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("manifest.json", manifest_json)
        zf.writestr("background.js", background_js)
    return zip_path


class FBCreateBrowserEngine:
    """Manages Chrome drivers and runs the Facebook Web Create flow."""

    def __init__(self) -> None:
        self.temp_dirs: list[str] = []
        self._lock = threading.Lock()
        self._last_screen_ts: dict[int, float] = {}
        self._chromedriver_path: str | None = shutil.which("chromedriver") or shutil.which("chromedriver.exe")

    def create_driver(
        self,
        index: int,
        thread_count: int,
        headless: bool,
        separate_profile: bool,
        incognito: bool,
        proxy: str | None = None,
        accept_lang: str = "en-US,en;q=0.9",
        screen_w: int = 1920,
        screen_h: int = 1080,
        mobile_virtual: bool = True,
        user_agent_override: str = "",
    ) -> webdriver.Chrome:
        """Create an isolated, anti-detect Chrome WebDriver instance."""
        opts = Options()
        chrome_bin = find_chrome_executable()
        if chrome_bin:
            opts.binary_location = chrome_bin

        if headless:
            opts.add_argument("--headless=new")
            opts.add_argument("--window-size=380,720" if mobile_virtual else "--window-size=1280,900")
        else:
            slot_idx = index % max(1, thread_count)
            cols = max(1, thread_count) if thread_count <= 8 else max(4, (thread_count + 1) // 2)
            rows = 1 if thread_count <= 8 else 2
            top_h = max(360, int(screen_h * 0.54))
            win_w = min(270, max(210, screen_w // cols))
            win_h = max(320, top_h // rows)
            win_x = (slot_idx % cols) * win_w
            win_y = ((slot_idx // cols) % rows) * win_h
            opts.add_argument("--app=about:blank")
            if mobile_virtual:
                opts.add_argument("--force-device-scale-factor=0.68")
            opts.add_argument(f"--window-size={win_w},{win_h}")
            opts.add_argument(f"--window-position={win_x},{win_y}")

        if user_agent_override:
            opts.add_argument(f"--user-agent={user_agent_override}")
        elif mobile_virtual:
            opts.add_argument(f"--user-agent={random.choice(MOBILE_USER_AGENTS)}")
        elif headless:
            opts.add_argument(f"--user-agent={random.choice(DESKTOP_USER_AGENTS)}")
        if incognito and not (proxy and "@" in proxy or (proxy and len(proxy.split(":")) >= 4)):
            # Extensions cannot load in incognito by default without user toggle
            opts.add_argument("--incognito")

        opts.page_load_strategy = "eager"
        opts.add_argument("--disable-blink-features=AutomationControlled")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--no-first-run")
        opts.add_argument("--no-default-browser-check")
        opts.add_argument("--disable-background-timer-throttling")
        opts.add_argument("--disable-renderer-backgrounding")
        opts.add_argument("--disable-notifications")
        opts.add_argument("--disable-save-password-bubble")
        if not headless:
            opts.add_argument("--disable-gpu")
        primary_lang = accept_lang.split(",")[0].strip() or "en-US"
        opts.add_argument(f"--lang={primary_lang}")
        opts.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
        opts.add_experimental_option("useAutomationExtension", False)
        opts.add_experimental_option(
            "prefs",
            {
                "credentials_enable_service": False,
                "profile.password_manager_enabled": False,
                "profile.password_manager_leak_detection": False,
                "autofill.profile_enabled": False,
                "profile.managed_default_content_settings.images": 2,
                "intl.accept_languages": accept_lang,
            },
        )

        temp_dir = None
        if separate_profile:
            temp_dir = tempfile.mkdtemp(prefix=f"fb_create_{index}_")
            with self._lock:
                self.temp_dirs.append(temp_dir)
            opts.add_argument(f"--user-data-dir={temp_dir}")

        has_proxy_ext = False
        if proxy:
            host, port, user, pwd, scheme = _parse_proxy_parts(proxy)
            if user and pwd:
                ext_dir = temp_dir or tempfile.mkdtemp(prefix="fb_px_")
                if not temp_dir:
                    with self._lock:
                        self.temp_dirs.append(ext_dir)
                ext_zip = _create_proxy_auth_extension(host, port, user, pwd, ext_dir)
                opts.add_extension(ext_zip)
                has_proxy_ext = True
            elif host and port:
                opts.add_argument(f"--proxy-server={scheme}://{host}:{port}")

        if not has_proxy_ext:
            opts.add_argument("--disable-extensions")

        service = None
        with self._lock:
            cached_cd = self._chromedriver_path
        if cached_cd and os.path.isfile(cached_cd):
            service = Service(executable_path=cached_cd)

        driver = webdriver.Chrome(service=service, options=opts) if service else webdriver.Chrome(options=opts)
        if not cached_cd:
            try:
                cd_path = getattr(getattr(driver, "service", None), "path", None)
                if cd_path and os.path.isfile(str(cd_path)):
                    with self._lock:
                        self._chromedriver_path = str(cd_path)
            except Exception:
                pass
        driver.set_page_load_timeout(120)
        if temp_dir:
            setattr(driver, "_qbrain_temp_dir", temp_dir)

        try:
            is_ios = "iphone" in (user_agent_override or "").lower() or (mobile_virtual and random.random() < 0.35)
            cores = random.choice((4, 6, 8))
            mem = random.choice((4, 6, 8))
            vw, vh = random.choice(((390, 844), (393, 852))) if is_ios else random.choice(((360, 800), (412, 915), (384, 854)))
            plat = "iPhone" if is_ios else "Linux armv8l"
            gl_vendor = "Apple Inc." if is_ios else random.choice(("Qualcomm", "ARM"))
            gl_rend = "Apple GPU" if is_ios else random.choice(("Adreno (TM) 740", "Adreno (TM) 730", "Mali-G715"))
            sess_mac = ":".join(f"{random.randint(0, 255):02x}" for _ in range(6))
            sess_imei = "".join(str(random.randint(0, 9)) for _ in range(15))
            sess_dev_id = secrets.token_hex(8)
            primary_lang = accept_lang.split(",")[0].strip() or "en-US"
            base_lang = primary_lang.split("-")[0]
            driver.execute_cdp_cmd(
                "Page.addScriptToEvaluateOnNewDocument",
                {
                    "source": (
                        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
                        f"Object.defineProperty(navigator, 'platform', {{get: () => '{plat}'}});"
                        f"Object.defineProperty(navigator, 'hardwareConcurrency', {{get: () => {cores}}});"
                        f"Object.defineProperty(navigator, 'deviceMemory', {{get: () => {mem}}});"
                        f"Object.defineProperty(navigator, 'language', {{get: () => '{primary_lang}'}});"
                        f"Object.defineProperty(navigator, 'languages', {{get: () => ['{primary_lang}', '{base_lang}']}});"
                        f"window.__qbrain_hw = {{mac:'{sess_mac}',imei:'{sess_imei}',devId:'{sess_dev_id}'}};"
                        "const _getParam = WebGLRenderingContext.prototype.getParameter;"
                        "WebGLRenderingContext.prototype.getParameter = function(p) {"
                        f"  if (p === 37445) return '{gl_vendor}';"
                        f"  if (p === 37446) return '{gl_rend}';"
                        "  return _getParam.apply(this, arguments);"
                        "};"
                    )
                },
            )
            if mobile_virtual:
                driver.execute_cdp_cmd(
                    "Emulation.setDeviceMetricsOverride",
                    {
                        "width": vw,
                        "height": vh,
                        "deviceScaleFactor": 2,
                        "mobile": True,
                    },
                )
        except Exception:
            pass

        if not headless:
            x, y, w, h = compute_grid_window_rect(index, thread_count, screen_w, screen_h)
            try:
                driver.set_window_rect(x=x, y=y, width=w, height=h)
            except Exception:
                pass

        return driver

    def cleanup_driver_profile(self, driver: webdriver.Chrome) -> None:
        """Remove the temporary profile directory associated with a single driver."""
        temp_dir = getattr(driver, "_qbrain_temp_dir", None)
        if not temp_dir:
            return
        with self._lock:
            if temp_dir in self.temp_dirs:
                self.temp_dirs.remove(temp_dir)
        shutil.rmtree(temp_dir, ignore_errors=True)

    def cleanup_temp_profiles(self) -> None:
        """Remove temporary Chrome profile directories."""
        with self._lock:
            dirs = list(self.temp_dirs)
            self.temp_dirs.clear()
        for d in dirs:
            shutil.rmtree(d, ignore_errors=True)

    @staticmethod
    def _norm_text(text: str) -> str:
        return text.replace("\u2019", "'").replace("\u2018", "'").replace("\u00a0", " ").lower().replace("\u0307", "").strip()

    @staticmethod
    def _click_safe(driver: webdriver.Chrome, element) -> None:
        try:
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
            time.sleep(0.12)
            element.click()
        except Exception:
            driver.execute_script("arguments[0].click();", element)

    @staticmethod
    def _human_type(element, text: str) -> None:
        try:
            element.click()
        except Exception:
            pass
        element.send_keys(Keys.CONTROL, "a")
        element.send_keys(Keys.BACKSPACE)
        element.send_keys(text)

    def _dismiss_cookie_consent(self, driver: webdriver.Chrome) -> None:
        allow_words = (
            "allow all cookies", "accept all", "allow essential and optional cookies",
            "consenti tutti i cookie", "accetta tutti", "permitir todas las cookies",
            "autoriser tous les cookies", "alle cookies erlauben", "permitir todos os cookies",
            "সব কুকির অনুমতি দিন", "izinkan semua cookie", "tüm çerezlere izin ver",
            "सभी कुकीज़ के लिए परमिशन दें", "السماح بكل ملفات تعريف الارتباط", "разрешить все файлы cookie",
        )
        try:
            for css in (
                "[data-cookiebanner='accept_button']",
                "[data-testid='cookie-policy-manage-dialog-accept-button']",
            ):
                for btn in driver.find_elements(By.CSS_SELECTOR, css):
                    try:
                        if btn.is_displayed():
                            self._click_safe(driver, btn)
                            time.sleep(0.15)
                            return
                    except Exception:
                        pass
            for btn in driver.find_elements(By.XPATH, "//button | //div[@role='button']"):
                try:
                    if not btn.is_displayed():
                        continue
                    txt = (btn.text or btn.get_attribute("aria-label") or "").strip().lower()
                    if any(w in txt for w in allow_words):
                        self._click_safe(driver, btn)
                        time.sleep(0.35)
                        return
                except StaleElementReferenceException:
                    continue
        except Exception:
            pass

    @staticmethod
    def _find_first_visible(driver: webdriver.Chrome, locators: list[tuple[str, str]]):
        for by, sel in locators:
            try:
                for el in driver.find_elements(by, sel):
                    if el.is_displayed():
                        return el
            except Exception:
                pass
        return None

    def _select_custom_dropdown(
        self,
        driver: webdriver.Chrome,
        trigger_locators: list[tuple[str, str]],
        target_values: list[str],
    ) -> bool:
        trigger = self._find_first_visible(driver, trigger_locators)
        if trigger is None:
            return False
        self._click_safe(driver, trigger)
        time.sleep(0.35)
        targets_l = [t.lower() for t in target_values]
        option_xpaths = [
            "//*[@role='option' or @role='menuitem' or @role='radio']",
            "//div[@role='listbox']//div | //ul[@role='listbox']//li",
        ]
        for xp in option_xpaths:
            try:
                for opt in driver.find_elements(By.XPATH, xp):
                    if not opt.is_displayed():
                        continue
                    txt = (opt.text or opt.get_attribute("aria-label") or "").strip().lower()
                    if txt in targets_l or any(txt == t for t in targets_l):
                        self._click_safe(driver, opt)
                        time.sleep(0.2)
                        return True
            except Exception:
                pass
        return False

    def _find_by_text_markers(
        self, driver: webdriver.Chrome, tag_xpath: str, markers: tuple[str, ...], exclude: tuple[str, ...] = ()
    ):
        for el in driver.find_elements(By.XPATH, tag_xpath):
            try:
                if not el.is_displayed():
                    continue
                txt = self._norm_text(el.text or el.get_attribute("value") or el.get_attribute("aria-label") or "")
                if not txt:
                    continue
                if exclude and any(ex in txt for ex in exclude):
                    continue
                if any(m in txt for m in markers):
                    return el
            except StaleElementReferenceException:
                continue
        return None

    def _resend_confirmation_code(
        self,
        driver: webdriver.Chrome,
        resend_count: int,
        stop_event: threading.Event,
        block_markers: tuple[str, ...],
        resend_delay_sec: float = 8.0,
        on_screen_update=None,
        device_index: int = 0,
        number: str = "",
        on_log=None,
    ) -> tuple[int, bool]:
        """Click 'I didn't get/receive the code' -> 'Resend code to SMS' (any language) up to resend_count times."""
        resent = 0

        for idx in range(resend_count):
            if stop_event.is_set():
                break
            try:
                cur_u = driver.current_url.lower()
                body_l = self._norm_text(driver.find_element(By.TAG_NAME, "body").text)
                if "checkpoint" in cur_u or any(m in body_l for m in block_markers):
                    return resent, True
                if any(rm in body_l for rm in RESEND_STOP_MARKERS):
                    break
            except WebDriverException:
                break

            try:
                btn = None
                for _ in range(20):
                    btn = self._find_by_text_markers(
                        driver, "//button | //div[@role='button'] | //a[@role='button']", DIDNT_RECEIVE_MARKERS
                    )
                    if btn is not None or stop_event.is_set():
                        break
                    time.sleep(0.25)
                if btn is None:
                    break

                self._click_safe(driver, btn)

                resend_opt = None
                for _ in range(16):
                    time.sleep(0.22)
                    resend_opt = self._find_by_text_markers(
                        driver,
                        "//button | //div[@role='button'] | //*[@role='menuitem'] | //li",
                        RESEND_OPTION_MARKERS,
                        exclude=("whatsapp", "email", "e-mail"),
                    )
                    if resend_opt is None:
                        resend_opt = self._find_by_text_markers(
                            driver,
                            "//button | //div[@role='button'] | //*[@role='menuitem']",
                            ("sms", "এসএমএস"),
                            exclude=("whatsapp", "email", "e-mail", "ইমেইল", "enter the", "inserisci", "লিখুন"),
                        )
                    if resend_opt is not None or stop_event.is_set():
                        break
                if resend_opt is None:
                    break

                self._click_safe(driver, resend_opt)
                resent += 1
                if on_log is not None:
                    try:
                        on_log(f"[Device {device_index + 1}] {number} -> Resent {resent}/{resend_count}", "INFO")
                    except Exception:
                        pass
                self._emit_screen(
                    driver, on_screen_update, device_index, number, f"Resending {resent}/{resend_count}...", force=True
                )
            except StaleElementReferenceException:
                time.sleep(0.2)
                continue

            # Check immediately if Facebook returned a resend error/toast banner
            time.sleep(0.8)
            try:
                body_after = self._norm_text(driver.find_element(By.TAG_NAME, "body").text)
                if any(rm in body_after for rm in RESEND_STOP_MARKERS):
                    break
            except WebDriverException:
                break

            if idx + 1 < resend_count and resend_delay_sec > 0.8:
                wait_rem = resend_delay_sec - 0.8
                end_wait = time.time() + wait_rem
                while time.time() < end_wait and not stop_event.is_set():
                    time.sleep(min(0.25, max(0.05, end_wait - time.time())))

        return resent, False

    def clear_browser_data(self, driver: webdriver.Chrome) -> None:
        """Clear cookies, localStorage, sessionStorage, and cache in the current browser."""
        try:
            driver.delete_all_cookies()
        except Exception:
            pass
        try:
            driver.execute_script(
                "try{localStorage.clear();}catch(e){}"
                "try{sessionStorage.clear();}catch(e){}"
            )
        except Exception:
            pass
        try:
            driver.execute_cdp_cmd("Network.clearBrowserCookies", {})
            driver.execute_cdp_cmd("Network.clearBrowserCache", {})
        except Exception:
            pass

    @staticmethod
    def extract_uid_and_cookies(driver: webdriver.Chrome) -> tuple[str, str]:
        """Return (c_user_uid, 'name=value; ...') from the active Chrome session."""
        cookies = driver.get_cookies() or []
        uid = ""
        parts: list[str] = []
        for c in cookies:
            name = str(c.get("name", "")).strip()
            val = str(c.get("value", ""))
            if not name:
                continue
            parts.append(f"{name}={val}")
            if name == "c_user" and val:
                uid = val
        return uid, "; ".join(parts)

    def submit_confirmation_otp(
        self,
        driver: webdriver.Chrome,
        otp: str,
        stop_event: threading.Event,
        block_markers: tuple[str, ...],
    ) -> tuple[str, str, str, str]:
        """Enter 5-digit OTP, click Continue, and check approval vs ban.

        Returns (status, detail, uid, cookie_str).
        """
        code = re.sub(r"[^\d]", "", otp.strip())
        if not code:
            return ("ERROR", "Empty OTP", "", "")

        code_locators = [
            (By.CSS_SELECTOR, "input[name='code']"),
            (By.XPATH, "//input[@aria-label='Confirmation code' or @placeholder='Confirmation code']"),
            (By.XPATH, "//input[@type='text' or @type='tel' or @type='number']"),
        ]
        code_el = self._find_first_visible(driver, code_locators)
        if code_el is None:
            return ("ERROR", "OTP input box not found", "", "")

        self._human_type(code_el, code)
        time.sleep(0.4)

        cont_btn = self._find_first_visible(
            driver,
            [
                (By.XPATH, "//button[contains(., 'Continue')]"),
                (By.XPATH, "//div[@role='button' and contains(., 'Continue')]"),
                (By.XPATH, "//input[@type='submit']"),
            ],
        )
        if cont_btn is not None:
            self._click_safe(driver, cont_btn)

        end_t = time.time() + 20.0
        while time.time() < end_t and not stop_event.is_set():
            time.sleep(1.0)
            try:
                cur_u = driver.current_url.lower()
                body_l = self._norm_text(driver.find_element(By.TAG_NAME, "body").text)
            except WebDriverException:
                continue

            if "checkpoint" in cur_u or any(m in body_l for m in block_markers):
                self.clear_browser_data(driver)
                return ("BLOCKED", "ID Banned / Checkpoint (Browser Cleared)", "", "")

            if "code doesn't match" in body_l or "invalid code" in body_l or "incorrect code" in body_l:
                return ("ERROR", "Invalid / Incorrect OTP", "", "")

            uid, cookie_str = self.extract_uid_and_cookies(driver)
            if uid and "confirmemail" not in cur_u:
                return ("APPROVED", f"ID Approved (UID: {uid})", uid, cookie_str)

        uid, cookie_str = self.extract_uid_and_cookies(driver)
        if uid:
            return ("APPROVED", f"ID Approved (UID: {uid})", uid, cookie_str)
        return ("UNKNOWN", "OTP submitted, approval not confirmed", "", "")

    def _emit_screen(
        self,
        driver: webdriver.Chrome,
        on_screen_update,
        device_index: int,
        number: str,
        status: str,
        force: bool = False,
    ) -> None:
        if on_screen_update is None:
            return
        now = time.time()
        with self._lock:
            last_ts = self._last_screen_ts.get(device_index, 0.0)
            if not force and (now - last_ts) < 1.2:
                return
            self._last_screen_ts[device_index] = now
        try:
            png = driver.get_screenshot_as_png()
        except Exception:
            png = None
        try:
            on_screen_update(device_index, number, status, png)
        except Exception:
            pass

    def run_fb_create(
        self,
        driver: webdriver.Chrome,
        reg_url: str,
        number: str,
        stop_event: threading.Event,
        wait_after_otp_sec: float = 4.5,
        custom_password: str = "",
        resend_count: int = 0,
        resend_delay_sec: float = 8.0,
        otp_provider=None,
        on_otp_sent=None,
        on_screen_update=None,
        device_index: int = 0,
        on_log=None,
        next_number_provider=None,
    ) -> tuple[str, str, bool, str, str, str]:
        """Execute Facebook Web Create flow for a single phone number.

        Returns (status, detail, otp_sent, password_used, uid, cookie_str).
        """
        formatted, _ = detect_geo_locale_from_number(number)
        driver.get(reg_url)
        time.sleep(0.25)
        self._dismiss_cookie_consent(driver)
        self._emit_screen(driver, on_screen_update, device_index, number, "Filling Form...")

        first = random.choice(FIRST_NAMES)
        last = random.choice(LAST_NAMES)
        pw = custom_password.strip() if custom_password and custom_password.strip() else generate_random_password()
        b_day = str(random.randint(1, 28))
        b_month_idx = random.randint(1, 12)
        b_month_str = str(b_month_idx)
        b_month_name = MONTH_NAMES[b_month_idx - 1]
        b_year = str(random.randint(1995, 2005))
        age_val = str(random.randint(25, 45))
        gender_choice = random.choice(("Male", "Female"))

        confirm_markers = CONFIRM_MARKERS
        block_markers = BLOCK_MARKERS

        dob_done = False
        gender_done = False
        last_next_ts = 0.0
        last_agree_ts = 0.0
        last_name_retry_ts = 0.0
        last_num_retry_ts = 0.0
        last_activity_ts = time.time()
        last_sig = ""

        try:
            loading_start_ts = 0.0
            while not stop_event.is_set():
                try:
                    # Only pause briefly if still in initial 'loading' state (allow 'interactive' & 'complete')
                    try:
                        ready = driver.execute_script("return document.readyState")
                    except Exception:
                        ready = "complete"
                    if ready == "loading":
                        if loading_start_ts == 0.0:
                            loading_start_ts = time.time()
                        if time.time() - loading_start_ts < 20.0:
                            time.sleep(0.2)
                            continue
                    else:
                        loading_start_ts = 0.0

                    if time.time() - last_activity_ts > 180.0:
                        break

                    self._dismiss_cookie_consent(driver)
                    cur_u = driver.current_url.lower()
                    try:
                        body_l = self._norm_text(driver.find_element(By.TAG_NAME, "body").text)
                    except WebDriverException:
                        time.sleep(0.2)
                        continue

                    try:
                        if driver.execute_script("return document.readyState") != "complete" or len(body_l) < 12:
                            last_activity_ts = time.time()
                    except Exception:
                        pass
                    sig = f"{cur_u}|{body_l[:150]}"
                    if sig != last_sig:
                        last_sig = sig
                        last_activity_ts = time.time()

                    # Universal block-toast check after clicking I Agree (any language)
                    if last_agree_ts > 0 and (time.time() - last_agree_ts >= 0.4):
                        for al in driver.find_elements(By.CSS_SELECTOR, "[role='alert'], [role='status']"):
                            try:
                                if al.is_displayed():
                                    al_txt = (al.text or "").strip()
                                    if len(al_txt) >= 6:
                                        return ("BLOCKED", f"Blocked after I Agree: {al_txt[:80]}", False, pw, "", "")
                            except Exception:
                                pass

                    # Handle "Confirm your mobile number" -> MUST select "Send code via SMS" BEFORE clicking Continue (any language)
                    if any(sm in body_l for sm in SMS_OPTION_MARKERS) and not any(cm in body_l for cm in confirm_markers):
                        radios_sms = [
                            r
                            for r in driver.find_elements(By.CSS_SELECTOR, "input[type='radio'], [role='radio']")
                            if r.is_displayed()
                        ]
                        sms_row = self._find_by_text_markers(
                            driver,
                            "//*[@role='radio' or @role='button' or @tabindex='0' or self::label]",
                            SMS_OPTION_MARKERS,
                            exclude=("whatsapp", "email", "e-mail"),
                        )
                        if sms_row is None:
                            sms_span = self._find_by_text_markers(
                                driver,
                                "//span | //div",
                                SMS_OPTION_MARKERS,
                                exclude=("whatsapp", "email", "e-mail", "carrier", "operador", "চার্জ"),
                            )
                            if sms_span is not None:
                                try:
                                    sms_row = sms_span.find_element(
                                        By.XPATH,
                                        "./ancestor::*[@role='radio' or @role='button' or @tabindex='0' or self::label][1]",
                                    )
                                except Exception:
                                    sms_row = sms_span

                        target_sms = radios_sms[1] if len(radios_sms) >= 2 else sms_row
                        if target_sms is None:
                            time.sleep(0.25)
                            continue

                        self._click_safe(driver, target_sms)
                        time.sleep(0.4)
                        if sms_row is not None and sms_row is not target_sms:
                            try:
                                is_sel = target_sms.is_selected() or (target_sms.get_attribute("aria-checked") or "").lower() == "true"
                            except Exception:
                                is_sel = False
                            if not is_sel:
                                self._click_safe(driver, sms_row)
                                time.sleep(0.4)

                        if len(radios_sms) >= 2:
                            try:
                                r0 = radios_sms[0]
                                r1 = radios_sms[1]
                                r0_chk = r0.is_selected() or (r0.get_attribute("aria-checked") or "").lower() == "true"
                                r1_chk = r1.is_selected() or (r1.get_attribute("aria-checked") or "").lower() == "true"
                                if r0_chk and not r1_chk:
                                    # Try clicking parent container of SMS text if radio still on WhatsApp
                                    if sms_row is not None:
                                        self._click_safe(driver, sms_row)
                                    time.sleep(0.3)
                                    continue
                            except Exception:
                                pass

                        cont_btn = self._find_by_text_markers(
                            driver, "//button | //div[@role='button']", CONTINUE_LABELS + NEXT_LABELS
                        )
                        if cont_btn is not None:
                            self._click_safe(driver, cont_btn)
                            last_next_ts = time.time()
                            time.sleep(0.6)
                        continue

                    if "/confirmemail.php" in cur_u or any(m in body_l for m in confirm_markers):
                        self._emit_screen(driver, on_screen_update, device_index, number, "OTP Sent!", force=True)
                        if on_otp_sent is not None:
                            try:
                                on_otp_sent(number)
                            except Exception:
                                pass

                        resent = 0
                        if resend_count > 0:
                            resent, was_blocked = self._resend_confirmation_code(
                                driver,
                                resend_count,
                                stop_event,
                                block_markers,
                                resend_delay_sec=resend_delay_sec,
                                on_screen_update=on_screen_update,
                                device_index=device_index,
                                number=number,
                                on_log=on_log,
                            )
                            if was_blocked:
                                self.clear_browser_data(driver)
                                return ("BLOCKED", f"Blocked during resend ({resent}/{resend_count})", resent > 0, pw, "", "")

                        if otp_provider is not None:
                            otp_code = otp_provider(number)
                            if otp_code:
                                st, det, uid, ck = self.submit_confirmation_otp(driver, otp_code, stop_event, block_markers)
                                return (st, det, True, pw, uid, ck)
                            if wait_after_otp_sec > 0:
                                time.sleep(wait_after_otp_sec)
                        elif resend_count == 0 and wait_after_otp_sec > 0:
                            time.sleep(wait_after_otp_sec)
                        detail_msg = (
                            f"Signup SMS OTP Sent (Resent: {resent}/{resend_count} | Pass: {pw})"
                            if resend_count > 0
                            else f"Signup SMS OTP Sent (Pass: {pw})"
                        )
                        return ("FOUND", detail_msg, True, pw, "", "")

                    matched_block = "checkpoint" if "checkpoint" in cur_u else next((m for m in block_markers if m in body_l), "")
                    if matched_block:
                        self.clear_browser_data(driver)
                        return ("BLOCKED", f"Blocked: {matched_block}", False, pw, "", "")

                    if any(aa in body_l for aa in ALREADY_ACCOUNT_MARKERS):
                        return ("FOUND", "Account Already Exists", False, pw, "", "")

                    # Handle "Save your login info?" -> click "Not now" (any language)
                    if any(sl in body_l for sl in SAVE_LOGIN_MARKERS):
                        not_now_btn = self._find_by_text_markers(
                            driver, "//button | //div[@role='button']", NOT_NOW_LABELS
                        )
                        if not_now_btn is not None:
                            self._click_safe(driver, not_now_btn)
                            last_next_ts = time.time()
                            time.sleep(0.5)
                            continue

                    # Handle "You're setting your date of birth to ..." OK popup (any language)
                    if any(dp in body_l for dp in DOB_POPUP_MARKERS):
                        ok_btn = self._find_by_text_markers(
                            driver, "//button | //div[@role='button']", ("ok", "ок", "ঠিক আছে", "aceptar", "tamam", "موافق", "ठीक")
                        )
                        if ok_btn is not None:
                            self._click_safe(driver, ok_btn)
                            last_next_ts = time.time()
                            time.sleep(0.5)
                            continue

                    # Handle "How old are you?" single-input screen (25 - 45) (any language)
                    if any(ap in body_l for ap in AGE_PAGE_MARKERS):
                        age_el = self._find_first_visible(
                            driver,
                            [
                                (By.XPATH, "//input[@aria-label='Age' or @placeholder='Age' or @aria-label='Età' or @aria-label='Edad' or @aria-label='Âge']"),
                                (By.CSS_SELECTOR, "input:not([type='hidden']):not([type='radio']):not([type='checkbox']):not([type='submit'])"),
                            ],
                        )
                        if age_el is None:
                            time.sleep(0.2)
                            continue
                        if not (age_el.get_attribute("value") or "").strip():
                            self._human_type(age_el, age_val)
                            time.sleep(0.2)
                        if not (age_el.get_attribute("value") or "").strip():
                            continue
                        next_btn = self._find_by_text_markers(
                            driver, "//button | //div[@role='button']", NEXT_LABELS + CONTINUE_LABELS
                        )
                        if next_btn is not None:
                            self._click_safe(driver, next_btn)
                            last_next_ts = time.time()
                            time.sleep(0.5)
                            continue

                    # Handle Email-only screen ("Apa email Anda?" / "What's your email?") -> switch to mobile signup
                    if any(ep in body_l for ep in EMAIL_PAGE_MARKERS):
                        mob_switch_btn = self._find_by_text_markers(
                            driver, "//button | //div[@role='button'] | //a[@role='button']", SIGNUP_MOBILE_BTN_MARKERS
                        )
                        if mob_switch_btn is not None:
                            self._click_safe(driver, mob_switch_btn)
                            last_next_ts = time.time()
                            time.sleep(0.5)
                            continue

                    did_fill = False
                    visible_inputs = []
                    for el in driver.find_elements(
                        By.CSS_SELECTOR,
                        "input:not([type='hidden']):not([type='radio']):not([type='checkbox']):not([type='submit'])",
                    ):
                        try:
                            if el.is_displayed():
                                visible_inputs.append(el)
                        except StaleElementReferenceException:
                            continue

                    is_single_form = len(visible_inputs) >= 4
                    is_two_name_form = (
                        len(visible_inputs) == 2
                        and not any((vi.get_attribute("type") or "").lower() in ("password", "tel") for vi in visible_inputs)
                    )
                    field_specs: list[tuple[list[tuple[str, str]], int, str]] = [
                        (
                            [
                                (By.CSS_SELECTOR, "input[name='firstname']"),
                                (By.XPATH, "//input[@aria-label='First name' or @placeholder='First name' or @aria-label='Nome' or @placeholder='Nome' or @aria-label='Nombre' or @aria-label='Prénom' or @aria-label='Vorname']"),
                                (By.XPATH, "//*[normalize-space(text())='First name' or normalize-space(text())='Nome' or normalize-space(text())='Nombre' or normalize-space(text())='Prénom']/ancestor::div[count(.//input)=1][1]//input"),
                            ],
                            0,
                            first,
                        ),
                        (
                            [
                                (By.CSS_SELECTOR, "input[name='lastname']"),
                                (By.XPATH, "//input[@aria-label='Surname' or @placeholder='Surname' or @aria-label='Last name' or @placeholder='Last name' or @aria-label='Cognome' or @placeholder='Cognome' or @aria-label='Apellido' or @aria-label='Nom' or @aria-label='Nachname']"),
                                (By.XPATH, "//*[normalize-space(text())='Surname' or normalize-space(text())='Last name' or normalize-space(text())='Cognome' or normalize-space(text())='Apellido']/ancestor::div[count(.//input)=1][1]//input"),
                            ],
                            1,
                            last,
                        ),
                        (
                            [
                                (By.CSS_SELECTOR, "input[name='reg_email__']"),
                                (By.XPATH, "//input[contains(@aria-label, 'Mobile number') or contains(@placeholder, 'Mobile number') or contains(@aria-label, 'Numero di cellulare') or contains(@aria-label, 'Numero di telefono')]"),
                                (By.XPATH, "//*[contains(normalize-space(text()), 'Mobile number or email') or contains(normalize-space(text()), 'Mobile number') or contains(normalize-space(text()), 'Numero di cellulare')]/ancestor::div[count(.//input)=1][1]//input"),
                            ],
                            2,
                            formatted,
                        ),
                        (
                            [
                                (By.CSS_SELECTOR, "input[name='reg_passwd__']"),
                                (By.CSS_SELECTOR, "input[type='password']"),
                                (By.XPATH, "//input[@aria-label='Password' or @aria-label='New password' or @placeholder='Password']"),
                            ],
                            3,
                            pw,
                        ),
                    ]

                    # Handle red mobile number error ("recently used to verify", "try a different number", or red border / aria-invalid) -> swap in same browser
                    num_has_err = any(ne in body_l for ne in NUM_ERR_MARKERS)
                    if not num_has_err and (time.time() - last_num_retry_ts >= 1.5):
                        chk_el = self._find_first_visible(
                            driver,
                            [
                                (By.CSS_SELECTOR, "input[name='reg_email__']"),
                                (By.CSS_SELECTOR, "input[type='tel']"),
                                (By.CSS_SELECTOR, "input[autocomplete='tel']"),
                                (By.XPATH, "//input[contains(translate(@aria-label,'MOBILEPHONENUMER','mobilephonenumer'),'mobile') or contains(translate(@aria-label,'MOBILEPHONENUMER','mobilephonenumer'),'phone') or contains(translate(@aria-label,'MOBILEPHONENUMER','mobilephonenumer'),'num') or contains(@aria-label,'মোবাইল') or contains(@aria-label,'নম্বর')]"),
                            ],
                        )
                        if chk_el is None and is_single_form and len(visible_inputs) >= 3:
                            chk_el = visible_inputs[2]
                        if chk_el is not None:
                            try:
                                if (chk_el.get_attribute("aria-invalid") or "").lower() == "true":
                                    num_has_err = True
                                else:
                                    num_has_err = bool(driver.execute_script(
                                        """
                                        var el = arguments[0];
                                        var nodes = [el, el.parentElement, el.parentElement ? el.parentElement.parentElement : null];
                                        for (var i = 0; i < nodes.length; i++) {
                                            if (!nodes[i]) continue;
                                            var bc = getComputedStyle(nodes[i]).borderColor || '';
                                            var m = bc.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/);
                                            if (m && parseInt(m[1]) > 160 && parseInt(m[2]) < 100 && parseInt(m[3]) < 100) return true;
                                        }
                                        return false;
                                        """,
                                        chk_el,
                                    ))
                            except Exception:
                                pass

                    if num_has_err and (time.time() - last_num_retry_ts >= 1.5):
                        last_num_retry_ts = time.time()
                        if next_number_provider is not None:
                            new_num = next_number_provider(number, "Number recently used / invalid")
                            if not new_num:
                                return ("UNKNOWN", "Number recently used (queue empty)", False, pw, "", "")
                            number = new_num
                            formatted, _ = detect_geo_locale_from_number(number)
                            mob_el = self._find_first_visible(
                                driver,
                                [
                                    (By.CSS_SELECTOR, "input[name='reg_email__']"),
                                    (By.CSS_SELECTOR, "input[type='tel']"),
                                    (By.CSS_SELECTOR, "input[autocomplete='tel']"),
                                    (By.XPATH, "//input[contains(translate(@aria-label,'MOBILEPHONENUMER','mobilephonenumer'),'mobile') or contains(translate(@aria-label,'MOBILEPHONENUMER','mobilephonenumer'),'phone') or contains(translate(@aria-label,'MOBILEPHONENUMER','mobilephonenumer'),'num') or contains(@aria-label,'মোবাইল') or contains(@aria-label,'নম্বর')]"),
                                ],
                            )
                            if mob_el is None and is_single_form and len(visible_inputs) >= 3:
                                mob_el = visible_inputs[2]
                            if mob_el is not None:
                                self._human_type(mob_el, formatted)
                                last_activity_ts = time.time()
                                time.sleep(0.25)
                                next_btn = self._find_by_text_markers(
                                    driver, "//button | //div[@role='button']", NEXT_LABELS + CONTINUE_LABELS
                                )
                                if next_btn is not None:
                                    self._click_safe(driver, next_btn)
                                    last_next_ts = time.time()
                                    time.sleep(0.5)
                                    continue

                    # Handle red name validation error -> pick new longer name & re-fill both boxes
                    force_refill_names = False
                    if any(nm in body_l for nm in NAME_ERR_MARKERS) and (time.time() - last_name_retry_ts >= 1.5):
                        first = random.choice([n for n in FIRST_NAMES if n != first] or FIRST_NAMES)
                        last = random.choice([n for n in LAST_NAMES if n != last] or LAST_NAMES)
                        last_name_retry_ts = time.time()
                        force_refill_names = True

                    for locators, fallback_idx, val in field_specs:
                        el = self._find_first_visible(driver, locators)
                        if el is None and (is_single_form or (is_two_name_form and fallback_idx in (0, 1))) and fallback_idx < len(visible_inputs):
                            el = visible_inputs[fallback_idx]
                        is_name_field = fallback_idx in (0, 1)
                        if el is not None and (
                            (force_refill_names and is_name_field)
                            or not (el.get_attribute("value") or "").strip()
                        ):
                            self._human_type(el, val)
                            did_fill = True
                            time.sleep(0.1)

                    # Multi-step single-input fallback by page text or input type (any language)
                    if not is_single_form and not did_fill and len(visible_inputs) == 1:
                        only_el = visible_inputs[0]
                        if not (only_el.get_attribute("value") or "").strip():
                            itype = (only_el.get_attribute("type") or "").lower()
                            if itype == "password" or "password" in body_l or "passwort" in body_l or "mot de passe" in body_l or "contraseña" in body_l:
                                self._human_type(only_el, pw)
                                did_fill = True
                            elif ("confirm" not in cur_u) and (itype == "tel" or any(kw in body_l for kw in ("mobile number", "phone number", "numero di cellulare", "numero di telefono", "número de teléfono", "número de telemóvel", "numéro de téléphone", "handynummer", "telefon numarası", "মোবাইল নম্বর", "ফোন নম্বর"))):
                                self._human_type(only_el, formatted)
                                did_fill = True
                            elif any(kw in body_l for kw in ("dd/mm/aaaa", "dd/mm/yyyy", "gg/aa/yyyy", "data de nascimento", "doğum günü", "doğum tarihin", "date of birth", "fecha de nacimiento", "date de naissance", "geburtsdatum")):
                                self._human_type(only_el, f"{int(b_day):02d}/{b_month_idx:02d}/{b_year}")
                                did_fill = True
                                dob_done = True

                    # Date of birth: try native <select> first, then custom dropdowns (1995-2005)
                    if not dob_done:
                        native_selects = [s for s in driver.find_elements(By.TAG_NAME, "select") if s.is_displayed()]
                        if native_selects:
                            try:
                                for sel_el in native_selects:
                                    nm = (sel_el.get_attribute("name") or sel_el.get_attribute("id") or "").lower()
                                    s = Select(sel_el)
                                    if "month" in nm:
                                        s.select_by_value(b_month_str)
                                    elif "day" in nm:
                                        s.select_by_value(b_day)
                                    elif "year" in nm:
                                        s.select_by_value(b_year)
                                dob_done = True
                            except Exception:
                                pass
                        else:
                            combos = [c for c in driver.find_elements(By.XPATH, "//*[@role='combobox']") if c.is_displayed()]
                            d_ok = self._select_custom_dropdown(
                                driver,
                                [
                                    (By.XPATH, "//*[@role='combobox' and (contains(@aria-label, 'Day') or contains(@aria-label, 'Giorno') or .//*[normalize-space(text())='Day' or normalize-space(text())='Giorno'])]"),
                                    (By.XPATH, "//*[normalize-space(text())='Day' or normalize-space(text())='Giorno']/ancestor::*[@role='button' or @role='combobox' or self::div][1]"),
                                ],
                                [b_day],
                            )
                            if not d_ok and len(combos) >= 3:
                                self._click_safe(driver, combos[0])
                                time.sleep(0.3)
                                opt = self._find_by_text_markers(driver, "//*[@role='option'] | //*[@role='menuitem']", (b_day,))
                                if opt is not None:
                                    self._click_safe(driver, opt)
                                    d_ok = True

                            m_ok = self._select_custom_dropdown(
                                driver,
                                [
                                    (By.XPATH, "//*[@role='combobox' and (contains(@aria-label, 'Month') or contains(@aria-label, 'Mese') or .//*[normalize-space(text())='Month' or normalize-space(text())='Mese'])]"),
                                    (By.XPATH, "//*[normalize-space(text())='Month' or normalize-space(text())='Mese']/ancestor::*[@role='button' or @role='combobox' or self::div][1]"),
                                ],
                                [b_month_name, b_month_name[:3], b_month_str],
                            )
                            if not m_ok and len(combos) >= 3:
                                opts_m = [o for o in driver.find_elements(By.XPATH, "//*[@role='option'] | //*[@role='menuitem']") if o.is_displayed()]
                                if not opts_m:
                                    self._click_safe(driver, combos[1])
                                    time.sleep(0.35)
                                    opts_m = [o for o in driver.find_elements(By.XPATH, "//*[@role='option'] | //*[@role='menuitem']") if o.is_displayed()]
                                if len(opts_m) >= b_month_idx:
                                    self._click_safe(driver, opts_m[b_month_idx - 1])
                                    m_ok = True

                            y_ok = self._select_custom_dropdown(
                                driver,
                                [
                                    (By.XPATH, "//*[@role='combobox' and (contains(@aria-label, 'Year') or contains(@aria-label, 'Anno') or .//*[normalize-space(text())='Year' or normalize-space(text())='Anno'])]"),
                                    (By.XPATH, "//*[normalize-space(text())='Year' or normalize-space(text())='Anno']/ancestor::*[@role='button' or @role='combobox' or self::div][1]"),
                                ],
                                [b_year],
                            )
                            if not y_ok and len(combos) >= 3:
                                self._click_safe(driver, combos[2])
                                time.sleep(0.3)
                                opt_y = self._find_by_text_markers(driver, "//*[@role='option'] | //*[@role='menuitem']", (b_year,))
                                if opt_y is not None:
                                    self._click_safe(driver, opt_y)
                                    y_ok = True

                            if d_ok or m_ok or y_ok:
                                dob_done = True
                                did_fill = True

                    # Gender: try custom dropdown, positional combobox, multi-language radio/row, then native radio
                    if not gender_done:
                        gender_targets = list(GENDER_MALE_MARKERS if gender_choice == "Male" else GENDER_FEMALE_MARKERS)
                        g_ok = self._select_custom_dropdown(
                            driver,
                            [
                                (By.XPATH, "//*[@role='combobox' and (contains(@aria-label, 'gender') or contains(@aria-label, 'Gender') or contains(@aria-label, 'Sesso') or contains(@aria-label, 'Genere') or .//*[contains(normalize-space(text()), 'Select your gender') or contains(normalize-space(text()), 'Seleziona il tuo genere')])]"),
                                (By.XPATH, "//*[contains(normalize-space(text()), 'Select your gender') or contains(normalize-space(text()), 'Seleziona il tuo genere')]/ancestor::*[@role='button' or @role='combobox' or self::div][1]"),
                            ],
                            gender_targets,
                        )
                        if not g_ok:
                            combos = [c for c in driver.find_elements(By.XPATH, "//*[@role='combobox']") if c.is_displayed()]
                            if len(combos) >= 4:
                                self._click_safe(driver, combos[3])
                                time.sleep(0.3)
                                opts_g = [o for o in driver.find_elements(By.XPATH, "//*[@role='option'] | //*[@role='menuitem']") if o.is_displayed()]
                                if opts_g:
                                    self._click_safe(driver, random.choice(opts_g[:2]))
                                    g_ok = True
                        if g_ok:
                            gender_done = True
                            did_fill = True
                        else:
                            g_opt = self._find_by_text_markers(
                                driver, "//*[@role='radio'] | //label", gender_targets
                            )
                            if g_opt is not None:
                                self._click_safe(driver, g_opt)
                                gender_done = True
                                did_fill = True
                                time.sleep(0.25)
                            if not gender_done:
                                try:
                                    radios = [
                                        r
                                        for r in driver.find_elements(By.CSS_SELECTOR, "input[type='radio'], [role='radio']")
                                        if r.is_displayed()
                                    ]
                                    if radios and not any(r.is_selected() for r in radios):
                                        self._click_safe(driver, random.choice(radios[:2]))
                                        gender_done = True
                                        did_fill = True
                                except Exception:
                                    pass

                    on_agree_page = any(ag in body_l for ag in AGREE_PAGE_MARKERS)
                    agree_has_text = False
                    if on_agree_page:
                        try:
                            driver.execute_script("window.scrollBy(0, 140);")
                        except Exception:
                            pass
                        for b_chk in driver.find_elements(By.XPATH, "//button | //div[@role='button']"):
                            try:
                                if b_chk.is_displayed() and any(
                                    ag_btn in self._norm_text(b_chk.text or "")
                                    for ag_btn in ("i agree", "accetto", "acepto", "j'accepte", "ich stimme zu", "concordo", "kabul ediyorum", "saya setuju", "أوافق", "আমি সম্মত")
                                ):
                                    agree_has_text = True
                                    break
                            except StaleElementReferenceException:
                                continue
                    is_waiting_agree = on_agree_page and (
                        (last_agree_ts > 0.0 and time.time() - last_agree_ts < 12.0)
                        or (not agree_has_text and (last_agree_ts > 0.0 and time.time() - last_agree_ts < 120.0))
                    )
                    if is_waiting_agree:
                        last_activity_ts = time.time()
                    if ("confirmemail" not in cur_u) and (not is_waiting_agree) and (time.time() - last_next_ts >= 0.8 or did_fill):
                        for btn in driver.find_elements(
                            By.XPATH,
                            "//button[@name='websubmit'] | //button | //div[@role='button'] | //input[@type='submit']",
                        ):
                            try:
                                if not btn.is_displayed():
                                    continue
                                lbl = self._norm_text(btn.text or btn.get_attribute("value") or btn.get_attribute("aria-label") or "")
                                is_websubmit = (btn.get_attribute("name") or "").lower() == "websubmit"
                                if (
                                    (is_websubmit or any(k in lbl for k in ACTION_BTN_MARKERS))
                                    and not any(ex in lbl for ex in EXCLUDE_BTN_MARKERS)
                                ):
                                    self._click_safe(driver, btn)
                                    last_next_ts = time.time()
                                    if any(ag_b in lbl for ag_b in ("i agree", "accetto", "acepto", "j'accepte", "j’accepte", "ich stimme zu", "concordo", "kabul ediyorum", "saya setuju", "أوافق", "আমি সম্মত")):
                                        last_agree_ts = time.time()
                                    last_activity_ts = time.time()
                                    time.sleep(0.35)
                                    self._emit_screen(driver, on_screen_update, device_index, number, "Submitted Form...")
                                    break
                            except StaleElementReferenceException:
                                continue

                    time.sleep(0.05)
                except StaleElementReferenceException:
                    time.sleep(0.03)
                    continue

            if stop_event.is_set():
                return ("STOPPED", "Stopped by user", False, pw, "", "")
            return ("UNKNOWN", "Did not reach SMS confirmation", False, pw, "", "")
        except WebDriverException as exc:
            if stop_event.is_set():
                return ("STOPPED", "Stopped by user", False, pw, "", "")
            msg = str(exc).splitlines()[0][:70] if str(exc) else "WebDriver error"
            return ("ERROR", msg, False, pw, "", "")
