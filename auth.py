"""
auth.py — Xavfsizlik moduli:
- Parollarni PBKDF2-HMAC-SHA256 bilan xavfsiz xeshlash
- 1C parollarini shifrlash (cryptography.fernet.Fernet + sof Python HMAC fallback)
- Brauzer yangilanganda (F5) chiqib ketmaslik uchun imzolangan sessiya tokenlari
"""
import base64
import hashlib
import hmac
import os
import secrets
import time

import streamlit as st

try:
    from cryptography.fernet import Fernet, InvalidToken
    FERNET_AVAILABLE = True
except ImportError:
    Fernet = None
    InvalidToken = Exception
    FERNET_AVAILABLE = False

_FALLBACK_KEY_FILE = ".biznes_secret.key"


# =========================================================
# 1. PAROL XESHLASH (PBKDF2-HMAC-SHA256)
# =========================================================
def hash_password(password: str, salt: str = None) -> str:
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_hex = stored_hash.split("$", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


# =========================================================
# 2. ILOVA MAXFIY KALITI (SECRETS / ENV / LOKAL FAYL)
# =========================================================
def _get_master_secret_bytes() -> bytes:
    """
    Barqaror 32 baytlik maxfiy kalit hosil qiladi.
    Ustuvorlik: st.secrets["APP_SECRET_KEY"] -> st.secrets["DATABASE_URL"] -> env -> lokal fayl.
    """
    raw = ""
    try:
        if hasattr(st, "secrets"):
            for k in ("APP_SECRET_KEY", "SECRET_KEY", "DATABASE_URL"):
                if k in st.secrets and str(st.secrets[k]).strip():
                    raw = str(st.secrets[k]).strip()
                    break
            if not raw and "supabase" in st.secrets and "DATABASE_URL" in st.secrets["supabase"]:
                raw = str(st.secrets["supabase"]["DATABASE_URL"]).strip()
    except Exception:
        pass

    if not raw:
        raw = (
            os.environ.get("APP_SECRET_KEY", "").strip()
            or os.environ.get("DATABASE_URL", "").strip()
        )

    if not raw:
        try:
            if os.path.exists(_FALLBACK_KEY_FILE):
                with open(_FALLBACK_KEY_FILE, "r", encoding="utf-8") as f:
                    raw = f.read().strip()
            if not raw:
                raw = secrets.token_hex(32)
                with open(_FALLBACK_KEY_FILE, "w", encoding="utf-8") as f:
                    f.write(raw)
        except Exception:
            raw = "biznes-yordamchi-local-fallback-key-2026"

    return hashlib.sha256(f"biznes_yordamchi_v2::{raw}".encode("utf-8")).digest()


def _fernet_instance():
    if not FERNET_AVAILABLE:
        return None
    key_b64 = base64.urlsafe_b64encode(_get_master_secret_bytes())
    return Fernet(key_b64)


# =========================================================
# 3. 1C PAROLINI SHIFRLASH VA OCHISH (FERNET + FALLBACK)
# =========================================================
def _xor_keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(key + nonce + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_secret(plaintext: str) -> str:
    """Matnni (masalan, 1C parolini) xavfsiz shifrlaydi."""
    if not plaintext:
        return ""
    s = str(plaintext)
    if s.startswith(("fernet:", "hmac256:")):
        return s

    f = _fernet_instance()
    if f is not None:
        tok = f.encrypt(s.encode("utf-8")).decode("ascii")
        return f"fernet:{tok}"

    # Sof Python autentifikatsiyalangan shifrlash (cryptography o'rnatilmagan muhit uchun)
    key = _get_master_secret_bytes()
    nonce = secrets.token_bytes(16)
    data = s.encode("utf-8")
    stream = _xor_keystream(key, nonce, len(data))
    ct = bytes(a ^ b for a, b in zip(data, stream))
    mac = hmac.new(key, nonce + ct, hashlib.sha256).digest()
    payload = base64.urlsafe_b64encode(nonce + mac + ct).decode("ascii")
    return f"hmac256:{payload}"


def decrypt_secret(stored: str) -> str:
    """Shifrlangan parolni ochadi; eski ochiq matnli yozuvlar bilan ham xatosiz ishlaydi."""
    if not stored:
        return ""
    s = str(stored)

    if s.startswith("fernet:"):
        tok = s[len("fernet:"):]
        f = _fernet_instance()
        if f is None:
            return ""
        try:
            return f.decrypt(tok.encode("ascii")).decode("utf-8")
        except Exception:
            return ""

    if s.startswith("hmac256:"):
        try:
            raw = base64.urlsafe_b64decode(s[len("hmac256:"):].encode("ascii"))
            if len(raw) < 48:
                return ""
            nonce, mac, ct = raw[:16], raw[16:48], raw[48:]
            key = _get_master_secret_bytes()
            expected = hmac.new(key, nonce + ct, hashlib.sha256).digest()
            if not hmac.compare_digest(mac, expected):
                return ""
            stream = _xor_keystream(key, nonce, len(ct))
            pt = bytes(a ^ b for a, b in zip(ct, stream))
            return pt.decode("utf-8")
        except Exception:
            return ""

    # Eski versiyada ochiq saqlangan parol (keyingi saqlashda avtomatik shifrlanadi)
    return s


# =========================================================
# 4. SESSIYA TOKENI (F5 BOSILGANDA CHIQIB KETMASLIK UCHUN)
# =========================================================
def create_session_token(user_id: int, is_guest: bool = False) -> str:
    ttl_sec = 12 * 3600 if is_guest else 7 * 24 * 3600
    exp = int(time.time()) + ttl_sec
    payload = f"{int(user_id)}.{exp}.{1 if is_guest else 0}"
    sig = hmac.new(_get_master_secret_bytes(), payload.encode("ascii"), hashlib.sha256).hexdigest()[:32]
    return f"{payload}.{sig}"


def verify_session_token(token: str):
    """Token to'g'ri va muddati o'tmagan bo'lsa (user_id, is_guest) qaytaradi, aks holda None."""
    if not token or not isinstance(token, str):
        return None
    parts = token.strip().split(".")
    if len(parts) != 4:
        return None
    uid_s, exp_s, guest_s, sig = parts
    payload = f"{uid_s}.{exp_s}.{guest_s}"
    expected = hmac.new(_get_master_secret_bytes(), payload.encode("ascii"), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        uid = int(uid_s)
        exp = int(exp_s)
        is_guest = int(guest_s)
    except ValueError:
        return None
    if exp < int(time.time()):
        return None
    return uid, is_guest


def persist_session_in_url(user: dict):
    """Foydalanuvchi kirganda imzolangan tokenni URL query parametriga saqlaydi."""
    try:
        tok = create_session_token(int(user["id"]), bool(user.get("is_guest", 0)))
        if hasattr(st, "query_params"):
            st.query_params["s"] = tok
    except Exception:
        pass


def clear_session_in_url():
    """Chiqishda URL dagi sessiya tokenini tozalaydi."""
    try:
        if hasattr(st, "query_params") and "s" in st.query_params:
            del st.query_params["s"]
    except Exception:
        pass


def read_session_token_from_url() -> str:
    try:
        if hasattr(st, "query_params"):
            val = st.query_params.get("s", "")
            if isinstance(val, list):
                return str(val[0]) if val else ""
            return str(val or "")
    except Exception:
        return ""
    return ""
