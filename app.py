import hashlib
import hmac
import io
import os
import re
import secrets
import sqlite3
import base64
import json
import ssl
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from urllib.parse import quote, unquote, urlparse

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

try:
    from fpdf import FPDF
    FPDF_AVAILABLE = True
except ImportError:
    FPDF_AVAILABLE = False

try:
    import pg8000.dbapi as pg_dbapi
    PG_DRIVER = "pg8000"
except ImportError:
    pg_dbapi = None
    PG_DRIVER = None

# =========================================================
# 1. SAHIFA SOZLAMALARI VA ZAMONAVIY SODDA DIZAYN (CSS)
# =========================================================
st.set_page_config(
    page_title="Biznes Yordamchi — Moliyaviy Tahlil",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    /* Umumiy fon va shrift */
    .stApp {
        background-color: #F6F8FB;
        color: #1E293B;
    }
    .block-container {
        padding-top: 1.4rem;
        padding-bottom: 2.5rem;
        max-width: 1280px;
    }
    /* Yon menyu (Sidebar) */
    section[data-testid="stSidebar"] {
        background-color: #FFFFFF;
        border-right: 1px solid #E2E8F0;
    }
    section[data-testid="stSidebar"] .stRadio > div {
        gap: 6px;
    }
    section[data-testid="stSidebar"] .stRadio label {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 10px 14px !important;
        transition: all 0.15s ease;
        cursor: pointer;
        font-weight: 500;
    }
    section[data-testid="stSidebar"] .stRadio label:hover {
        background-color: #EFF6FF;
        border-color: #93C5FD;
    }
    /* Kirish sahifasi sarlavhasi */
    .auth-hero {
        background: linear-gradient(135deg, #1E3A8A 0%, #2563EB 100%);
        color: #FFFFFF;
        padding: 28px 30px;
        border-radius: 18px;
        margin-bottom: 20px;
        text-align: center;
        box-shadow: 0 6px 20px rgba(30, 58, 138, 0.18);
    }
    .auth-hero h1 {
        font-size: 1.85rem;
        font-weight: 800;
        margin: 0 0 8px 0;
        color: #FFFFFF;
    }
    .auth-hero p {
        font-size: 0.98rem;
        margin: 0;
        color: #E0E7FF;
    }
    /* Foydalanuvchi profili kartasi (Sidebar) */
    .user-badge {
        background: #EFF6FF;
        border: 1px solid #BFDBFE;
        border-radius: 12px;
        padding: 12px 14px;
        margin-bottom: 10px;
    }
    .user-badge-name {
        font-size: 0.96rem;
        font-weight: 700;
        color: #1E3A8A;
        margin: 0;
    }
    .user-badge-sub {
        font-size: 0.80rem;
        color: #475569;
        margin: 2px 0 0 0;
    }
    .db-pill {
        font-size: 0.78rem;
        font-weight: 600;
        border-radius: 8px;
        padding: 6px 10px;
        margin-bottom: 10px;
        text-align: center;
    }
    .db-cloud {
        background: #F0FDF4;
        color: #15803D;
        border: 1px solid #BBF7D0;
    }
    .db-local {
        background: #F8FAFC;
        color: #475569;
        border: 1px solid #E2E8F0;
    }
    /* Yuqori sarlavha kartasi */
    .hero-card {
        background: linear-gradient(135deg, #1E3A8A 0%, #2563EB 100%);
        color: #FFFFFF;
        padding: 22px 26px;
        border-radius: 16px;
        margin-bottom: 18px;
        box-shadow: 0 4px 14px rgba(30, 58, 138, 0.14);
    }
    .hero-title {
        font-size: 1.55rem;
        font-weight: 700;
        margin: 0 0 6px 0;
        color: #FFFFFF;
    }
    .hero-sub {
        font-size: 0.96rem;
        opacity: 0.92;
        margin: 0;
        color: #E0E7FF;
    }
    /* Metrika kartalari */
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        padding: 18px 20px;
        box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
        height: 100%;
    }
    .kpi-label {
        font-size: 0.85rem;
        color: #64748B;
        font-weight: 600;
        margin-bottom: 6px;
    }
    .kpi-value {
        font-size: 1.45rem;
        font-weight: 700;
        color: #0F172A;
        margin-bottom: 4px;
    }
    .kpi-note {
        font-size: 0.82rem;
        font-weight: 500;
    }
    .kpi-good { color: #15803D; }
    .kpi-warn { color: #B45309; }
    .kpi-bad  { color: #B91C1C; }
    .kpi-muted { color: #64748B; }

    /* Muammo va tavsiya kartalari */
    .issue-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-left: 5px solid #2563EB;
        border-radius: 12px;
        padding: 16px 18px;
        margin-bottom: 12px;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }
    .issue-high { border-left-color: #DC2626; }
    .issue-mid  { border-left-color: #D97706; }
    .issue-low  { border-left-color: #16A34A; }

    /* Oddiy yordamchi banner */
    .hint-box {
        background: #EFF6FF;
        border: 1px solid #BFDBFE;
        border-radius: 12px;
        padding: 14px 18px;
        color: #1E3A8A;
        margin-bottom: 14px;
        font-size: 0.93rem;
    }
    /* Streamlit standart elementlarini chiroyliroq qilish */
    div[data-testid="stMetric"] {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        padding: 14px 16px;
        border-radius: 12px;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.03);
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        background-color: transparent;
    }
    .stTabs [data-baseweb="tab"] {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 8px 16px;
        font-weight: 600;
        color: #334155;
    }
    .stTabs [aria-selected="true"] {
        background-color: #1E3A8A !important;
        color: #FFFFFF !important;
        border-color: #1E3A8A !important;
    }
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# =========================================================
# 2. MA'LUMOTLAR BAZASI (SUPABASE POSTGRESQL + SQLITE ZAXIRA)
# =========================================================
DB_PATH = "biznes_yordamchi.db"

SOHALAR = {
    "Savdo (Do'kon / Ulgurji)": {"min_marja": 12.0, "max_ombor_kun": 45, "max_qarz_kun": 25},
    "Ishlab chiqarish": {"min_marja": 15.0, "max_ombor_kun": 60, "max_qarz_kun": 35},
    "Xizmat ko'rsatish": {"min_marja": 22.0, "max_ombor_kun": 15, "max_qarz_kun": 20},
    "Umumiy ovqatlanish (Kafe / Restoran)": {"min_marja": 18.0, "max_ombor_kun": 10, "max_qarz_kun": 10},
    "Qurilish va ta'mirlash": {"min_marja": 14.0, "max_ombor_kun": 50, "max_qarz_kun": 40},
}

DEFAULT_PROFILE = {
    "davr_kun": 30,
    "jami_mijozlar": 120,
    "yangi_mijozlar": 25,
    "qayta_mijozlar": 55,
    "reklama_xarajati": 6_000_000.0,
    "mijoz_davomiyligi_oy": 8.0,
    "top3_mijoz_ulushi": 35.0,
    "xodimlar_soni": 10,
    "oylik_fondi": 40_000_000.0,
    "ketgan_xodimlar": 1,
    "reja_bajarilishi": 80.0,
    "brak_qaytarilish": 3.0,
    "bajarilish_vaqti_kun": 2.0,
    "quvvat_bandligi": 75.0,
    "asosiy_yetkazuvchi_ulushi": 40.0,
}

# Baza holati (Supabase ulanganmi yoki lokal SQLite ishlayaptimi)
_DB_RUNTIME = {
    "backend": "sqlite",   # "postgres" yoki "sqlite"
    "pg_url": None,
    "error": None,
    "initialized": False,
}


def _read_database_url() -> str:
    """Streamlit Secrets yoki muhit o'zgaruvchisidan DATABASE_URL ni o'qiydi."""
    url = ""
    try:
        if hasattr(st, "secrets"):
            if "DATABASE_URL" in st.secrets:
                url = str(st.secrets["DATABASE_URL"]).strip()
            elif "supabase" in st.secrets and "DATABASE_URL" in st.secrets["supabase"]:
                url = str(st.secrets["supabase"]["DATABASE_URL"]).strip()
    except Exception:
        pass
    if not url:
        url = os.environ.get("DATABASE_URL", "").strip()
    return url


def _parse_pg_params(db_url: str) -> dict:
    """PostgreSQL ulanish havolasini pg8000 parametrlariga ajratadi."""
    normalized = db_url.replace("postgres://", "postgresql://", 1)
    parsed = urlparse(normalized)
    if not parsed.hostname or not parsed.username:
        raise ValueError("DATABASE_URL formati noto'g'ri.")
    if "[YOUR-PASSWORD]" in db_url:
        raise ValueError("DATABASE_URL ichidagi [YOUR-PASSWORD] o'rniga o'z parolingizni yozing.")
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE
    return {
        "user": unquote(parsed.username),
        "password": unquote(parsed.password or ""),
        "host": parsed.hostname,
        "port": int(parsed.port or 5432),
        "database": (parsed.path or "/postgres").lstrip("/") or "postgres",
        "ssl_context": ssl_ctx,
        "timeout": 10,
    }


def _open_pg_conn(db_url: str):
    if pg_dbapi is None:
        raise RuntimeError("pg8000 kutubxonasi o'rnatilmagan (requirements.txt ga 'pg8000' qo'shing).")
    params = _parse_pg_params(db_url)
    return pg_dbapi.connect(**params)


def _is_postgres() -> bool:
    return _DB_RUNTIME["backend"] == "postgres"


def _sql(query: str) -> str:
    """SQLite '?' belgilarini PostgreSQL uchun '%s' ga o'giradi."""
    return query.replace("?", "%s") if _is_postgres() else query


def _is_unique_violation(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.IntegrityError):
        return True
    msg = str(exc).lower()
    return any(k in msg for k in ("23505", "unique", "duplicate key"))


def get_conn():
    if _is_postgres():
        return _open_pg_conn(_DB_RUNTIME["pg_url"])
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _fetch_all_dicts(cur) -> list:
    rows = cur.fetchall()
    if not rows:
        return []
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in rows]


def _fetch_one_dict(cur):
    row = cur.fetchone()
    if row is None:
        return None
    cols = [d[0] for d in cur.description]
    return dict(zip(cols, row))


def _fetch_df(cur) -> pd.DataFrame:
    rows = cur.fetchall()
    cols = [d[0] for d in cur.description] if cur.description else []
    return pd.DataFrame(rows, columns=cols)


def _insert_and_get_id(conn, query: str, params: tuple) -> int:
    cur = conn.cursor()
    if _is_postgres():
        cur.execute(_sql(query) + " RETURNING id", params)
        new_id = cur.fetchone()[0]
    else:
        cur.execute(query, params)
        new_id = cur.lastrowid
    return int(new_id)


def hash_password(password: str, salt: str = None) -> str:
    """Parolni xavfsiz PBKDF2-HMAC-SHA256 usulida shifrlash."""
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


def _create_pg_tables(conn):
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_guest INTEGER NOT NULL DEFAULT 0,
            created_at TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS companies (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL DEFAULT 0,
            name TEXT NOT NULL,
            sector TEXT NOT NULL,
            currency TEXT NOT NULL DEFAULT 'so''m',
            cash_balance DOUBLE PRECISION NOT NULL DEFAULT 0,
            created_at TEXT,
            UNIQUE(user_id, name)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id SERIAL PRIMARY KEY,
            company_id INTEGER NOT NULL,
            tx_date TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Umumiy',
            item_name TEXT NOT NULL,
            qty DOUBLE PRECISION NOT NULL DEFAULT 1,
            revenue DOUBLE PRECISION NOT NULL DEFAULT 0,
            cogs DOUBLE PRECISION NOT NULL DEFAULT 0,
            opex DOUBLE PRECISION NOT NULL DEFAULT 0
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS debts (
            id SERIAL PRIMARY KEY,
            company_id INTEGER NOT NULL,
            counterparty TEXT NOT NULL,
            debt_type TEXT NOT NULL,
            amount DOUBLE PRECISION NOT NULL DEFAULT 0,
            due_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Faol'
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS inventory (
            id SERIAL PRIMARY KEY,
            company_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Umumiy',
            qty DOUBLE PRECISION NOT NULL DEFAULT 0,
            unit_cost DOUBLE PRECISION NOT NULL DEFAULT 0,
            last_sale_date TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS company_profile (
            company_id INTEGER PRIMARY KEY,
            davr_kun INTEGER DEFAULT 30,
            jami_mijozlar INTEGER DEFAULT 120,
            yangi_mijozlar INTEGER DEFAULT 25,
            qayta_mijozlar INTEGER DEFAULT 55,
            reklama_xarajati DOUBLE PRECISION DEFAULT 6000000,
            mijoz_davomiyligi_oy DOUBLE PRECISION DEFAULT 8,
            top3_mijoz_ulushi DOUBLE PRECISION DEFAULT 35,
            xodimlar_soni INTEGER DEFAULT 10,
            oylik_fondi DOUBLE PRECISION DEFAULT 40000000,
            ketgan_xodimlar INTEGER DEFAULT 1,
            reja_bajarilishi DOUBLE PRECISION DEFAULT 80,
            brak_qaytarilish DOUBLE PRECISION DEFAULT 3,
            bajarilish_vaqti_kun DOUBLE PRECISION DEFAULT 2,
            quvvat_bandligi DOUBLE PRECISION DEFAULT 75,
            asosiy_yetkazuvchi_ulushi DOUBLE PRECISION DEFAULT 40
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS onec_settings (
            company_id INTEGER PRIMARY KEY,
            config_type TEXT DEFAULT '1C:Buxgalteriya 8.3 / 1UZ',
            odata_url TEXT DEFAULT '',
            odata_user TEXT DEFAULT '',
            odata_pass TEXT DEFAULT '',
            sales_entity TEXT DEFAULT 'Document_РеализацияТоваровУслуг',
            inv_entity TEXT DEFAULT 'AccumulationRegister_ТоварыНаСкладах_Balance',
            debts_entity TEXT DEFAULT 'AccumulationRegister_РасчетыСПокупателями_Balance',
            last_sync_at TEXT DEFAULT '',
            last_sync_status TEXT DEFAULT ''
        )
        """
    )
    conn.commit()


def _create_sqlite_tables(conn):
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_guest INTEGER NOT NULL DEFAULT 0,
            created_at TEXT
        )
        """
    )
    existing_tbl = cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='companies'"
    ).fetchone()

    if existing_tbl is None:
        cur.execute(
            """
            CREATE TABLE companies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL DEFAULT 0,
                name TEXT NOT NULL,
                sector TEXT NOT NULL,
                currency TEXT NOT NULL DEFAULT 'so''m',
                cash_balance REAL NOT NULL DEFAULT 0,
                created_at TEXT,
                UNIQUE(user_id, name)
            )
            """
        )
    else:
        cols = [r[1] for r in cur.execute("PRAGMA table_info(companies)").fetchall()]
        if "user_id" not in cols:
            cur.execute("ALTER TABLE companies RENAME TO companies_legacy")
            cur.execute(
                """
                CREATE TABLE companies (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    name TEXT NOT NULL,
                    sector TEXT NOT NULL,
                    currency TEXT NOT NULL DEFAULT 'so''m',
                    cash_balance REAL NOT NULL DEFAULT 0,
                    created_at TEXT,
                    UNIQUE(user_id, name)
                )
                """
            )
            cur.execute(
                """
                INSERT INTO companies (id, user_id, name, sector, currency, cash_balance, created_at)
                SELECT id, 0, name, sector, currency, cash_balance, created_at FROM companies_legacy
                """
            )
            cur.execute("DROP TABLE companies_legacy")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            tx_date TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Umumiy',
            item_name TEXT NOT NULL,
            qty REAL NOT NULL DEFAULT 1,
            revenue REAL NOT NULL DEFAULT 0,
            cogs REAL NOT NULL DEFAULT 0,
            opex REAL NOT NULL DEFAULT 0
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS debts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            counterparty TEXT NOT NULL,
            debt_type TEXT NOT NULL,
            amount REAL NOT NULL DEFAULT 0,
            due_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Faol'
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Umumiy',
            qty REAL NOT NULL DEFAULT 0,
            unit_cost REAL NOT NULL DEFAULT 0,
            last_sale_date TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS company_profile (
            company_id INTEGER PRIMARY KEY,
            davr_kun INTEGER DEFAULT 30,
            jami_mijozlar INTEGER DEFAULT 120,
            yangi_mijozlar INTEGER DEFAULT 25,
            qayta_mijozlar INTEGER DEFAULT 55,
            reklama_xarajati REAL DEFAULT 6000000,
            mijoz_davomiyligi_oy REAL DEFAULT 8,
            top3_mijoz_ulushi REAL DEFAULT 35,
            xodimlar_soni INTEGER DEFAULT 10,
            oylik_fondi REAL DEFAULT 40000000,
            ketgan_xodimlar INTEGER DEFAULT 1,
            reja_bajarilishi REAL DEFAULT 80,
            brak_qaytarilish REAL DEFAULT 3,
            bajarilish_vaqti_kun REAL DEFAULT 2,
            quvvat_bandligi REAL DEFAULT 75,
            asosiy_yetkazuvchi_ulushi REAL DEFAULT 40
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS onec_settings (
            company_id INTEGER PRIMARY KEY,
            config_type TEXT DEFAULT '1C:Buxgalteriya 8.3 / 1UZ',
            odata_url TEXT DEFAULT '',
            odata_user TEXT DEFAULT '',
            odata_pass TEXT DEFAULT '',
            sales_entity TEXT DEFAULT 'Document_РеализацияТоваровУслуг',
            inv_entity TEXT DEFAULT 'AccumulationRegister_ТоварыНаСкладах_Balance',
            debts_entity TEXT DEFAULT 'AccumulationRegister_РасчетыСПокупателями_Balance',
            last_sync_at TEXT DEFAULT '',
            last_sync_status TEXT DEFAULT ''
        )
        """
    )
    conn.commit()


def init_db(force: bool = False):
    """Supabase DATABASE_URL topilsa unga ulanadi, aks holda xatosiz SQLite ga o'tadi."""
    if _DB_RUNTIME["initialized"] and not force:
        return

    db_url = _read_database_url()
    if db_url:
        try:
            conn = _open_pg_conn(db_url)
            try:
                _create_pg_tables(conn)
            finally:
                conn.close()
            _DB_RUNTIME["backend"] = "postgres"
            _DB_RUNTIME["pg_url"] = db_url
            _DB_RUNTIME["error"] = None
            _DB_RUNTIME["initialized"] = True
            return
        except Exception as exc:
            _DB_RUNTIME["backend"] = "sqlite"
            _DB_RUNTIME["pg_url"] = None
            _DB_RUNTIME["error"] = str(exc)
    else:
        _DB_RUNTIME["backend"] = "sqlite"
        _DB_RUNTIME["pg_url"] = None
        _DB_RUNTIME["error"] = None

    conn = sqlite3.connect(DB_PATH)
    try:
        _create_sqlite_tables(conn)
    finally:
        conn.close()
    _DB_RUNTIME["initialized"] = True


# =========================================================
# 2.1. FOYDALANUVCHI HISOBLARI (LOGIN / RO'YXATDAN O'TISH / MEHMON)
# =========================================================
def cleanup_old_guests(hours: int = 48):
    """48 soatdan eski vaqtinchalik mehmon sessiyalarini tozalash."""
    cutoff = (datetime.now() - timedelta(hours=hours)).isoformat()
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT id FROM users WHERE is_guest = 1 AND created_at < ?"), (cutoff,))
        old_guests = cur.fetchall()
        for g in old_guests:
            uid = int(g[0])
            cur.execute(_sql("SELECT id FROM companies WHERE user_id = ?"), (uid,))
            cids = [int(r[0]) for r in cur.fetchall()]
            for cid in cids:
                for tbl in ("transactions", "debts", "inventory", "company_profile", "onec_settings"):
                    cur.execute(_sql(f"DELETE FROM {tbl} WHERE company_id = ?"), (cid,))
            cur.execute(_sql("DELETE FROM companies WHERE user_id = ?"), (uid,))
            cur.execute(_sql("DELETE FROM users WHERE id = ?"), (uid,))
        conn.commit()
    finally:
        conn.close()


def register_user(username: str, full_name: str, password: str) -> tuple:
    uname = re.sub(r"\s+", "", str(username).strip().lower())
    fname = str(full_name).strip()

    if len(uname) < 3:
        return False, "Login kamida 3 ta belgidan iborat bo'lishi kerak.", None
    if not re.match(r"^[a-z0-9_.-]+$", uname):
        return False, "Loginda faqat lotin harflari, raqamlar va _ . - belgilari bo'lishi mumkin.", None
    if len(fname) < 2:
        return False, "Ismingizni kiriting.", None
    if len(password) < 4:
        return False, "Parol kamida 4 ta belgidan iborat bo'lishi kerak.", None

    pw_hash = hash_password(password)
    conn = get_conn()
    try:
        uid = _insert_and_get_id(
            conn,
            "INSERT INTO users (username, full_name, password_hash, is_guest, created_at) VALUES (?, ?, ?, 0, ?)",
            (uname, fname, pw_hash, datetime.now().isoformat()),
        )
        conn.commit()
        user = {"id": uid, "username": uname, "full_name": fname, "is_guest": 0}
        return True, "Ro'yxatdan muvaffaqiyatli o'tdingiz!", user
    except Exception as exc:
        conn.rollback()
        if _is_unique_violation(exc):
            return False, "Bu login allaqachon band. Boshqa login tanlang.", None
        return False, f"Ro'yxatdan o'tishda xatolik: {exc}", None
    finally:
        conn.close()


def authenticate_user(username: str, password: str) -> tuple:
    uname = re.sub(r"\s+", "", str(username).strip().lower())
    if not uname or not password:
        return False, "Login va parolni kiriting.", None

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT * FROM users WHERE username = ? AND is_guest = 0"), (uname,))
        row = _fetch_one_dict(cur)
    finally:
        conn.close()

    if row is None or not verify_password(password, row["password_hash"]):
        return False, "Login yoki parol noto'g'ri.", None

    user = {
        "id": int(row["id"]),
        "username": row["username"],
        "full_name": row["full_name"],
        "is_guest": 0,
    }
    return True, "Xush kelibsiz!", user


def create_guest_session_user() -> dict:
    """Har bir mehmon qurilmasi uchun alohida izolyatsiyalangan demo hisob yaratadi."""
    cleanup_old_guests(48)
    guest_uname = f"mehmon_{secrets.token_hex(4)}"
    pw_hash = hash_password(secrets.token_hex(8))
    conn = get_conn()
    try:
        uid = _insert_and_get_id(
            conn,
            "INSERT INTO users (username, full_name, password_hash, is_guest, created_at) VALUES (?, ?, ?, 1, ?)",
            (guest_uname, "Mehmon foydalanuvchi", pw_hash, datetime.now().isoformat()),
        )
        conn.commit()
    finally:
        conn.close()

    cid = ensure_default_company(uid, default_name="Namuna Korxona")
    load_demo_data(cid)
    return {"id": uid, "username": guest_uname, "full_name": "Mehmon foydalanuvchi", "is_guest": 1}


def change_user_password(user_id: int, old_password: str, new_password: str) -> tuple:
    if len(new_password) < 4:
        return False, "Yangi parol kamida 4 ta belgidan iborat bo'lishi kerak."
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT password_hash FROM users WHERE id = ? AND is_guest = 0"), (int(user_id),))
        row = _fetch_one_dict(cur)
        if row is None:
            return False, "Foydalanuvchi topilmadi."
        if not verify_password(old_password, row["password_hash"]):
            return False, "Joriy parol noto'g'ri kiritildi."
        new_hash = hash_password(new_password)
        cur.execute(_sql("UPDATE users SET password_hash = ? WHERE id = ?"), (new_hash, int(user_id)))
        conn.commit()
        return True, "Parol muvaffaqiyatli yangilandi!"
    finally:
        conn.close()


# =========================================================
# 2.2. KORXONALAR VA JADVALLAR (USER_ID BO'YICHA IZOLYATSIYA)
# =========================================================
def ensure_default_company(user_id: int, default_name: str = "Mening Korxonam") -> int:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT id FROM companies WHERE user_id = ? ORDER BY id ASC LIMIT 1"), (int(user_id),))
        row = cur.fetchone()
        if row is not None:
            cid = int(row[0])
        else:
            cid = _insert_and_get_id(
                conn,
                "INSERT INTO companies (user_id, name, sector, currency, cash_balance, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (int(user_id), default_name, "Savdo (Do'kon / Ulgurji)", "so'm", 45_000_000.0, datetime.now().isoformat()),
            )
            conn.commit()
        return cid
    finally:
        conn.close()


def list_companies(user_id: int) -> list:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT * FROM companies WHERE user_id = ? ORDER BY id ASC"), (int(user_id),))
        return _fetch_all_dicts(cur)
    finally:
        conn.close()


def create_company(user_id: int, name: str, sector: str, currency: str, cash_balance: float) -> tuple:
    clean = str(name).strip()
    if not clean:
        return False, "Korxona nomini kiriting."
    conn = get_conn()
    try:
        _insert_and_get_id(
            conn,
            "INSERT INTO companies (user_id, name, sector, currency, cash_balance, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (int(user_id), clean, sector, currency, float(cash_balance), datetime.now().isoformat()),
        )
        conn.commit()
        return True, f"'{clean}' korxonasi qo'shildi."
    except Exception as exc:
        conn.rollback()
        if _is_unique_violation(exc):
            return False, "Sizda bu nomdagi korxona allaqachon mavjud."
        return False, f"Korxona qo'shishda xatolik: {exc}"
    finally:
        conn.close()


def update_company_cash(company_id: int, user_id: int, cash_balance: float):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            _sql("UPDATE companies SET cash_balance = ? WHERE id = ? AND user_id = ?"),
            (float(cash_balance), int(company_id), int(user_id)),
        )
        conn.commit()
    finally:
        conn.close()


def delete_company(company_id: int, user_id: int):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT id FROM companies WHERE id = ? AND user_id = ?"), (int(company_id), int(user_id)))
        if cur.fetchone() is not None:
            for tbl in ("transactions", "debts", "inventory", "company_profile", "onec_settings"):
                cur.execute(_sql(f"DELETE FROM {tbl} WHERE company_id = ?"), (int(company_id),))
            cur.execute(_sql("DELETE FROM companies WHERE id = ? AND user_id = ?"), (int(company_id), int(user_id)))
            conn.commit()
    finally:
        conn.close()


def load_company_bundle(company_id: int) -> tuple:
    """Bitta ulanishda barcha 4 ta jadvalni (savdo, qarz, ombor, profil) tezkor yuklaydi."""
    cid = int(company_id)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT * FROM transactions WHERE company_id = ?"), (cid,))
        tx_df = _fetch_df(cur)

        cur.execute(_sql("SELECT * FROM debts WHERE company_id = ?"), (cid,))
        debts_df = _fetch_df(cur)

        cur.execute(_sql("SELECT * FROM inventory WHERE company_id = ?"), (cid,))
        inv_df = _fetch_df(cur)

        cur.execute(_sql("SELECT * FROM company_profile WHERE company_id = ?"), (cid,))
        row = _fetch_one_dict(cur)
        prof = dict(DEFAULT_PROFILE)
        if row is not None:
            for k in DEFAULT_PROFILE:
                if k in row and row[k] is not None:
                    prof[k] = row[k]
        return tx_df, debts_df, inv_df, prof
    finally:
        conn.close()


def load_table(table: str, company_id: int) -> pd.DataFrame:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql(f"SELECT * FROM {table} WHERE company_id = ?"), (int(company_id),))
        return _fetch_df(cur)
    finally:
        conn.close()


def replace_transactions(company_id: int, df: pd.DataFrame):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("DELETE FROM transactions WHERE company_id = ?"), (int(company_id),))
        if df is not None and not df.empty:
            rows = []
            for _, r in df.iterrows():
                rows.append((
                    int(company_id),
                    _clean_date_str(r.get("tx_date")),
                    _clean_text(r.get("category"), "Umumiy"),
                    _clean_text(r.get("item_name"), "Nomsiz mahsulot"),
                    _clean_num(r.get("qty"), 1.0),
                    _clean_num(r.get("revenue"), 0.0),
                    _clean_num(r.get("cogs"), 0.0),
                    _clean_num(r.get("opex"), 0.0),
                ))
            cur.executemany(
                _sql(
                    """
                    INSERT INTO transactions (company_id, tx_date, category, item_name, qty, revenue, cogs, opex)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """
                ),
                rows,
            )
        conn.commit()
    finally:
        conn.close()


def append_transactions(company_id: int, df: pd.DataFrame):
    if df is None or df.empty:
        return
    conn = get_conn()
    try:
        cur = conn.cursor()
        rows = []
        for _, r in df.iterrows():
            rows.append((
                int(company_id),
                _clean_date_str(r.get("tx_date")),
                _clean_text(r.get("category"), "Umumiy"),
                _clean_text(r.get("item_name"), "Nomsiz mahsulot"),
                _clean_num(r.get("qty"), 1.0),
                _clean_num(r.get("revenue"), 0.0),
                _clean_num(r.get("cogs"), 0.0),
                _clean_num(r.get("opex"), 0.0),
            ))
        cur.executemany(
            _sql(
                """
                INSERT INTO transactions (company_id, tx_date, category, item_name, qty, revenue, cogs, opex)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """
            ),
            rows,
        )
        conn.commit()
    finally:
        conn.close()


def replace_debts(company_id: int, df: pd.DataFrame):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("DELETE FROM debts WHERE company_id = ?"), (int(company_id),))
        if df is not None and not df.empty:
            rows = []
            for _, r in df.iterrows():
                due_s = _clean_date_str(r.get("due_date"))
                rows.append((
                    int(company_id),
                    _clean_text(r.get("counterparty"), "Noma'lum hamkor"),
                    _normalize_debt_type(r.get("debt_type")),
                    _clean_num(r.get("amount"), 0.0),
                    due_s,
                    _normalize_debt_status(r.get("status"), due_s),
                ))
            cur.executemany(
                _sql("INSERT INTO debts (company_id, counterparty, debt_type, amount, due_date, status) VALUES (?, ?, ?, ?, ?, ?)"),
                rows,
            )
        conn.commit()
    finally:
        conn.close()


def replace_inventory(company_id: int, df: pd.DataFrame):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("DELETE FROM inventory WHERE company_id = ?"), (int(company_id),))
        if df is not None and not df.empty:
            rows = []
            for _, r in df.iterrows():
                rows.append((
                    int(company_id),
                    _clean_text(r.get("item_name"), "Nomsiz tovar"),
                    _clean_text(r.get("category"), "Umumiy"),
                    _clean_num(r.get("qty"), 0.0),
                    _clean_num(r.get("unit_cost"), 0.0),
                    _clean_date_str(r.get("last_sale_date")),
                ))
            cur.executemany(
                _sql("INSERT INTO inventory (company_id, item_name, category, qty, unit_cost, last_sale_date) VALUES (?, ?, ?, ?, ?, ?)"),
                rows,
            )
        conn.commit()
    finally:
        conn.close()


def load_profile(company_id: int) -> dict:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT * FROM company_profile WHERE company_id = ?"), (int(company_id),))
        row = _fetch_one_dict(cur)
        res = dict(DEFAULT_PROFILE)
        if row is not None:
            for k in DEFAULT_PROFILE:
                if k in row and row[k] is not None:
                    res[k] = row[k]
        return res
    finally:
        conn.close()


def save_profile(company_id: int, data: dict):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            _sql(
                """
                INSERT INTO company_profile (
                    company_id, davr_kun, jami_mijozlar, yangi_mijozlar, qayta_mijozlar,
                    reklama_xarajati, mijoz_davomiyligi_oy, top3_mijoz_ulushi,
                    xodimlar_soni, oylik_fondi, ketgan_xodimlar, reja_bajarilishi,
                    brak_qaytarilish, bajarilish_vaqti_kun, quvvat_bandligi, asosiy_yetkazuvchi_ulushi
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(company_id) DO UPDATE SET
                    davr_kun=excluded.davr_kun,
                    jami_mijozlar=excluded.jami_mijozlar,
                    yangi_mijozlar=excluded.yangi_mijozlar,
                    qayta_mijozlar=excluded.qayta_mijozlar,
                    reklama_xarajati=excluded.reklama_xarajati,
                    mijoz_davomiyligi_oy=excluded.mijoz_davomiyligi_oy,
                    top3_mijoz_ulushi=excluded.top3_mijoz_ulushi,
                    xodimlar_soni=excluded.xodimlar_soni,
                    oylik_fondi=excluded.oylik_fondi,
                    ketgan_xodimlar=excluded.ketgan_xodimlar,
                    reja_bajarilishi=excluded.reja_bajarilishi,
                    brak_qaytarilish=excluded.brak_qaytarilish,
                    bajarilish_vaqti_kun=excluded.bajarilish_vaqti_kun,
                    quvvat_bandligi=excluded.quvvat_bandligi,
                    asosiy_yetkazuvchi_ulushi=excluded.asosiy_yetkazuvchi_ulushi
                """
            ),
            (
                int(company_id),
                int(data["davr_kun"]),
                int(data["jami_mijozlar"]),
                int(data["yangi_mijozlar"]),
                int(data["qayta_mijozlar"]),
                float(data["reklama_xarajati"]),
                float(data["mijoz_davomiyligi_oy"]),
                float(data["top3_mijoz_ulushi"]),
                int(data["xodimlar_soni"]),
                float(data["oylik_fondi"]),
                int(data["ketgan_xodimlar"]),
                float(data["reja_bajarilishi"]),
                float(data["brak_qaytarilish"]),
                float(data["bajarilish_vaqti_kun"]),
                float(data["quvvat_bandligi"]),
                float(data["asosiy_yetkazuvchi_ulushi"]),
            ),
        )
        conn.commit()
    finally:
        conn.close()


# =========================================================
# 3. XATOSIZ TOZALASH VA YORDAMCHI FUNKSIYALAR
# =========================================================
def _clean_text(val, default: str = "Umumiy") -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return default
    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "nat"):
        return default
    return s


def _clean_num(val, default: float = 0.0) -> float:
    if val is None:
        return float(default)
    if isinstance(val, (int, float, np.number)):
        if np.isnan(val) or np.isinf(val):
            return float(default)
        return float(val)
    s = str(val).strip().replace(" ", "").replace(",", ".")
    s = re.sub(r"[^0-9.\-]", "", s)
    try:
        return float(s) if s else float(default)
    except Exception:
        return float(default)


def _clean_date_str(val) -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return date.today().strftime("%Y-%m-%d")
    if isinstance(val, (datetime, date, pd.Timestamp)):
        try:
            if pd.isna(val):
                return date.today().strftime("%Y-%m-%d")
            return val.strftime("%Y-%m-%d")
        except Exception:
            return date.today().strftime("%Y-%m-%d")
    parsed = pd.to_datetime(str(val).strip(), errors="coerce")
    if pd.isna(parsed):
        return date.today().strftime("%Y-%m-%d")
    return parsed.strftime("%Y-%m-%d")


def _normalize_debt_type(val) -> str:
    s = _clean_text(val, "Bizga qarzdor").lower()
    if any(k in s for k in ("kred", "cred", "bizning", "berish", "yetkaz")):
        return "Bizning qarzimiz"
    return "Bizga qarzdor"


def _normalize_debt_status(val, due_date_str: str) -> str:
    s = _clean_text(val, "").lower()
    if "to'lan" in s or "yopil" in s or "paid" in s:
        return "To'langan"
    if "kechik" in s or "over" in s:
        return "Kechikkan"
    try:
        d = datetime.strptime(due_date_str, "%Y-%m-%d").date()
        if d < date.today():
            return "Kechikkan"
    except Exception:
        pass
    return "Muddatida"


def fmt_pul(val: float, curr: str = "so'm") -> str:
    try:
        return f"{float(val):,.0f} {curr}".replace(",", " ")
    except Exception:
        return f"0 {curr}"


def clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return float(max(lo, min(hi, val)))


def load_demo_data(company_id: int):
    """Birinchi kirgan odam 1 tugma bilan tizimni sinab ko'rishi uchun tayyor namuna ma'lumotlar."""
    today = date.today()
    tx_rows = [
        ((today - timedelta(days=28)).strftime("%Y-%m-%d"), "Noutbuklar", "Lenovo IdeaPad 3", 3, 21_600_000, 17_400_000, 950_000),
        ((today - timedelta(days=26)).strftime("%Y-%m-%d"), "Smartfonlar", "Samsung Galaxy A55", 5, 22_500_000, 18_500_000, 800_000),
        ((today - timedelta(days=24)).strftime("%Y-%m-%d"), "Aksessuarlar", "Sichqoncha va Klaviatura", 18, 4_500_000, 2_700_000, 300_000),
        ((today - timedelta(days=21)).strftime("%Y-%m-%d"), "Monitorlar", "Dell 24 Monitor", 4, 9_600_000, 7_600_000, 450_000),
        ((today - timedelta(days=18)).strftime("%Y-%m-%d"), "Noutbuklar", "HP Pavilion 15", 2, 16_400_000, 13_600_000, 700_000),
        ((today - timedelta(days=15)).strftime("%Y-%m-%d"), "Smartfonlar", "Redmi Note 13 Pro", 6, 19_800_000, 16_200_000, 650_000),
        ((today - timedelta(days=13)).strftime("%Y-%m-%d"), "Printerlar", "HP LaserJet M111w", 2, 4_800_000, 4_600_000, 500_000),
        ((today - timedelta(days=10)).strftime("%Y-%m-%d"), "Noutbuklar", "Lenovo IdeaPad 3", 4, 28_800_000, 23_200_000, 1_100_000),
        ((today - timedelta(days=8)).strftime("%Y-%m-%d"), "Smartfonlar", "Samsung Galaxy A55", 4, 18_000_000, 14_800_000, 650_000),
        ((today - timedelta(days=5)).strftime("%Y-%m-%d"), "Printerlar", "Epson Rangli Printer", 1, 2_950_000, 2_850_000, 350_000),
        ((today - timedelta(days=3)).strftime("%Y-%m-%d"), "Monitorlar", "Dell 24 Monitor", 3, 7_200_000, 5_700_000, 320_000),
        ((today - timedelta(days=1)).strftime("%Y-%m-%d"), "Aksessuarlar", "USB Fleshka 64GB", 30, 3_000_000, 1_800_000, 180_000),
    ]
    tx_df = pd.DataFrame(tx_rows, columns=["tx_date", "category", "item_name", "qty", "revenue", "cogs", "opex"])

    debt_rows = [
        ("MegaSavdo MChJ", "Bizga qarzdor", 18_500_000, (today - timedelta(days=14)).strftime("%Y-%m-%d"), "Kechikkan"),
        ("Samarqand Ofis Servis", "Bizga qarzdor", 9_200_000, (today + timedelta(days=12)).strftime("%Y-%m-%d"), "Muddatida"),
        ("Aloqa Savdo Markazi", "Bizga qarzdor", 7_400_000, (today - timedelta(days=25)).strftime("%Y-%m-%d"), "Kechikkan"),
        ("TexnoImport Ulgurji", "Bizning qarzimiz", 21_000_000, (today + timedelta(days=8)).strftime("%Y-%m-%d"), "Muddatida"),
        ("Tezkor Logistika", "Bizning qarzimiz", 4_800_000, (today - timedelta(days=5)).strftime("%Y-%m-%d"), "Kechikkan"),
    ]
    debts_df = pd.DataFrame(debt_rows, columns=["counterparty", "debt_type", "amount", "due_date", "status"])

    inv_rows = [
        ("Lenovo IdeaPad 3", "Noutbuklar", 7, 5_800_000, (today - timedelta(days=10)).strftime("%Y-%m-%d")),
        ("Samsung Galaxy A55", "Smartfonlar", 11, 3_700_000, (today - timedelta(days=8)).strftime("%Y-%m-%d")),
        ("Dell 24 Monitor", "Monitorlar", 6, 1_900_000, (today - timedelta(days=3)).strftime("%Y-%m-%d")),
        ("Eski VGA Kabel 3m", "Aksessuarlar", 45, 35_000, (today - timedelta(days=140)).strftime("%Y-%m-%d")),
        ("Eski Planshet G'ilofi", "Aksessuarlar", 32, 65_000, (today - timedelta(days=165)).strftime("%Y-%m-%d")),
    ]
    inv_df = pd.DataFrame(inv_rows, columns=["item_name", "category", "qty", "unit_cost", "last_sale_date"])

    replace_transactions(company_id, tx_df)
    replace_debts(company_id, debts_df)
    replace_inventory(company_id, inv_df)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("UPDATE companies SET cash_balance = ? WHERE id = ?"), (45_000_000.0, int(company_id)))
        conn.commit()
    finally:
        conn.close()
    save_profile(company_id, {
        **DEFAULT_PROFILE,
        "top3_mijoz_ulushi": 52.0,
        "brak_qaytarilish": 4.5,
        "oylik_fondi": 44_000_000.0,
    })


# =========================================================
# 4. EXCEL SHABLON YARATISH VA XATOSIZ YUKLASH
# =========================================================
def build_excel_template() -> bytes:
    today = date.today()
    ops_df = pd.DataFrame([
        {
            "Sana": today.strftime("%Y-%m-%d"),
            "Bo'lim": "Noutbuklar",
            "Mahsulot nomi": "Lenovo IdeaPad 3",
            "Miqdor": 2,
            "Tushum": 14400000,
            "Tannarx": 11600000,
            "Boshqa xarajat": 600000,
        },
        {
            "Sana": (today - timedelta(days=2)).strftime("%Y-%m-%d"),
            "Bo'lim": "Aksessuarlar",
            "Mahsulot nomi": "Sichqoncha",
            "Miqdor": 10,
            "Tushum": 1800000,
            "Tannarx": 1100000,
            "Boshqa xarajat": 120000,
        },
    ])
    debts_df = pd.DataFrame([
        {
            "Hamkor nomi": "Baraka Savdo MChJ",
            "Qarz turi": "Bizga qarzdor",
            "Summa": 12000000,
            "To'lov muddati": (today + timedelta(days=15)).strftime("%Y-%m-%d"),
            "Holati": "Muddatida",
        }
    ])
    inv_df = pd.DataFrame([
        {
            "Mahsulot nomi": "Lenovo IdeaPad 3",
            "Bo'lim": "Noutbuklar",
            "Qoldiq soni": 5,
            "Birlik tannarxi": 5800000,
            "Oxirgi sotilgan sana": today.strftime("%Y-%m-%d"),
        }
    ])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        ops_df.to_excel(writer, sheet_name="Savdo", index=False)
        debts_df.to_excel(writer, sheet_name="Qarzlar", index=False)
        inv_df.to_excel(writer, sheet_name="Ombor", index=False)
    return buf.getvalue()


def _find_col(df: pd.DataFrame, aliases: list):
    cols = {str(c).lower().strip(): c for c in df.columns}
    for a in aliases:
        if a.lower() in cols:
            return cols[a.lower()]
    for a in aliases:
        al = a.lower()
        for k, orig in cols.items():
            if al in k:
                return orig
    return None


def parse_uploaded_excel(file_bytes: bytes) -> dict:
    """Har qanday Excel faylini bo'sh qatorlar va NaN lardan tozalab xatosiz o'qiydi."""
    xls = pd.ExcelFile(io.BytesIO(file_bytes))
    sheet_names = xls.sheet_names
    result = {"tx": pd.DataFrame(), "debts": pd.DataFrame(), "inv": pd.DataFrame(), "messages": []}

    tx_sheet = None
    debt_sheet = None
    inv_sheet = None

    for s in sheet_names:
        sl = s.lower()
        if any(k in sl for k in ("savdo", "operat", "trans", "sotuv", "data")):
            tx_sheet = tx_sheet or s
        elif any(k in sl for k in ("qarz", "debt")):
            debt_sheet = debt_sheet or s
        elif any(k in sl for k in ("ombor", "inv", "zaxira", "sklad")):
            inv_sheet = inv_sheet or s

    if tx_sheet is None and len(sheet_names) >= 1:
        tx_sheet = sheet_names[0]

    # 1. Savdo varag'ini o'qish
    if tx_sheet:
        raw = pd.read_excel(xls, sheet_name=tx_sheet).dropna(how="all")
        if not raw.empty:
            c_date = _find_col(raw, ["sana", "date", "tx_date"])
            c_cat = _find_col(raw, ["bo'lim", "guruh", "category", "filial", "tur"])
            c_item = _find_col(raw, ["mahsulot nomi", "mahsulot", "item_name", "sku", "nomi", "product"])
            c_qty = _find_col(raw, ["miqdor", "soni", "qty", "sotilgan"])
            c_rev = _find_col(raw, ["tushum", "savdo", "revenue", "summa"])
            c_cogs = _find_col(raw, ["tannarx", "cogs", "xarid"])
            c_opex = _find_col(raw, ["boshqa xarajat", "operatsion xarajat", "opex", "xarajat"])

            rows = []
            for _, r in raw.iterrows():
                rev_v = _clean_num(r[c_rev], 0.0) if c_rev else 0.0
                cogs_v = _clean_num(r[c_cogs], 0.0) if c_cogs else 0.0
                opex_v = _clean_num(r[c_opex], 0.0) if c_opex else 0.0
                item_v = _clean_text(r[c_item], "") if c_item else ""
                if not item_v and rev_v == 0 and cogs_v == 0 and opex_v == 0:
                    continue
                if item_v.lower() in ("jami", "itogo", "total", "всего"):
                    continue
                rows.append({
                    "tx_date": _clean_date_str(r[c_date]) if c_date else date.today().strftime("%Y-%m-%d"),
                    "category": _clean_text(r[c_cat], "Umumiy") if c_cat else "Umumiy",
                    "item_name": item_v or "Nomsiz mahsulot",
                    "qty": max(_clean_num(r[c_qty], 1.0), 0.0) if c_qty else 1.0,
                    "revenue": rev_v,
                    "cogs": cogs_v,
                    "opex": opex_v,
                })
            if rows:
                result["tx"] = pd.DataFrame(rows)
                result["messages"].append(f"'{tx_sheet}' varag'idan {len(rows)} ta savdo qatori o'qildi.")

    # 2. Qarzlar varag'i
    if debt_sheet:
        raw_d = pd.read_excel(xls, sheet_name=debt_sheet).dropna(how="all")
        if not raw_d.empty:
            c_cp = _find_col(raw_d, ["hamkor", "kontragent", "mijoz", "counterparty", "nomi"])
            c_type = _find_col(raw_d, ["qarz turi", "turi", "type", "debt_type"])
            c_amt = _find_col(raw_d, ["summa", "amount", "qoldiq"])
            c_due = _find_col(raw_d, ["muddat", "due", "sana"])
            c_st = _find_col(raw_d, ["holat", "status"])
            d_rows = []
            for _, r in raw_d.iterrows():
                amt_v = _clean_num(r[c_amt], 0.0) if c_amt else 0.0
                cp_v = _clean_text(r[c_cp], "") if c_cp else ""
                if not cp_v and amt_v == 0:
                    continue
                due_s = _clean_date_str(r[c_due]) if c_due else date.today().strftime("%Y-%m-%d")
                d_rows.append({
                    "counterparty": cp_v or "Noma'lum hamkor",
                    "debt_type": _normalize_debt_type(r[c_type]) if c_type else "Bizga qarzdor",
                    "amount": amt_v,
                    "due_date": due_s,
                    "status": _normalize_debt_status(r[c_st] if c_st else "", due_s),
                })
            if d_rows:
                result["debts"] = pd.DataFrame(d_rows)
                result["messages"].append(f"'{debt_sheet}' varag'idan {len(d_rows)} ta qarz qatori o'qildi.")

    # 3. Ombor varag'i
    if inv_sheet:
        raw_i = pd.read_excel(xls, sheet_name=inv_sheet).dropna(how="all")
        if not raw_i.empty:
            c_item = _find_col(raw_i, ["mahsulot", "item", "tovar", "nomi"])
            c_cat = _find_col(raw_i, ["bo'lim", "guruh", "category"])
            c_qty = _find_col(raw_i, ["qoldiq", "miqdor", "soni", "qty"])
            c_cost = _find_col(raw_i, ["tannarx", "narx", "cost"])
            c_last = _find_col(raw_i, ["oxirgi", "sana", "last_sale"])
            i_rows = []
            for _, r in raw_i.iterrows():
                item_v = _clean_text(r[c_item], "") if c_item else ""
                qty_v = _clean_num(r[c_qty], 0.0) if c_qty else 0.0
                if not item_v and qty_v == 0:
                    continue
                i_rows.append({
                    "item_name": item_v or "Nomsiz tovar",
                    "category": _clean_text(r[c_cat], "Umumiy") if c_cat else "Umumiy",
                    "qty": qty_v,
                    "unit_cost": _clean_num(r[c_cost], 0.0) if c_cost else 0.0,
                    "last_sale_date": _clean_date_str(r[c_last]) if c_last else date.today().strftime("%Y-%m-%d"),
                })
            if i_rows:
                result["inv"] = pd.DataFrame(i_rows)
                result["messages"].append(f"'{inv_sheet}' varag'idan {len(i_rows)} ta ombor qatori o'qildi.")

    return result



# =========================================================
# 4.1. 1C INTEGRATSIYA (SMART IMPORT + JONLI ODATA API + LOKAL KO'PRIK)
# =========================================================
ONEC_PRESETS = {
    "1C:Buxgalteriya 8.3 / 1UZ": {
        "sales_entity": "Document_РеализацияТоваровУслуг",
        "inv_entity": "AccumulationRegister_ТоварыНаСкладах_Balance",
        "debts_entity": "AccumulationRegister_РасчетыСПокупателями_Balance",
    },
    "1C:Savdo Boshqaruvi (УТ 11)": {
        "sales_entity": "AccumulationRegister_ВыручкаИСебестоимостьПродаж",
        "inv_entity": "AccumulationRegister_ТоварыНаСкладах_Balance",
        "debts_entity": "AccumulationRegister_РасчетыСКлиентами_Balance",
    },
    "1C:Korxona Boshqaruvi (УНФ)": {
        "sales_entity": "AccumulationRegister_Продажи",
        "inv_entity": "AccumulationRegister_ЗапасыНаСкладах_Balance",
        "debts_entity": "AccumulationRegister_РасчетыСПокупателями_Balance",
    },
    "Maxsus (Qo'lda kiritish)": {
        "sales_entity": "Document_РеализацияТоваровУслуг",
        "inv_entity": "AccumulationRegister_ТоварыНаСкладах_Balance",
        "debts_entity": "AccumulationRegister_РасчетыСКлиентами_Balance",
    },
}

DEFAULT_ONEC_SETTINGS = {
    "config_type": "1C:Buxgalteriya 8.3 / 1UZ",
    "odata_url": "",
    "odata_user": "",
    "odata_pass": "",
    "sales_entity": "Document_РеализацияТоваровУслуг",
    "inv_entity": "AccumulationRegister_ТоварыНаСкладах_Balance",
    "debts_entity": "AccumulationRegister_РасчетыСПокупателями_Balance",
    "last_sync_at": "",
    "last_sync_status": "",
}


def load_onec_settings(company_id: int) -> dict:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT * FROM onec_settings WHERE company_id = ?"), (int(company_id),))
        row = _fetch_one_dict(cur)
        res = dict(DEFAULT_ONEC_SETTINGS)
        if row is not None:
            for k in DEFAULT_ONEC_SETTINGS:
                if k in row and row[k] is not None:
                    res[k] = str(row[k])
        return res
    finally:
        conn.close()


def save_onec_settings(company_id: int, data: dict):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            _sql(
                """
                INSERT INTO onec_settings (
                    company_id, config_type, odata_url, odata_user, odata_pass,
                    sales_entity, inv_entity, debts_entity, last_sync_at, last_sync_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(company_id) DO UPDATE SET
                    config_type=excluded.config_type,
                    odata_url=excluded.odata_url,
                    odata_user=excluded.odata_user,
                    odata_pass=excluded.odata_pass,
                    sales_entity=excluded.sales_entity,
                    inv_entity=excluded.inv_entity,
                    debts_entity=excluded.debts_entity,
                    last_sync_at=excluded.last_sync_at,
                    last_sync_status=excluded.last_sync_status
                """
            ),
            (
                int(company_id),
                str(data.get("config_type", DEFAULT_ONEC_SETTINGS["config_type"])),
                str(data.get("odata_url", "")).strip(),
                str(data.get("odata_user", "")).strip(),
                str(data.get("odata_pass", "")),
                str(data.get("sales_entity", DEFAULT_ONEC_SETTINGS["sales_entity"])).strip(),
                str(data.get("inv_entity", DEFAULT_ONEC_SETTINGS["inv_entity"])).strip(),
                str(data.get("debts_entity", DEFAULT_ONEC_SETTINGS["debts_entity"])).strip(),
                str(data.get("last_sync_at", "")),
                str(data.get("last_sync_status", "")),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def build_1c_sample_excel() -> bytes:
    """1C:Buxgalteriya / 1C:UT formatiga aynan o'xshash 3 varaqli namuna hisobot yaratadi."""
    today = date.today()
    p_start = (today - timedelta(days=30)).strftime("%d.%m.%Y")
    p_end = today.strftime("%d.%m.%Y")

    sales_rows = [
        ["Валовая прибыль предприятия (1C:Управление торговлей)", "", "", "", "", "", ""],
        [f"Период: {p_start} - {p_end}", "", "", "", "", "", ""],
        ["Организация: ООО TexnoSavdo", "", "", "", "", "", ""],
        ["", "", "", "", "", "", ""],
        ["Дата", "Подразделение", "Номенклатура", "Количество", "Выручка", "Себестоимость", "Доп. расходы"],
        [(today - timedelta(days=25)).strftime("%d.%m.%Y"), "Noutbuklar", "Lenovo IdeaPad 3", 4, 28800000, 23200000, 1200000],
        [(today - timedelta(days=20)).strftime("%d.%m.%Y"), "Smartfonlar", "Samsung Galaxy A55", 6, 27000000, 22200000, 950000],
        [(today - timedelta(days=15)).strftime("%d.%m.%Y"), "Monitorlar", "Dell 24 Monitor", 5, 12000000, 9500000, 500000],
        [(today - timedelta(days=10)).strftime("%d.%m.%Y"), "Printerlar", "HP LaserJet M111w", 2, 4600000, 4500000, 400000],
        [(today - timedelta(days=4)).strftime("%d.%m.%Y"), "Aksessuarlar", "Sichqoncha va Klaviatura", 25, 6250000, 3750000, 350000],
        ["Итого", "", "", 42, 78650000, 63150000, 3400000],
    ]

    debts_rows = [
        ["Оборотно-сальдовая ведомость по контрагентам (1C:Бухгалтерия 8.3)", "", "", ""],
        [f"На дату: {p_end}", "", "", ""],
        ["", "", "", ""],
        ["Контрагент", "Конечное сальдо Дебет", "Конечное сальдо Кредит", "Срок оплаты"],
        ["MegaSavdo MChJ", 19500000, 0, (today - timedelta(days=10)).strftime("%d.%m.%Y")],
        ["Buxoro Ofis Markazi", 8400000, 0, (today + timedelta(days=14)).strftime("%d.%m.%Y")],
        ["TexnoImport Ulgurji", 0, 16200000, (today + timedelta(days=7)).strftime("%d.%m.%Y")],
        ["Tezkor Logistika MChJ", 0, 3900000, (today - timedelta(days=3)).strftime("%d.%m.%Y")],
        ["Итого", 27900000, 20100000, ""],
    ]

    inv_rows = [
        ["Ведомость по товарам на складах (1C)", "", "", "", ""],
        [f"На дату: {p_end}", "", "", "", ""],
        ["", "", "", "", ""],
        ["Номенклатура", "Склад", "Конечный остаток", "Стоимость остатка", "Последняя продажа"],
        ["Lenovo IdeaPad 3", "Asosiy ombor", 6, 34800000, (today - timedelta(days=5)).strftime("%d.%m.%Y")],
        ["Samsung Galaxy A55", "Asosiy ombor", 10, 37000000, (today - timedelta(days=6)).strftime("%d.%m.%Y")],
        ["Eski VGA Kabel 3m", "Eski tovarlar", 40, 1400000, (today - timedelta(days=120)).strftime("%d.%m.%Y")],
        ["Всего", "", 56, 73200000, ""],
    ]

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame(sales_rows).to_excel(writer, sheet_name="Валовая прибыль", index=False, header=False)
        pd.DataFrame(debts_rows).to_excel(writer, sheet_name="Взаиморасчеты", index=False, header=False)
        pd.DataFrame(inv_rows).to_excel(writer, sheet_name="Остатки товаров", index=False, header=False)
    return buf.getvalue()


_ONEC_HEADER_KEYWORDS = (
    "номенклатура", "товар", "наименование", "услуга", "mahsulot", "nomi",
    "количество", "кол-во", "miqdor", "soni",
    "выручка", "сумма продажи", "продажа", "tushum", "savdo", "revenue",
    "себестоимость", "tannarx", "cogs", "закупка",
    "расходы", "затраты", "xarajat", "opex",
    "контрагент", "покупатель", "поставщик", "клиент", "hamkor", "mijoz",
    "дебет", "кредит", "задолженность", "сальдо", "долг",
    "конечный остаток", "остаток", "в наличии", "qoldiq", "стоимость", "цена", "сумма", "дата", "sana",
)

_ONEC_SUMMARY_WORDS = (
    "итого", "всего", "общий итог", "jami", "umumiy", "total", "в том числе", "итог по"
)


def _is_summary_row(text: str) -> bool:
    tl = str(text or "").strip().lower()
    if not tl:
        return False
    return any(tl == w or tl.startswith(w + " ") or tl.startswith(w + ":") for w in _ONEC_SUMMARY_WORDS)


def _detect_1c_header_row(raw_df: pd.DataFrame) -> int:
    """1C hisobotining tepasidagi matnli 'shapka'ni tashlab, haqiqiy ustunlar qatorini topadi."""
    best_idx = 0
    best_score = -1
    max_scan = min(len(raw_df), 25)
    for idx in range(max_scan):
        vals = [str(v).strip().lower() for v in raw_df.iloc[idx].tolist() if pd.notna(v) and str(v).strip()]
        if len(vals) < 2:
            continue
        score = sum(1 for cell in vals if any(kw in cell for kw in _ONEC_HEADER_KEYWORDS))
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx if best_score >= 2 else 0


def _clean_1c_date(val) -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return date.today().strftime("%Y-%m-%d")
    if isinstance(val, (datetime, date, pd.Timestamp)):
        try:
            if pd.isna(val):
                return date.today().strftime("%Y-%m-%d")
            return val.strftime("%Y-%m-%d")
        except Exception:
            return date.today().strftime("%Y-%m-%d")
    s = str(val).strip()
    for fmt in ("%d.%m.%Y", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(s[:19], fmt).strftime("%Y-%m-%d")
        except Exception:
            pass
    parsed = pd.to_datetime(s, dayfirst=True, errors="coerce")
    if pd.isna(parsed):
        return date.today().strftime("%Y-%m-%d")
    return parsed.strftime("%Y-%m-%d")


def parse_1c_smart_excel(file_bytes: bytes, report_hint: str = "auto") -> dict:
    """
    1C:Buxgalteriya 8.3, 1C:UT va 1UZ dan chiqarilgan tayyor (xom) Excel hisobotlarini
    shapkalari va 'Итого' qatorlaridan tozalab avtomatik o'qiydi.
    """
    xls = pd.ExcelFile(io.BytesIO(file_bytes))
    res = {"tx": pd.DataFrame(), "debts": pd.DataFrame(), "inv": pd.DataFrame(), "messages": []}

    tx_frames, debt_frames, inv_frames = [], [], []

    for sheet_name in xls.sheet_names:
        raw = pd.read_excel(xls, sheet_name=sheet_name, header=None)
        if raw.empty:
            continue

        hdr_idx = _detect_1c_header_row(raw)
        header_vals = raw.iloc[hdr_idx].tolist()
        col_names = []
        seen = {}
        for i, h in enumerate(header_vals):
            base = _clean_text(h, f"Ustun_{i+1}")
            if base in seen:
                seen[base] += 1
                base = f"{base}_{seen[base]}"
            else:
                seen[base] = 1
            col_names.append(base)

        df = raw.iloc[hdr_idx + 1:].copy()
        df.columns = col_names
        df = df.dropna(how="all")
        if df.empty:
            continue

        sl = sheet_name.lower()
        cols_joined = " | ".join(str(c).lower() for c in df.columns)

        kind = report_hint
        if kind == "auto":
            if any(k in sl for k in ("взаиморасчет", "осв", "задолж", "контраг", "qarz", "debt", "60", "62", "40")) or (
                any(k in cols_joined for k in ("контрагент", "покупатель", "поставщик", "hamkor"))
                and any(k in cols_joined for k in ("дебет", "кредит", "задолж", "сальдо", "сумма", "summa"))
            ):
                kind = "debts"
            elif any(k in sl for k in ("остат", "склад", "ведомость по товарам", "ombor", "inv")) or (
                any(k in cols_joined for k in ("конечный остаток", "в наличии", "qoldiq", "стоимость остатка"))
                and "выручка" not in cols_joined
            ):
                kind = "inv"
            else:
                kind = "sales"

        # --- A. SAVDO / ВАЛОВАЯ ПРИБЫЛЬ ---
        if kind == "sales":
            c_date = _find_col(df, ["дата", "период", "sana", "date"])
            c_cat = _find_col(df, ["подразделение", "группа", "категория", "склад", "bo'lim", "guruh", "category"])
            c_item = _find_col(df, ["номенклатура", "товар", "наименование", "услуга", "mahsulot nomi", "mahsulot", "item_name", "nomi"])
            c_qty = _find_col(df, ["количество", "кол-во", "miqdor", "soni", "qty"])
            c_rev = _find_col(df, ["выручка", "сумма продажи", "продажа", "сумма с ндс", "сумма", "оборот", "tushum", "savdo", "revenue"])
            c_cogs = _find_col(df, ["себестоимость", "стоимость закупки", "закупка", "tannarx", "cogs"])
            c_opex = _find_col(df, ["доп. расходы", "доп расходы", "расходы", "затраты", "boshqa xarajat", "xarajat", "opex"])

            if not (c_item or c_rev):
                continue

            rows = []
            for _, r in df.iterrows():
                item_v = _clean_text(r[c_item], "") if c_item else ""
                first_cell = _clean_text(r.iloc[0], "")
                if _is_summary_row(item_v) or _is_summary_row(first_cell):
                    continue
                rev_v = _clean_num(r[c_rev], 0.0) if c_rev else 0.0
                cogs_v = _clean_num(r[c_cogs], 0.0) if c_cogs else 0.0
                opex_v = _clean_num(r[c_opex], 0.0) if c_opex else 0.0
                if (not item_v and rev_v == 0 and cogs_v == 0) or (rev_v == 0 and cogs_v == 0 and opex_v == 0):
                    continue
                rows.append({
                    "tx_date": _clean_1c_date(r[c_date]) if c_date else date.today().strftime("%Y-%m-%d"),
                    "category": _clean_text(r[c_cat], "1C Savdo") if c_cat else "1C Savdo",
                    "item_name": item_v or "Nomsiz mahsulot",
                    "qty": max(_clean_num(r[c_qty], 1.0), 0.0) if c_qty else 1.0,
                    "revenue": rev_v,
                    "cogs": cogs_v,
                    "opex": opex_v,
                })
            if rows:
                tx_frames.append(pd.DataFrame(rows))
                res["messages"].append(f"'{sheet_name}' (Savdo): {len(rows)} ta qator aniqlandi.")

        # --- B. QARZLAR / ВЗАИМОРАСЧЕТЫ / ОСВ ---
        elif kind == "debts":
            c_cp = _find_col(df, ["контрагент", "покупатель", "поставщик", "клиент", "hamkor", "mijoz", "counterparty", "наименование"])
            c_deb = _find_col(df, ["конечное сальдо дебет", "сальдо дебет", "дебет", "долг клиента", "нам должны", "дебитор"])
            c_cred = _find_col(df, ["конечное сальдо кредит", "сальдо кредит", "кредит", "наш долг", "мы должны", "кредитор"])
            c_amt = _find_col(df, ["задолженность", "конечный остаток", "остаток", "сумма", "summa", "amount"])
            c_type = _find_col(df, ["вид задолженности", "qarz turi", "тип", "turi"])
            c_due = _find_col(df, ["срок оплаты", "дата оплаты", "muddat", "срок", "due", "дата"])
            c_st = _find_col(df, ["статус", "состояние", "holat", "status"])

            if not c_cp:
                continue

            d_rows = []
            for _, r in df.iterrows():
                cp_v = _clean_text(r[c_cp], "")
                if not cp_v or _is_summary_row(cp_v) or _is_summary_row(_clean_text(r.iloc[0], "")):
                    continue
                due_s = _clean_1c_date(r[c_due]) if c_due else (date.today() + timedelta(days=10)).strftime("%Y-%m-%d")

                if c_deb or c_cred:
                    deb_v = abs(_clean_num(r[c_deb], 0.0)) if c_deb else 0.0
                    cred_v = abs(_clean_num(r[c_cred], 0.0)) if c_cred else 0.0
                    if deb_v > 0:
                        d_rows.append({
                            "counterparty": cp_v,
                            "debt_type": "Bizga qarzdor",
                            "amount": deb_v,
                            "due_date": due_s,
                            "status": _normalize_debt_status(r[c_st] if c_st else "", due_s),
                        })
                    if cred_v > 0:
                        d_rows.append({
                            "counterparty": cp_v,
                            "debt_type": "Bizning qarzimiz",
                            "amount": cred_v,
                            "due_date": due_s,
                            "status": _normalize_debt_status(r[c_st] if c_st else "", due_s),
                        })
                elif c_amt:
                    raw_amt = _clean_num(r[c_amt], 0.0)
                    if abs(raw_amt) == 0:
                        continue
                    dtype = _normalize_debt_type(r[c_type]) if c_type else ("Bizga qarzdor" if raw_amt >= 0 else "Bizning qarzimiz")
                    d_rows.append({
                        "counterparty": cp_v,
                        "debt_type": dtype,
                        "amount": abs(raw_amt),
                        "due_date": due_s,
                        "status": _normalize_debt_status(r[c_st] if c_st else "", due_s),
                    })
            if d_rows:
                debt_frames.append(pd.DataFrame(d_rows))
                res["messages"].append(f"'{sheet_name}' (Qarzlar): {len(d_rows)} ta kontragent aniqlandi.")

        # --- C. OMBOR / ОСТАТКИ ТОВАРОВ ---
        elif kind == "inv":
            c_item = _find_col(df, ["номенклатура", "товар", "наименование", "mahsulot", "item_name", "nomi"])
            c_cat = _find_col(df, ["склад", "группа", "категория", "bo'lim", "guruh", "category"])
            c_qty = _find_col(df, ["конечный остаток", "в наличии", "остаток", "количество", "кол-во", "qoldiq", "qty"])
            c_unit = _find_col(df, ["цена", "учетная цена", "себестоимость ед", "birlik tannarxi", "tannarx", "unit_cost"])
            c_tot = _find_col(df, ["стоимость остатка", "стоимость", "сумма остатка", "сумма", "qiymat"])
            c_last = _find_col(df, ["последняя продажа", "oxirgi", "дата", "last_sale"])

            if not c_item:
                continue

            i_rows = []
            for _, r in df.iterrows():
                item_v = _clean_text(r[c_item], "")
                if not item_v or _is_summary_row(item_v) or _is_summary_row(_clean_text(r.iloc[0], "")):
                    continue
                qty_v = _clean_num(r[c_qty], 0.0) if c_qty else 0.0
                if qty_v <= 0:
                    continue
                unit_v = _clean_num(r[c_unit], 0.0) if c_unit else 0.0
                if unit_v == 0 and c_tot:
                    tot_v = _clean_num(r[c_tot], 0.0)
                    unit_v = (tot_v / qty_v) if qty_v > 0 else 0.0
                i_rows.append({
                    "item_name": item_v,
                    "category": _clean_text(r[c_cat], "1C Ombor") if c_cat else "1C Ombor",
                    "qty": qty_v,
                    "unit_cost": unit_v,
                    "last_sale_date": _clean_1c_date(r[c_last]) if c_last else date.today().strftime("%Y-%m-%d"),
                })
            if i_rows:
                inv_frames.append(pd.DataFrame(i_rows))
                res["messages"].append(f"'{sheet_name}' (Ombor): {len(i_rows)} ta tovar aniqlandi.")

    if tx_frames:
        res["tx"] = pd.concat(tx_frames, ignore_index=True)
    if debt_frames:
        res["debts"] = pd.concat(debt_frames, ignore_index=True)
    if inv_frames:
        res["inv"] = pd.concat(inv_frames, ignore_index=True)
    return res


def _normalize_odata_base(odata_url: str) -> str:
    u = str(odata_url or "").strip().rstrip("/")
    if not u:
        return ""
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    if "standard.odata" not in u.lower():
        u = u + "/odata/standard.odata"
    return u


def _odata_get_json(full_url: str, user: str, password: str, timeout: int = 12) -> dict:
    req = urllib.request.Request(full_url)
    req.add_header("Accept", "application/json")
    if user or password:
        token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
        req.add_header("Authorization", f"Basic {token}")

    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise RuntimeError("1C login yoki paroli noto'g'ri (HTTP 401).")
        if e.code == 404:
            raise RuntimeError("1C OData manzili yoki jadval nomi topilmadi (HTTP 404).")
        raise RuntimeError(f"1C server xatoligi (HTTP {e.code}): {e.reason}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"1C serveriga ulanib bo'lmadi: {e.reason}. Server internetga ochiq ekanini tekshiring.")


def test_1c_odata_connection(odata_url: str, user: str, password: str) -> tuple:
    base = _normalize_odata_base(odata_url)
    if not base:
        return False, "1C OData manzilini kiriting.", []
    try:
        data = _odata_get_json(f"{base}/?$format=json", user, password, timeout=10)
        entities = [item.get("name", "") for item in data.get("value", []) if isinstance(item, dict) and item.get("name")]
        return True, f"1C serveriga muvaffaqiyatli ulandi! ({len(entities)} ta obyekt topildi)", entities
    except Exception as exc:
        return False, str(exc), []


def _parse_odata_sales_payload(items: list, catalog_names: dict = None) -> pd.DataFrame:
    """1C OData (Document_РеализацияТоваровУслуг yoki AccumulationRegister) JSON javobini savdo jadvaliga o'giradi."""
    catalog_names = catalog_names or {}
    rows = []
    for rec in items or []:
        if not isinstance(rec, dict) or rec.get("DeletionMark") is True:
            continue
        dt_val = rec.get("Date") or rec.get("Period") or rec.get("Дата") or rec.get("Период")
        tx_date = _clean_1c_date(dt_val)
        cat_name = _clean_text(rec.get("Склад") or rec.get("Подразделение") or "1C OData", "1C OData")

        goods = rec.get("Товары") or rec.get("Услуги")
        if isinstance(goods, list) and goods:
            for g in goods:
                if not isinstance(g, dict):
                    continue
                n_key = g.get("Номенклатура_Key") or ""
                item_name = _clean_text(
                    g.get("Номенклатура") or catalog_names.get(n_key) or g.get("Содержание"),
                    f"1C Tovar ({str(n_key)[:6]})" if n_key else "1C Mahsulot",
                )
                qty = max(_clean_num(g.get("Количество"), 1.0), 0.0)
                rev = _clean_num(g.get("Сумма") or g.get("СуммаСНДС") or g.get("Выручка"), 0.0)
                cogs = _clean_num(g.get("Себестоимость") or g.get("Стоимость"), 0.0)
                if rev == 0 and cogs == 0:
                    continue
                rows.append({
                    "tx_date": tx_date,
                    "category": cat_name,
                    "item_name": item_name,
                    "qty": qty,
                    "revenue": rev,
                    "cogs": cogs,
                    "opex": _clean_num(g.get("ДопРасходы"), 0.0),
                })
        else:
            n_key = rec.get("Номенклатура_Key") or ""
            item_name = _clean_text(
                rec.get("Номенклатура") or catalog_names.get(n_key) or rec.get("Number") or rec.get("Номер"),
                "1C Savdo hujjati",
            )
            qty = max(_clean_num(rec.get("Количество") or rec.get("КоличествоTurnover"), 1.0), 0.0)
            rev = _clean_num(
                rec.get("СуммаДокумента") or rec.get("СуммаВыручки") or rec.get("Выручка") or rec.get("Сумма") or rec.get("СтоимостьTurnover"),
                0.0,
            )
            cogs = _clean_num(
                rec.get("Себестоимость") or rec.get("СтоимостьЗакупки") or rec.get("СебестоимостьTurnover"),
                0.0,
            )
            opex = _clean_num(rec.get("ДопРасходы") or rec.get("Расходы"), 0.0)
            if rev == 0 and cogs == 0:
                continue
            rows.append({
                "tx_date": tx_date,
                "category": cat_name,
                "item_name": item_name,
                "qty": qty,
                "revenue": rev,
                "cogs": cogs,
                "opex": opex,
            })
    return pd.DataFrame(rows)


def _parse_odata_debts_payload(items: list, partner_names: dict = None) -> pd.DataFrame:
    partner_names = partner_names or {}
    rows = []
    due_default = (date.today() + timedelta(days=10)).strftime("%Y-%m-%d")
    for rec in items or []:
        if not isinstance(rec, dict):
            continue
        p_key = rec.get("Контрагент_Key") or rec.get("Партнер_Key") or ""
        cp = _clean_text(
            rec.get("Контрагент") or rec.get("Партнер") or partner_names.get(p_key),
            f"Kontragent ({str(p_key)[:6]})" if p_key else "1C Hamkor",
        )
        amt = _clean_num(
            rec.get("СуммаВзаиморасчетовBalance")
            or rec.get("СуммаBalance")
            or rec.get("СуммаКонечныйОстаток")
            or rec.get("Задолженность")
            or rec.get("Сумма"),
            0.0,
        )
        if abs(amt) < 0.01:
            continue
        dtype = "Bizga qarzdor" if amt >= 0 else "Bizning qarzimiz"
        due_s = _clean_1c_date(rec.get("ДатаПлатежа") or rec.get("СрокОплаты")) if (rec.get("ДатаПлатежа") or rec.get("СрокОплаты")) else due_default
        rows.append({
            "counterparty": cp,
            "debt_type": dtype,
            "amount": abs(amt),
            "due_date": due_s,
            "status": _normalize_debt_status("", due_s),
        })
    return pd.DataFrame(rows)


def _parse_odata_inv_payload(items: list, catalog_names: dict = None) -> pd.DataFrame:
    catalog_names = catalog_names or {}
    rows = []
    today_s = date.today().strftime("%Y-%m-%d")
    for rec in items or []:
        if not isinstance(rec, dict):
            continue
        n_key = rec.get("Номенклатура_Key") or ""
        item_name = _clean_text(
            rec.get("Номенклатура") or catalog_names.get(n_key),
            f"1C Tovar ({str(n_key)[:6]})" if n_key else "1C Tovar",
        )
        qty = _clean_num(
            rec.get("ВНаличииBalance") or rec.get("КоличествоBalance") or rec.get("Остаток") or rec.get("Количество"),
            0.0,
        )
        if qty <= 0:
            continue
        tot_val = _clean_num(rec.get("СтоимостьBalance") or rec.get("СуммаBalance") or rec.get("Стоимость"), 0.0)
        unit_cost = _clean_num(rec.get("Цена"), 0.0)
        if unit_cost == 0 and tot_val > 0:
            unit_cost = tot_val / qty
        rows.append({
            "item_name": item_name,
            "category": _clean_text(rec.get("Склад") or "1C Ombor", "1C Ombor"),
            "qty": qty,
            "unit_cost": unit_cost,
            "last_sale_date": today_s,
        })
    return pd.DataFrame(rows)


def _fetch_odata_catalog_map(base: str, catalog_entity: str, user: str, password: str) -> dict:
    try:
        url = f"{base}/{quote(catalog_entity)}?$format=json&$select=Ref_Key,Description&$top=1000"
        data = _odata_get_json(url, user, password, timeout=8)
        return {
            r.get("Ref_Key"): r.get("Description")
            for r in data.get("value", [])
            if isinstance(r, dict) and r.get("Ref_Key") and r.get("Description")
        }
    except Exception:
        return {}


def sync_from_1c_odata(
    odata_url: str,
    user: str,
    password: str,
    sales_entity: str,
    inv_entity: str,
    debts_entity: str,
    days_back: int = 30,
) -> dict:
    """1C OData serveridan savdo, qarzlar va ombor qoldiqlarini jonli ravishda tortib oladi."""
    base = _normalize_odata_base(odata_url)
    out = {"tx": pd.DataFrame(), "debts": pd.DataFrame(), "inv": pd.DataFrame(), "messages": [], "errors": []}
    if not base:
        out["errors"].append("1C OData manzili kiritilmagan.")
        return out

    catalog_names = _fetch_odata_catalog_map(base, "Catalog_Номенклатура", user, password)
    partner_names = _fetch_odata_catalog_map(base, "Catalog_Контрагенты", user, password)

    since_iso = (date.today() - timedelta(days=int(days_back))).strftime("%Y-%m-%dT00:00:00")

    if sales_entity:
        try:
            q_filter = f"&$filter=Date ge datetime'{since_iso}'" if sales_entity.startswith("Document_") else ""
            url = f"{base}/{quote(sales_entity)}?$format=json&$top=500{q_filter}"
            data = _odata_get_json(url, user, password, timeout=15)
            tx_df = _parse_odata_sales_payload(data.get("value", []), catalog_names)
            out["tx"] = tx_df
            out["messages"].append(f"Savdo ({sales_entity}): {len(tx_df)} ta qator olindi.")
        except Exception as exc:
            out["errors"].append(f"Savdo yuklashda xato: {exc}")

    if debts_entity:
        try:
            url = f"{base}/{quote(debts_entity)}?$format=json&$top=500"
            data = _odata_get_json(url, user, password, timeout=15)
            d_df = _parse_odata_debts_payload(data.get("value", []), partner_names)
            out["debts"] = d_df
            out["messages"].append(f"Qarzlar ({debts_entity}): {len(d_df)} ta qator olindi.")
        except Exception as exc:
            out["errors"].append(f"Qarzlar yuklashda xato: {exc}")

    if inv_entity:
        try:
            url = f"{base}/{quote(inv_entity)}?$format=json&$top=500"
            data = _odata_get_json(url, user, password, timeout=15)
            i_df = _parse_odata_inv_payload(data.get("value", []), catalog_names)
            out["inv"] = i_df
            out["messages"].append(f"Ombor ({inv_entity}): {len(i_df)} ta qator olindi.")
        except Exception as exc:
            out["errors"].append(f"Ombor yuklashda xato: {exc}")

    return out


def build_local_1c_bridge_script(company_id: int, company_name: str) -> str:
    """Ofisdagi lokal 1C dan (internetga ochmasdan) Supabase bazasiga avto-yuklovchi tayyor Python ko'prik skripti."""
    safe_name = str(company_name).replace('"', "'")
    lines = [
        "# Biznes Yordamchi — Lokal 1C -> Supabase Avtomatik Ko'prik Skripti",
        f"# Korxona: {safe_name} (ID: {int(company_id)})",
        "#",
        "# O'rnatish (ofis kompyuterida 1 marta):  pip install pg8000 pandas openpyxl",
        "# Ishga tushirish:                        python sync_1c_bridge.py",
        "",
        "import glob",
        "import os",
        "import ssl",
        "from datetime import date, datetime",
        "from urllib.parse import unquote, urlparse",
        "",
        "import pandas as pd",
        "import pg8000.dbapi as pg_dbapi",
        "",
        "# ============== SOZLAMALAR (O'ZINGIZNIKINI KIRITING) ==============",
        f"COMPANY_ID = {int(company_id)}",
        'SUPABASE_URL = "postgresql://postgres.LOYIHA_ID:PAROL@aws-0-REGION.pooler.supabase.com:5432/postgres"',
        'EXPORT_FOLDER = r"C:\\1C_Export"',
        "# ===================================================================",
        "",
        "",
        "def connect_supabase(db_url: str):",
        '    parsed = urlparse(db_url.replace("postgres://", "postgresql://", 1))',
        "    ssl_ctx = ssl.create_default_context()",
        "    ssl_ctx.check_hostname = False",
        "    ssl_ctx.verify_mode = ssl.CERT_NONE",
        "    return pg_dbapi.connect(",
        "        user=unquote(parsed.username),",
        '        password=unquote(parsed.password or ""),',
        "        host=parsed.hostname,",
        "        port=int(parsed.port or 5432),",
        '        database=(parsed.path or "/postgres").lstrip("/") or "postgres",',
        "        ssl_context=ssl_ctx,",
        "        timeout=15,",
        "    )",
        "",
        "",
        "def find_header_row(raw_df: pd.DataFrame) -> int:",
        '    keys = ("номенклатура", "товар", "выручка", "себестоимость", "количество", "mahsulot", "tushum", "tannarx")',
        "    best_idx, best_score = 0, -1",
        "    for idx in range(min(len(raw_df), 25)):",
        "        vals = [str(v).strip().lower() for v in raw_df.iloc[idx].tolist() if pd.notna(v)]",
        "        score = sum(1 for cell in vals if any(k in cell for k in keys))",
        "        if score > best_score:",
        "            best_idx, best_score = idx, score",
        "    return best_idx if best_score >= 2 else 0",
        "",
        "",
        "def sync_excel_folder():",
        '    files = sorted(glob.glob(os.path.join(EXPORT_FOLDER, "*.xlsx")), key=os.path.getmtime, reverse=True)',
        "    if not files:",
        '        print(f"Papkada .xlsx fayl topilmadi: {EXPORT_FOLDER}")',
        "        return",
        "",
        "    latest_file = files[0]",
        '    print(f"O\'qilmoqda: {latest_file}")',
        "    raw = pd.read_excel(latest_file, header=None)",
        "    hdr = find_header_row(raw)",
        "    df = raw.iloc[hdr + 1:].copy()",
        "    df.columns = [str(c).strip() for c in raw.iloc[hdr].tolist()]",
        '    df = df.dropna(how="all")',
        "    cols = {str(c).lower().strip(): c for c in df.columns}",
        "",
        "    def pick(keys):",
        "        for k in keys:",
        "            for cl, orig in cols.items():",
        "                if k in cl:",
        "                    return orig",
        "        return None",
        "",
        '    c_item = pick(["номенклатура", "товар", "mahsulot", "nomi"])',
        '    c_rev = pick(["выручка", "сумма продажи", "tushum", "savdo", "сумма"])',
        '    c_cogs = pick(["себестоимость", "tannarx"])',
        '    c_opex = pick(["доп. расходы", "расходы", "xarajat"])',
        '    c_qty = pick(["количество", "кол-во", "miqdor"])',
        '    c_date = pick(["дата", "sana"])',
        "",
        "    if not c_item or not c_rev:",
        '        print("Xato: Faylda mahsulot va tushum ustunlari topilmadi.")',
        "        return",
        "",
        "    rows = []",
        '    today_s = date.today().strftime("%Y-%m-%d")',
        "    for _, r in df.iterrows():",
        '        name = str(r[c_item]).strip() if pd.notna(r[c_item]) else ""',
        '        if not name or name.lower().startswith(("итого", "всего", "jami", "total")):',
        "            continue",
        '        rev = float(pd.to_numeric(r[c_rev], errors="coerce") or 0)',
        '        cogs = float(pd.to_numeric(r[c_cogs], errors="coerce") or 0) if c_cogs else 0.0',
        '        opex = float(pd.to_numeric(r[c_opex], errors="coerce") or 0) if c_opex else 0.0',
        '        qty = float(pd.to_numeric(r[c_qty], errors="coerce") or 1) if c_qty else 1.0',
        "        dt_s = str(r[c_date])[:10] if (c_date and pd.notna(r[c_date])) else today_s",
        "        if rev == 0 and cogs == 0:",
        "            continue",
        '        rows.append((COMPANY_ID, dt_s, "1C Avto", name, qty, rev, cogs, opex))',
        "",
        "    if not rows:",
        '        print("Yuklash uchun yaroqli qatorlar topilmadi.")',
        "        return",
        "",
        "    conn = connect_supabase(SUPABASE_URL)",
        "    try:",
        "        cur = conn.cursor()",
        '        cur.execute("DELETE FROM transactions WHERE company_id = %s", (COMPANY_ID,))',
        "        cur.executemany(",
        '            "INSERT INTO transactions (company_id, tx_date, category, item_name, qty, revenue, cogs, opex) "',
        '            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",',
        "            rows,",
        "        )",
        "        cur.execute(",
        '            "INSERT INTO onec_settings (company_id, last_sync_at, last_sync_status) VALUES (%s, %s, %s) "',
        '            "ON CONFLICT(company_id) DO UPDATE SET last_sync_at=excluded.last_sync_at, last_sync_status=excluded.last_sync_status",',
        '            (COMPANY_ID, datetime.now().strftime("%Y-%m-%d %H:%M"), f"Lokal ko\'prik: {len(rows)} ta savdo yuklandi"),',
        "        )",
        "        conn.commit()",
        '        print(f"TAYYOR! {len(rows)} ta savdo qatori Supabase bulutli bazasiga yuklandi.")',
        "    finally:",
        "        conn.close()",
        "",
        "",
        'if __name__ == "__main__":',
        '    if "LOYIHA_ID" in SUPABASE_URL:',
        '        print("DIQQAT: Avval skript ichidagi SUPABASE_URL qatoriga o\'z bazangiz havolasini yozing!")',
        "    else:",
        "        sync_excel_folder()",
    ]
    return "\n".join(lines) + "\n"

# =========================================================
# 5. YAGONA TAHLIL DVIGATELI (100% O'ZBEKCHA VA TUSHUNARLI)
# =========================================================
def compute_full_analysis(company: dict, tx_df: pd.DataFrame, debts_df: pd.DataFrame, inv_df: pd.DataFrame, prof: dict) -> dict:
    sector_norm = SOHALAR.get(company["sector"], SOHALAR["Savdo (Do'kon / Ulgurji)"])
    days = max(int(prof["davr_kun"]), 1)

    # --- 1. Foyda va Zarar ---
    if tx_df is not None and not tx_df.empty:
        tdf = tx_df.copy()
        for c in ("qty", "revenue", "cogs", "opex"):
            tdf[c] = pd.to_numeric(tdf[c], errors="coerce").fillna(0.0)
        tdf["foyda"] = tdf["revenue"] - tdf["cogs"] - tdf["opex"]
        rev = float(tdf["revenue"].sum())
        cogs = float(tdf["cogs"].sum())
        opex = float(tdf["opex"].sum())
    else:
        tdf = pd.DataFrame(columns=["tx_date", "category", "item_name", "qty", "revenue", "cogs", "opex", "foyda"])
        rev = cogs = opex = 0.0

    gross_profit = rev - cogs
    net_profit = rev - cogs - opex
    gross_margin = (gross_profit / rev * 100.0) if rev > 0 else 0.0
    net_margin = (net_profit / rev * 100.0) if rev > 0 else 0.0

    # --- 2. Qarzlar ---
    receivables = payables = overdue_rec = overdue_pay = 0.0
    if debts_df is not None and not debts_df.empty:
        ddf = debts_df.copy()
        ddf["amount"] = pd.to_numeric(ddf["amount"], errors="coerce").fillna(0.0)
        is_open = ~ddf["status"].astype(str).str.lower().str.contains("to'lan")
        is_rec = ddf["debt_type"].astype(str).str.lower().str.contains("bizga")
        is_pay = ~is_rec
        is_late = ddf["status"].astype(str).str.lower().str.contains("kechik")

        receivables = float(ddf.loc[is_open & is_rec, "amount"].sum())
        payables = float(ddf.loc[is_open & is_pay, "amount"].sum())
        overdue_rec = float(ddf.loc[is_open & is_rec & is_late, "amount"].sum())
        overdue_pay = float(ddf.loc[is_open & is_pay & is_late, "amount"].sum())
    else:
        ddf = pd.DataFrame(columns=["counterparty", "debt_type", "amount", "due_date", "status"])

    # --- 3. Ombor va Sotilmay qolgan tovarlar ---
    inv_val = dead_stock_val = 0.0
    dead_items = pd.DataFrame()
    if inv_df is not None and not inv_df.empty:
        idf = inv_df.copy()
        idf["qty"] = pd.to_numeric(idf["qty"], errors="coerce").fillna(0.0)
        idf["unit_cost"] = pd.to_numeric(idf["unit_cost"], errors="coerce").fillna(0.0)
        idf["jami_qiymat"] = idf["qty"] * idf["unit_cost"]
        last_dt = pd.to_datetime(idf["last_sale_date"], errors="coerce").fillna(pd.Timestamp.today())
        idf["yotgan_kun"] = (pd.Timestamp.today().normalize() - last_dt.dt.normalize()).dt.days.clip(lower=0)
        inv_val = float(idf["jami_qiymat"].sum())
        dead_mask = idf["yotgan_kun"] >= max(60, sector_norm["max_ombor_kun"])
        dead_items = idf.loc[dead_mask].sort_values("jami_qiymat", ascending=False)
        dead_stock_val = float(dead_items["jami_qiymat"].sum())
    else:
        idf = pd.DataFrame(columns=["item_name", "category", "qty", "unit_cost", "last_sale_date", "jami_qiymat", "yotgan_kun"])

    # --- 4. Pul aylanish tezligi (kunlarda) ---
    daily_rev = rev / days if rev > 0 else 0.0
    daily_cogs = cogs / days if cogs > 0 else (daily_rev * 0.7 if daily_rev > 0 else 0.0)
    ombor_kun = (inv_val / daily_cogs) if daily_cogs > 0 else 0.0
    qarz_olish_kun = (receivables / daily_rev) if daily_rev > 0 else 0.0
    qarz_berish_kun = (payables / daily_cogs) if daily_cogs > 0 else 0.0
    pul_aylanish_kun = ombor_kun + qarz_olish_kun - qarz_berish_kun

    # --- 5. Mahsulotlar reytingi (ABC-XYZ oddiy o'zbekchada) ---
    if not tdf.empty:
        prod_df = (
            tdf.groupby("item_name", as_index=False)
            .agg(
                miqdor=("qty", "sum"),
                tushum=("revenue", "sum"),
                tannarx=("cogs", "sum"),
                xarajat=("opex", "sum"),
                sof_foyda=("foyda", "sum"),
                sotuv_soni=("revenue", "count"),
                ortacha=("revenue", "mean"),
                tebranish=("revenue", "std"),
            )
            .sort_values("tushum", ascending=False)
            .reset_index(drop=True)
        )
        pos_rev = prod_df.loc[prod_df["tushum"] > 0, "tushum"].sum()
        prod_df["ulush_foiz"] = np.where(prod_df["tushum"] > 0, prod_df["tushum"] / pos_rev * 100.0, 0.0) if pos_rev > 0 else 0.0
        prod_df["jamlangan_foiz"] = prod_df["ulush_foiz"].cumsum()
        prev_cum = prod_df["jamlangan_foiz"].shift(1, fill_value=0.0)

        def _daraja(row, prev_c):
            if row["sof_foyda"] < 0:
                return "Zararli"
            if prev_c < 80.0:
                return "Asosiy (Top)"
            if prev_c < 95.0:
                return "O'rtacha"
            return "Zaif"

        prod_df["Daraja"] = [_daraja(r, prev_cum.iloc[i]) for i, r in prod_df.iterrows()]

        def _barqarorlik(row):
            if row["sotuv_soni"] < 2 or pd.isna(row["tebranish"]) or row["ortacha"] <= 0:
                return "Kam sotiladi"
            cv = (row["tebranish"] / row["ortacha"]) * 100.0
            if cv <= 15:
                return "Doimiy talab"
            if cv <= 35:
                return "O'zgaruvchan"
            return "Tartibsiz"

        prod_df["Talab holati"] = prod_df.apply(_barqarorlik, axis=1)

        def _tavsiya(row):
            if row["Daraja"] == "Zararli":
                return "Narxini oshiring yoki sotuvdan olib tashlang"
            if row["Daraja"] == "Asosiy (Top)":
                return "Omborda doim bo'lishi shart — asosiy daromad manbai"
            if row["Daraja"] == "O'rtacha":
                return "Muntazam nazorat qiling va aksiyalar bilan oshiring"
            return "Ortiqcha zaxira ushlamang, buyurtma asosida olib keling"

        prod_df["Maslahat"] = prod_df.apply(_tavsiya, axis=1)
    else:
        prod_df = pd.DataFrame(columns=["item_name", "miqdor", "tushum", "tannarx", "xarajat", "sof_foyda", "ulush_foiz", "jamlangan_foiz", "Daraja", "Talab holati", "Maslahat"])

    # --- 6. Zararsiz ishlash chegarasi ---
    var_ratio = (cogs / rev) if rev > 0 else 0.70
    cmr = 1.0 - var_ratio
    bep_rev = (opex / cmr) if cmr > 0 else float("inf")
    safety_amt = (rev - bep_rev) if np.isfinite(bep_rev) else -opex
    safety_pct = (safety_amt / rev * 100.0) if (rev > 0 and np.isfinite(bep_rev)) else 0.0

    # --- 7. Mijozlar, Jamoa va 5 yo'nalish bahosi (0-100) ---
    tot_c = max(int(prof["jami_mijozlar"]), 1)
    new_c = max(int(prof["yangi_mijozlar"]), 0)
    rep_c = min(max(int(prof["qayta_mijozlar"]), 0), tot_c)
    mkt = max(float(prof["reklama_xarajati"]), 0.0)
    lt_m = max(float(prof["mijoz_davomiyligi_oy"]), 1.0)

    qayta_foiz = rep_c / tot_c * 100.0
    mijoz_jalb_narxi = (mkt / new_c) if new_c > 0 else 0.0
    oylik_chek = (rev / tot_c) * (30.0 / days) if rev > 0 else 0.0
    mijoz_foydasi = oylik_chek * lt_m * max(gross_margin / 100.0, 0.1)
    foyda_reklama_nisbat = (mijoz_foydasi / mijoz_jalb_narxi) if mijoz_jalb_narxi > 0 else (3.5 if rev > 0 else 0.0)

    emp = max(int(prof["xodimlar_soni"]), 1)
    oylik_fondi = max(float(prof["oylik_fondi"]), 0.0)
    xodim_tushumi = rev / emp if rev > 0 else 0.0
    oylik_ulushi = (oylik_fondi / rev * 100.0) if rev > 0 else 0.0
    kadr_ketish = (max(int(prof["ketgan_xodimlar"]), 0) / emp) * 100.0

    # 5 ta yo'nalish ballari
    ball_moliya = clamp((50.0 + net_margin * 2.5 if rev > 0 else 30.0) - max(0.0, pul_aylanish_kun - 25.0) * 0.6)
    ball_mijoz = clamp((clamp(foyda_reklama_nisbat / 3.5 * 100.0) * 0.55) + (clamp(qayta_foiz / 55.0 * 100.0) * 0.45))
    ball_sifat = clamp((100.0 - float(prof["brak_qaytarilish"]) * 8.0) * 0.5 + clamp(float(prof["quvvat_bandligi"]) / 80.0 * 100.0) * 0.5)
    ball_jamoa = clamp((100.0 - max(0.0, oylik_ulushi - 22.0) * 2.0) * 0.45 + float(prof["reja_bajarilishi"]) * 0.35 + (100.0 - kadr_ketish * 4.5) * 0.20)
    ball_xavfsizlik = clamp((100.0 - max(0.0, float(prof["top3_mijoz_ulushi"]) - 25.0) * 1.4) * 0.5 + (100.0 - max(0.0, float(prof["asosiy_yetkazuvchi_ulushi"]) - 35.0) * 1.3) * 0.5)

    ballar = {
        "Moliya va foyda": round(ball_moliya, 1),
        "Mijozlar va sotuv": round(ball_mijoz, 1),
        "Sifat va ish jarayoni": round(ball_sifat, 1),
        "Jamoa samaradorligi": round(ball_jamoa, 1),
        "Xavfsizlik va barqarorlik": round(ball_xavfsizlik, 1),
    }
    umumiy_ball = round(
        ball_moliya * 0.28 + ball_mijoz * 0.22 + ball_sifat * 0.18 + ball_jamoa * 0.17 + ball_xavfsizlik * 0.15,
        1,
    )

    if umumiy_ball >= 80:
        holat_matni, holat_turi = "Barqaror va sog'lom biznes", "good"
    elif umumiy_ball >= 62:
        holat_matni, holat_turi = "Yaxshi, lekin yaxshilash kerak bo'lgan joylar bor", "warn"
    else:
        holat_matni, holat_turi = "Diqqat! Muhim muammolarni tezroq hal qilish kerak", "bad"

    # --- 8. Muammolar va Aniq Yechimlar ---
    curr = company["currency"]
    muammolar = []

    if rev > 0 and net_margin < sector_norm["min_marja"]:
        if gross_margin < 22.0:
            sabab = f"Sotuv narxi bilan tannarx orasidagi farq kichik ({gross_margin:.1f}%)."
            yechim = "Eng kam foyda berayotgan mahsulotlar narxini 5–8% ga oshiring yoki arzonroq yetkazib beruvchi toping."
            samara = rev * 0.04
        else:
            sabab = f"Asosiy daromad yaxshi ({gross_margin:.1f}%), lekin boshqa xarajatlar foydani yeb qo'ymoqda."
            yechim = "Ijara, ma'muriy va keraksiz oylik xarajatlarni kamida 12% ga qisqartiring."
            samara = opex * 0.12
        muammolar.append({
            "daraja": "Yuqori" if net_profit < 0 else "O'rta",
            "bolim": "Foyda va xarajat",
            "muammo": f"Sof foyda ulushi past ({net_margin:.1f}%, me'yor kamida {sector_norm['min_marja']:.0f}%)",
            "sabab": sabab,
            "yechim": yechim,
            "samara_summa": samara,
            "samara_matn": f"+{fmt_pul(samara, curr)} qo'shimcha sof foyda",
            "bosqich": "1-oy (Shoshilinch)",
        })

    zararli_soni = int((prod_df["sof_foyda"] < 0).sum()) if not prod_df.empty else 0
    if zararli_soni > 0:
        zarar_jami = abs(float(prod_df.loc[prod_df["sof_foyda"] < 0, "sof_foyda"].sum()))
        nomlar = ", ".join(prod_df.loc[prod_df["sof_foyda"] < 0, "item_name"].head(3).tolist())
        muammolar.append({
            "daraja": "Yuqori",
            "bolim": "Mahsulotlar",
            "muammo": f"{zararli_soni} ta mahsulot zarar keltirmoqda ({nomlar})",
            "sabab": "Bu tovarlarni sotishdan tushgan pul ularning tannarxi va xarajatini qoplamayapti.",
            "yechim": "Ushbu mahsulotlar narxini qayta hisoblang yoki sotuvdan chiqarib tashlang.",
            "samara_summa": zarar_jami,
            "samara_matn": f"+{fmt_pul(zarar_jami, curr)} zararning oldi olinadi",
            "bosqich": "1-oy (Shoshilinch)",
        })

    if overdue_rec > 0:
        muammolar.append({
            "daraja": "Yuqori",
            "bolim": "Qarzlar va pul",
            "muammo": f"Mijozlardan {fmt_pul(overdue_rec, curr)} miqdorida muddati o'tgan qarz bor",
            "sabab": "To'lov muddatlari qat'iy nazorat qilinmagan va oldindan to'lov olinmagan.",
            "yechim": "Qarzdorlar bilan shu hafta bog'lanib to'lov grafigi tuzing; yangi savdolarda kamida 30% oldindan to'lov joriy qiling.",
            "samara_summa": overdue_rec * 0.7,
            "samara_matn": f"+{fmt_pul(overdue_rec * 0.7, curr)} naqd pul kassaga qaytadi",
            "bosqich": "1-oy (Shoshilinch)",
        })

    if dead_stock_val > 0:
        muammolar.append({
            "daraja": "O'rta",
            "bolim": "Ombor",
            "muammo": f"Omborda {len(dead_items)} turdagi tovar uzoq vaqtdan beri sotilmay yotibdi",
            "sabab": f"{fmt_pul(dead_stock_val, curr)} pulingiz omborda harakatsiz qolib ketgan.",
            "yechim": "Bu tovarlarga 15–25% chegirma yoki boshqa tovar bilan birga aksiya qilib naqd pulga aylantiring.",
            "samara_summa": dead_stock_val * 0.8,
            "samara_matn": f"+{fmt_pul(dead_stock_val * 0.8, curr)} naqd pul aylanmaga qaytadi",
            "bosqich": "1-oy (Shoshilinch)",
        })

    if rev > 0 and oylik_ulushi > 28.0:
        ortiqcha = max(oylik_fondi - rev * 0.24, 0.0)
        muammolar.append({
            "daraja": "O'rta",
            "bolim": "Jamoa va oylik",
            "muammo": f"Ish haqi xarajati jami savdoning {oylik_ulushi:.1f}% ini tashkil etmoqda",
            "sabab": f"Har bir xodimga to'g'ri keladigan savdo ({fmt_pul(xodim_tushumi, curr)}) oylik yukini qoplash uchun yetarli emas.",
            "yechim": "Oylikning 30% qismini aniq savdo va bajarilgan ish natijasiga (bonusga) bog'lab qo'ying.",
            "samara_summa": ortiqcha * 0.5,
            "samara_matn": f"+{fmt_pul(ortiqcha * 0.5, curr)} samaradorlik oshishi",
            "bosqich": "2-oy (Tartibga solish)",
        })

    if float(prof["brak_qaytarilish"]) > 3.0 and rev > 0:
        brak_zarar = rev * (float(prof["brak_qaytarilish"]) / 100.0)
        muammolar.append({
            "daraja": "O'rta",
            "bolim": "Sifat nazorati",
            "muammo": f"Qaytarilgan yoki nuqsonli mahsulotlar ulushi yuqori ({prof['brak_qaytarilish']:.1f}%)",
            "sabab": f"Sifat tekshiruvi sustligi tufayli taxminan {fmt_pul(brak_zarar, curr)} yo'qotilmoqda.",
            "yechim": "Mijozga topshirishdan oldin oddiy 5 bandli sifat tekshiruv varag'ini majburiy qiling.",
            "samara_summa": brak_zarar * 0.6,
            "samara_matn": f"+{fmt_pul(brak_zarar * 0.6, curr)} tejaladi",
            "bosqich": "2-oy (Tartibga solish)",
        })

    if mijoz_jalb_narxi > 0 and foyda_reklama_nisbat < 3.0:
        muammolar.append({
            "daraja": "O'rta",
            "bolim": "Mijozlar va reklama",
            "muammo": f"Reklama o'zini sekin oqlayapti (1 so'mga {foyda_reklama_nisbat:.1f} so'm qaytmoqda)",
            "sabab": f"1 ta yangi mijoz jalb qilish {fmt_pul(mijoz_jalb_narxi, curr)} ga tushmoqda, qayta xarid esa {qayta_foiz:.0f}%.",
            "yechim": "Natija bermayotgan reklamani to'xtating va eski mijozlarga Telegram/SMS orqali qayta taklif yuboring.",
            "samara_summa": mkt * 0.25,
            "samara_matn": f"+{fmt_pul(mkt * 0.25, curr)} reklama tejami",
            "bosqich": "2-oy (Tartibga solish)",
        })

    if float(prof["top3_mijoz_ulushi"]) > 45.0 and rev > 0:
        xavf_pul = rev * (float(prof["top3_mijoz_ulushi"]) / 100.0) / 3.0
        muammolar.append({
            "daraja": "O'rta",
            "bolim": "Biznes xavfsizligi",
            "muammo": f"Savdoning {prof['top3_mijoz_ulushi']:.0f}% i bor-yo'g'i 3 ta mijozga bog'lanib qolgan",
            "sabab": f"Agar ulardan bittasi ketsa, tushumingiz birdan ~{fmt_pul(xavf_pul, curr)} ga tushib ketadi.",
            "yechim": "Yangi o'rta mijozlarni ko'paytiring — bitta mijoz ulushi 15% dan oshmasligiga harakat qiling.",
            "samara_summa": xavf_pul,
            "samara_matn": f"{fmt_pul(xavf_pul, curr)} lik tushumni xavfdan himoyalash",
            "bosqich": "3-oy (Rivojlanish)",
        })

    if not muammolar:
        muammolar.append({
            "daraja": "Past",
            "bolim": "O'sish imkoniyati",
            "muammo": "Jiddiy muammo topilmadi — korxona barqaror ishlamoqda",
            "sabab": "Asosiy moliyaviy va ichki ko'rsatkichlar me'yorida.",
            "yechim": "Eng foydali mahsulotlar zaxirasini ko'paytiring va yangi savdo kanallarini oching.",
            "samara_summa": rev * 0.15,
            "samara_matn": f"+{fmt_pul(rev * 0.15, curr)} qo'shimcha o'sish imkoniyati",
            "bosqich": "3-oy (Rivojlanish)",
        })

    order_map = {"Yuqori": 0, "O'rta": 1, "Past": 2}
    muammolar.sort(key=lambda x: (order_map.get(x["daraja"], 3), -x["samara_summa"]))

    # --- 9. 12 oylik 3-ssenariyli prognoz ---
    oylik_koeff = 30.0 / days
    m_rev = rev * oylik_koeff
    m_opex = opex * oylik_koeff
    m_var_ratio = var_ratio

    fc_rows = []
    for oy in range(1, 13):
        ramp = min(1.0, oy / 4.0)
        yomon = (m_rev * (0.975 ** (oy - 1))) * (1.0 - min(m_var_ratio + 0.03, 0.96)) - m_opex * (1.015 ** (oy - 1))
        ortacha = (m_rev * (1.02 ** (oy - 1))) * (1.0 - m_var_ratio) - m_opex * (1.008 ** (oy - 1))
        yaxshi = (m_rev * (1.045 ** (oy - 1))) * (1.0 - max(0.10, m_var_ratio - 0.035 * ramp)) - m_opex * (1.0 - 0.08 * ramp) * (1.005 ** (oy - 1))
        fc_rows.append({
            "Oy": f"{oy}-oy",
            "Yomon holat": yomon,
            "Hozirgi holat": ortacha,
            "Reja bajarilganda": yaxshi,
        })
    forecast_df = pd.DataFrame(fc_rows)

    # Kassa 30 kunlik prognozi
    cash_now = float(company["cash_balance"])
    expected_cash_30 = cash_now + (net_profit * oylik_koeff) + (receivables * 0.6) - payables

    return {
        "tdf": tdf,
        "ddf": ddf,
        "idf": idf,
        "prod_df": prod_df,
        "dead_items": dead_items,
        "forecast_df": forecast_df,
        "rev": rev,
        "cogs": cogs,
        "opex": opex,
        "gross_profit": gross_profit,
        "net_profit": net_profit,
        "gross_margin": gross_margin,
        "net_margin": net_margin,
        "receivables": receivables,
        "payables": payables,
        "overdue_rec": overdue_rec,
        "overdue_pay": overdue_pay,
        "inv_val": inv_val,
        "dead_stock_val": dead_stock_val,
        "ombor_kun": ombor_kun,
        "qarz_olish_kun": qarz_olish_kun,
        "qarz_berish_kun": qarz_berish_kun,
        "pul_aylanish_kun": pul_aylanish_kun,
        "bep_rev": bep_rev,
        "safety_amt": safety_amt,
        "safety_pct": safety_pct,
        "var_ratio": var_ratio,
        "qayta_foiz": qayta_foiz,
        "mijoz_jalb_narxi": mijoz_jalb_narxi,
        "foyda_reklama_nisbat": foyda_reklama_nisbat,
        "xodim_tushumi": xodim_tushumi,
        "oylik_ulushi": oylik_ulushi,
        "ballar": ballar,
        "umumiy_ball": umumiy_ball,
        "holat_matni": holat_matni,
        "holat_turi": holat_turi,
        "muammolar": muammolar,
        "cash_now": cash_now,
        "expected_cash_30": expected_cash_30,
        "sector_norm": sector_norm,
    }


# =========================================================
# 6. TAYYOR PDF VA EXCEL HISOBOTLAR
# =========================================================
def _pdf_safe(text) -> str:
    if text is None:
        return ""
    s = str(text)
    for k, v in {"‘": "'", "’": "'", "ʻ": "'", "ʼ": "'", "—": "-", "–": "-", "…": "...", "«": '"', "»": '"'}.items():
        s = s.replace(k, v)
    s = s.encode("latin-1", "ignore").decode("latin-1")
    return re.sub(r"\s+", " ", s).strip()


def build_pdf_report(company: dict, res: dict) -> bytes:
    if not FPDF_AVAILABLE:
        raise RuntimeError("PDF yaratish uchun requirements.txt faylida fpdf2 bo'lishi kerak.")
    curr = company["currency"]
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    usable_w = pdf.w - pdf.l_margin - pdf.r_margin

    # Sarlavha
    pdf.set_fill_color(30, 58, 138)
    pdf.rect(0, 0, 210, 30, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 15)
    pdf.set_xy(12, 7)
    pdf.cell(0, 8, _pdf_safe("BIZNES TAHLIL VA RIVOJLANISH HISOBOTI"), ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_xy(12, 17)
    pdf.cell(0, 6, _pdf_safe(f"Korxona: {company['name']}  |  Soha: {company['sector']}  |  Sana: {date.today()}"), ln=True)

    pdf.ln(14)
    pdf.set_text_color(15, 23, 42)

    # 1. Asosiy raqamlar
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(0, 8, _pdf_safe("1. Asosiy Moliyaviy Natijalar"), ln=True)
    pdf.set_text_color(15, 23, 42)

    rows = [
        ("Jami savdo (Tushum)", fmt_pul(res["rev"], curr)),
        ("Mahsulot tannarxi", fmt_pul(res["cogs"], curr)),
        ("Boshqa xarajatlar", fmt_pul(res["opex"], curr)),
        ("Sof foyda", fmt_pul(res["net_profit"], curr)),
        ("Sof foyda ulushi", f"{res['net_margin']:.1f}%"),
        ("Kassadagi pul", fmt_pul(res["cash_now"], curr)),
        ("Biznes sog'lomlik bahosi", f"{res['umumiy_ball']:.1f} / 100"),
    ]
    for idx, (lbl, val) in enumerate(rows):
        if idx % 2 == 0:
            pdf.set_fill_color(241, 245, 249)
        else:
            pdf.set_fill_color(255, 255, 255)
        is_bold = lbl in ("Sof foyda", "Biznes sog'lomlik bahosi")
        pdf.set_font("Helvetica", "B" if is_bold else "", 10)
        pdf.cell(110, 7, _pdf_safe(lbl), border=1, fill=True)
        pdf.cell(75, 7, _pdf_safe(val), border=1, align="R", fill=True, ln=True)

    pdf.ln(6)

    # 2. 5 yo'nalish bahosi
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(0, 8, _pdf_safe("2. Korxonaning 5 Yo'nalish Bo'yicha Bahosi"), ln=True)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "", 10)
    for k, v in res["ballar"].items():
        pdf.cell(110, 6.5, _pdf_safe(k), border=1)
        pdf.cell(75, 6.5, _pdf_safe(f"{v:.1f} / 100"), border=1, align="R", ln=True)

    pdf.ln(6)

    # 3. Asosiy muammolar va yechimlar
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(0, 8, _pdf_safe("3. Aniqlangan Muammolar va Yechimlar"), ln=True)
    pdf.set_text_color(15, 23, 42)

    for i, m in enumerate(res["muammolar"][:6], start=1):
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", 10)
        pdf.multi_cell(usable_w, 6, _pdf_safe(f"{i}. [{m['bosqich']}] {m['muammo']}"))
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "", 9.5)
        pdf.multi_cell(usable_w, 5.5, _pdf_safe(f"   Sababi: {m['sabab']}"))
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(usable_w, 5.5, _pdf_safe(f"   Yechim: {m['yechim']} ({m['samara_matn']})"))
        pdf.ln(2)

    out = pdf.output(dest="S")
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")


def build_excel_report(company: dict, res: dict) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        summary = pd.DataFrame([
            {"Ko'rsatkich": "Korxona nomi", "Qiymat": company["name"]},
            {"Ko'rsatkich": "Faoliyat sohasi", "Qiymat": company["sector"]},
            {"Ko'rsatkich": "Jami savdo", "Qiymat": res["rev"]},
            {"Ko'rsatkich": "Mahsulot tannarxi", "Qiymat": res["cogs"]},
            {"Ko'rsatkich": "Boshqa xarajatlar", "Qiymat": res["opex"]},
            {"Ko'rsatkich": "Sof foyda", "Qiymat": res["net_profit"]},
            {"Ko'rsatkich": "Sof foyda ulushi (%)", "Qiymat": round(res["net_margin"], 1)},
            {"Ko'rsatkich": "Biznes bahosi (0-100)", "Qiymat": res["umumiy_ball"]},
        ])
        summary.to_excel(writer, sheet_name="Umumiy_Xulosa", index=False)
        if not res["prod_df"].empty:
            res["prod_df"][["item_name", "miqdor", "tushum", "sof_foyda", "Daraja", "Talab holati", "Maslahat"]].rename(
                columns={"item_name": "Mahsulot", "miqdor": "Miqdor", "tushum": "Savdo", "sof_foyda": "Sof foyda"}
            ).to_excel(writer, sheet_name="Mahsulotlar_Tahlili", index=False)
        pd.DataFrame(res["muammolar"])[["bosqich", "daraja", "bolim", "muammo", "sabab", "yechim", "samara_matn"]].rename(
            columns={
                "bosqich": "Bosqich", "daraja": "Muhimlik", "bolim": "Bo'lim",
                "muammo": "Muammo", "sabab": "Sababi", "yechim": "Yechim", "samara_matn": "Kutilayotgan samara"
            }
        ).to_excel(writer, sheet_name="Muammolar_va_Reja", index=False)
        res["forecast_df"].to_excel(writer, sheet_name="12_Oylik_Prognoz", index=False)
    return buf.getvalue()


# =========================================================
# 7. INTERFEYS YORDAMCHI KOMPONENTLARI VA KIRISH EKRANI
# =========================================================
def render_kpi_card(label: str, value: str, note: str, tone: str = "muted"):
    tone_cls = {"good": "kpi-good", "warn": "kpi-warn", "bad": "kpi-bad"}.get(tone, "kpi-muted")
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-note {tone_cls}">{note}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_issue_card(idx: int, item: dict):
    cls = "issue-high" if item["daraja"] == "Yuqori" else ("issue-mid" if item["daraja"] == "O'rta" else "issue-low")
    badge = "🔴 Muhim" if item["daraja"] == "Yuqori" else ("🟠 O'rtacha" if item["daraja"] == "O'rta" else "🟢 Tavsiya")
    st.markdown(
        f"""
        <div class="issue-card {cls}">
            <div style="font-size:0.82rem; color:#64748B; font-weight:600; margin-bottom:4px;">
                {badge} &nbsp;•&nbsp; {item['bolim']} &nbsp;•&nbsp; {item['bosqich']}
            </div>
            <div style="font-size:1.05rem; font-weight:700; color:#0F172A; margin-bottom:6px;">
                {idx}. {item['muammo']}
            </div>
            <div style="font-size:0.92rem; color:#334155; margin-bottom:4px;">
                <b>Nega bunday bo'ldi?</b> {item['sabab']}
            </div>
            <div style="font-size:0.92rem; color:#1E3A8A; margin-bottom:6px;">
                <b>Nima qilish kerak?</b> {item['yechim']}
            </div>
            <div style="font-size:0.86rem; font-weight:700; color:#15803D;">
                Kutilayotgan foyda: {item['samara_matn']}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_db_status_badge():
    if _is_postgres():
        st.markdown('<div class="db-pill db-cloud">☁️ Bulutli baza: Supabase (Faol)</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="db-pill db-local">💾 Vaqtinchalik baza (SQLite)</div>', unsafe_allow_html=True)
        if _DB_RUNTIME.get("error"):
            with st.expander("⚠️ Supabase ulanish xatosi"):
                st.caption(_DB_RUNTIME["error"])


def render_auth_screen():
    """Shaxsiy kabinetga kirish, ro'yxatdan o'tish va alohida mehmon rejimi ekrani."""
    _, center, _ = st.columns([1, 1.45, 1])
    with center:
        st.markdown(
            """
            <div class="auth-hero">
                <h1>📊 Biznes Yordamchi</h1>
                <p>Korxonangizning shaxsiy moliyaviy tahlil va 360° diagnostika kabineti</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        render_db_status_badge()

        tab_login, tab_reg = st.tabs(["🔑 Shaxsiy kabinetga kirish", "📝 Ro'yxatdan o'tish"])

        with tab_login:
            with st.form("login_form"):
                l_user = st.text_input("Login", placeholder="Masalan: sardor2026")
                l_pass = st.text_input("Parol", type="password", placeholder="Parolingizni kiriting")
                if st.form_submit_button("Kirish", type="primary", use_container_width=True):
                    ok, msg, user = authenticate_user(l_user, l_pass)
                    if ok:
                        st.session_state["current_user"] = user
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

        with tab_reg:
            with st.form("register_form"):
                r_name = st.text_input("Ism va familiyangiz", placeholder="Masalan: Sardor Karimov")
                r_user = st.text_input("Yangi login (lotin harflarida)", placeholder="Masalan: sardor2026")
                r_pass1 = st.text_input("Parol o'ylab toping", type="password", placeholder="Kamida 4 ta belgi")
                r_pass2 = st.text_input("Parolni takrorlang", type="password", placeholder="Parolni qayta yozing")
                if st.form_submit_button("Ro'yxatdan o'tish va kirish", type="primary", use_container_width=True):
                    if r_pass1 != r_pass2:
                        st.error("Parollar bir-biriga mos kelmadi.")
                    else:
                        ok, msg, user = register_user(r_user, r_name, r_pass1)
                        if ok:
                            ensure_default_company(user["id"])
                            st.session_state["current_user"] = user
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)

        st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown("**👀 Avval sinab ko'rmoqchimisiz?**")
            st.caption(
                "Mehmon rejimida siz uchun alohida toza namuna korxona ochiladi — "
                "boshqa foydalanuvchilar ma'lumotlari aralashmaydi."
            )
            if st.button("✨ Ro'yxatdan o'tmasdan sinab ko'rish (Mehmon rejimi)", use_container_width=True):
                st.session_state["current_user"] = create_guest_session_user()
                st.rerun()

        st.caption("🔒 Har bir foydalanuvchining korxona va moliyaviy raqamlari faqat uning shaxsiy kabinetida ko'rinadi.")


# =========================================================
# 8. ASOSIY ILOVA OQIMI
# =========================================================
def main():
    init_db()

    # Foydalanuvchi tizimga kirmagan bo'lsa — Kirish ekranini ko'rsatamiz
    user = st.session_state.get("current_user")
    if not user:
        render_auth_screen()
        return

    user_id = int(user["id"])
    is_guest = bool(user.get("is_guest", 0))

    ensure_default_company(user_id)
    companies = list_companies(user_id)

    # --- CHAP TOMONDAGI SODDA MENYU (SIDEBAR) ---
    with st.sidebar:
        st.markdown("## 📊 Biznes Yordamchi")

        role_label = "Vaqtinchalik mehmon rejimi" if is_guest else f"Login: @{user['username']}"
        st.markdown(
            f"""
            <div class="user-badge">
                <p class="user-badge-name">👤 {user['full_name']}</p>
                <p class="user-badge-sub">{role_label}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        render_db_status_badge()

        if is_guest:
            st.info("Ma'lumotlaringiz doimiy saqlanishi uchun chiqib ro'yxatdan o'ting.")

        menu = st.radio(
            "Bo'limni tanlang:",
            options=[
                "🏠 Bosh sahifa",
                "📥 Ma'lumot kiritish",
                "📊 Savdo va Mahsulotlar",
                "💰 Pul, Qarz va Ombor",
                "🩺 Muammolar, Reja va Hisobot",
                "🔌 1C Integratsiya",
            ],
            label_visibility="collapsed",
        )

        st.divider()
        st.markdown("**🏢 Korxonangiz**")
        comp_labels = {f"{c['name']}": c for c in companies}
        selected_name = st.selectbox("Korxona tanlash", list(comp_labels.keys()), label_visibility="collapsed")
        company = comp_labels[selected_name]
        st.caption(f"Soha: {company['sector']}")

        new_cash = st.number_input(
            f"Hozir kassadagi pul ({company['currency']})",
            min_value=0.0,
            value=float(company["cash_balance"]),
            step=1_000_000.0,
            format="%.0f",
        )
        if abs(new_cash - float(company["cash_balance"])) > 0.01:
            update_company_cash(company["id"], user_id, new_cash)
            company["cash_balance"] = new_cash

        with st.expander("➕ Yangi korxona qo'shish"):
            with st.form("add_comp_form", clear_on_submit=True):
                c_name = st.text_input("Korxona nomi", placeholder="Masalan: Baraka Savdo")
                c_sector = st.selectbox("Faoliyat sohasi", list(SOHALAR.keys()))
                c_curr = st.selectbox("Valyuta", ["so'm", "USD", "RUB"])
                c_cash = st.number_input("Boshlang'ich kassa", min_value=0.0, value=0.0, step=1_000_000.0)
                if st.form_submit_button("Qo'shish", use_container_width=True, type="primary"):
                    ok, msg = create_company(user_id, c_name, c_sector, c_curr, c_cash)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

        if len(companies) > 1:
            with st.expander("🗑️ Korxonani o'chirish"):
                st.warning(f"'{company['name']}' va uning barcha ma'lumotlari o'chadi.")
                if st.button("Ha, o'chirish", use_container_width=True):
                    delete_company(company["id"], user_id)
                    st.rerun()

        st.divider()
        if not is_guest:
            with st.expander("🔑 Parolni o'zgartirish"):
                with st.form("change_pw_form", clear_on_submit=True):
                    old_p = st.text_input("Joriy parol", type="password")
                    new_p1 = st.text_input("Yangi parol", type="password")
                    new_p2 = st.text_input("Yangi parolni tasdiqlang", type="password")
                    if st.form_submit_button("Yangilash", use_container_width=True):
                        if new_p1 != new_p2:
                            st.error("Yangi parollar mos kelmadi.")
                        else:
                            ok, msg = change_user_password(user_id, old_p, new_p1)
                            if ok:
                                st.success(msg)
                            else:
                                st.error(msg)

        if st.button("🚪 Kabinetdan chiqish", use_container_width=True):
            st.session_state.pop("current_user", None)
            st.rerun()

    # Ma'lumotlarni bitta ulanishda tezkor yuklash va hisoblash
    tx_df, debts_df, inv_df, prof = load_company_bundle(company["id"])
    res = compute_full_analysis(company, tx_df, debts_df, inv_df, prof)
    curr = company["currency"]

    # Yuqori tushunarli sarlavha
    st.markdown(
        f"""
        <div class="hero-card">
            <div class="hero-title">{company['name']} — {menu.split(' ', 1)[1]}</div>
            <div class="hero-sub">Soha: {company['sector']} &nbsp;|&nbsp; Umumiy holat: {res['holat_matni']} ({res['umumiy_ball']:.0f}/100 ball)</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # =====================================================
    # 1-BO'LIM: BOSH SAHIFA (ENG MUHIM NARSALAR 1 EKRANDA)
    # =====================================================
    if menu == "🏠 Bosh sahifa":
        if tx_df.empty:
            st.markdown(
                """
                <div class="hint-box">
                    <b>👋 Shaxsiy kabinetingizga xush kelibsiz! Boshlash juda oson — atigi 2 ta qadam:</b><br>
                    1. Tizim qanday ishlashini darhol ko'rish uchun pastdagi <b>"Namuna ma'lumot bilan sinab ko'rish"</b> tugmasini bosing.<br>
                    2. O'zingizning raqamlaringizni kiritish uchun chap menyudan <b>"📥 Ma'lumot kiritish"</b> bo'limiga o'ting.
                </div>
                """,
                unsafe_allow_html=True,
            )
            b1, _ = st.columns([1, 2])
            if b1.button("✨ Namuna ma'lumot bilan sinab ko'rish", type="primary", use_container_width=True):
                load_demo_data(company["id"])
                st.success("Namuna ma'lumotlar yuklandi!")
                st.rerun()
            st.stop()

        # 4 ta asosiy karta
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            render_kpi_card("Jami savdo (Tushum)", fmt_pul(res["rev"], curr), f"{len(tx_df)} ta savdo qatori", "muted")
        with c2:
            foyda_tone = "good" if res["net_profit"] > 0 else "bad"
            render_kpi_card("Sof foyda", fmt_pul(res["net_profit"], curr), f"Savdoning {res['net_margin']:.1f}% i foyda", foyda_tone)
        with c3:
            kassa_tone = "good" if res["expected_cash_30"] >= 0 else "bad"
            kassa_izoh = "30 kundan keyin ham pul yetarli" if res["expected_cash_30"] >= 0 else "30 kunda pul yetishmasligi xavfi bor!"
            render_kpi_card("Kassadagi pul", fmt_pul(res["cash_now"], curr), kassa_izoh, kassa_tone)
        with c4:
            render_kpi_card("Biznes bahosi", f"{res['umumiy_ball']:.0f} / 100 ball", res["holat_matni"], res["holat_turi"])

        st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

        # Oddiy grafik + Top 3 muammo yonma-yon
        left, right = st.columns([1.2, 1])
        with left:
            st.subheader("📈 Pul qayerga ketyapti?")
            fig = go.Figure(
                go.Bar(
                    x=["Jami savdo", "Tannarx", "Boshqa xarajat", "Sof foyda"],
                    y=[res["rev"], res["cogs"], res["opex"], res["net_profit"]],
                    marker_color=["#2563EB", "#64748B", "#D97706", "#16A34A" if res["net_profit"] >= 0 else "#DC2626"],
                    text=[fmt_pul(v, "") for v in [res["rev"], res["cogs"], res["opex"], res["net_profit"]]],
                    textposition="outside",
                )
            )
            fig.update_layout(
                height=340,
                margin=dict(l=10, r=10, t=20, b=20),
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
                yaxis_title=curr,
            )
            st.plotly_chart(fig, use_container_width=True)

        with right:
            st.subheader("🚨 Eng muhim 3 ta masala")
            for idx, m in enumerate(res["muammolar"][:3], start=1):
                render_issue_card(idx, m)

        st.caption("Batafsil jadvallar va grafiklarni ko'rish uchun chap menyudan kerakli bo'limni tanlang.")

    # =====================================================
    # 2-BO'LIM: MA'LUMOT KIRITISH (EXCEL + QO'LDA + PROFIL)
    # =====================================================
    elif menu == "📥 Ma'lumot kiritish":
        t_excel, t_manual, t_prof = st.tabs([
            "📂 Excel yuklash (Eng oson)",
            "✍️ Jadvalda qo'lda kiritish",
            "🏢 Mijozlar, Jamoa va Sifat",
        ])

        with t_excel:
            st.markdown(
                """
                <div class="hint-box">
                    <b>Excel orqali yuklash tartibi:</b> Avval tayyor shablonni yuklab olib to'ldiring, so'ng shu yerga tashlang.
                    Bo'sh qatorlar yoki to'ldirilmagan kataklar bo'lsa ham tizim o'zi tozalab xatosiz qabul qiladi.
                </div>
                """,
                unsafe_allow_html=True,
            )
            col_dl, col_demo = st.columns(2)
            col_dl.download_button(
                "⬇️ Tayyor Excel shablonini yuklab olish",
                data=build_excel_template(),
                file_name="biznes_shablon.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
            if col_demo.button("✨ Tayyor namuna ma'lumotlarni yuklash", use_container_width=True):
                load_demo_data(company["id"])
                st.success("Namuna ma'lumotlar yuklandi! Endi 'Bosh sahifa'ga o'ting.")
                st.rerun()

            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            uploaded = st.file_uploader("Excel faylingizni (.xlsx) tanlang:", type=["xlsx", "xls"])
            mode = st.radio(
                "Yuklanganda eski ma'lumotlar nima bo'lsin?",
                ["Eskisini yangisiga almashtirish", "Eskisining ustiga qo'shish (faqat savdo)"],
                horizontal=True,
            )
            if uploaded is not None:
                if st.button("📥 Faylni o'qish va saqlash", type="primary"):
                    try:
                        parsed = parse_uploaded_excel(uploaded.getvalue())
                        if parsed["tx"].empty and parsed["debts"].empty and parsed["inv"].empty:
                            st.warning("Fayl ichidan mos ma'lumot topilmadi. Yuqoridagi shablondan foydalanib ko'ring.")
                        else:
                            if not parsed["tx"].empty:
                                if mode.startswith("Eskisini"):
                                    replace_transactions(company["id"], parsed["tx"])
                                else:
                                    append_transactions(company["id"], parsed["tx"])
                            if not parsed["debts"].empty:
                                replace_debts(company["id"], parsed["debts"])
                            if not parsed["inv"].empty:
                                replace_inventory(company["id"], parsed["inv"])
                            st.success("Muvaffaqiyatli yuklandi! " + " ".join(parsed["messages"]))
                            st.rerun()
                    except Exception as exc:
                        st.error(f"Faylni o'qishda xatolik: {exc}")

        with t_manual:
            st.caption("Quyidagi jadvallarda Excel kabi to'g'ridan-to'g'ri yozishingiz, yangi qator (+) qo'shishingiz va saqlashingiz mumkin.")
            m1, m2, m3 = st.tabs(["Savdo ro'yxati", "Qarzlar ro'yxati", "Ombor ro'yxati"])

            with m1:
                edit_tx = tx_df[["tx_date", "category", "item_name", "qty", "revenue", "cogs", "opex"]].copy() if not tx_df.empty else pd.DataFrame(
                    columns=["tx_date", "category", "item_name", "qty", "revenue", "cogs", "opex"]
                )
                edit_tx.columns = ["Sana", "Bo'lim", "Mahsulot nomi", "Miqdor", "Tushum", "Tannarx", "Boshqa xarajat"]
                edited_tx = st.data_editor(edit_tx, num_rows="dynamic", use_container_width=True, key="ed_tx")
                if st.button("💾 Savdo jadvalini saqlash", type="primary"):
                    save_df = edited_tx.rename(columns={
                        "Sana": "tx_date", "Bo'lim": "category", "Mahsulot nomi": "item_name",
                        "Miqdor": "qty", "Tushum": "revenue", "Tannarx": "cogs", "Boshqa xarajat": "opex"
                    })
                    replace_transactions(company["id"], save_df)
                    st.success("Savdo ma'lumotlari saqlandi!")
                    st.rerun()

            with m2:
                edit_d = debts_df[["counterparty", "debt_type", "amount", "due_date", "status"]].copy() if not debts_df.empty else pd.DataFrame(
                    columns=["counterparty", "debt_type", "amount", "due_date", "status"]
                )
                edit_d.columns = ["Hamkor nomi", "Qarz turi", "Summa", "To'lov muddati", "Holati"]
                edited_d = st.data_editor(
                    edit_d,
                    num_rows="dynamic",
                    use_container_width=True,
                    column_config={
                        "Qarz turi": st.column_config.SelectboxColumn(options=["Bizga qarzdor", "Bizning qarzimiz"]),
                        "Holati": st.column_config.SelectboxColumn(options=["Muddatida", "Kechikkan", "To'langan"]),
                    },
                    key="ed_debts",
                )
                if st.button("💾 Qarzlar jadvalini saqlash", type="primary"):
                    save_d = edited_d.rename(columns={
                        "Hamkor nomi": "counterparty", "Qarz turi": "debt_type",
                        "Summa": "amount", "To'lov muddati": "due_date", "Holati": "status"
                    })
                    replace_debts(company["id"], save_d)
                    st.success("Qarzlar saqlandi!")
                    st.rerun()

            with m3:
                edit_i = inv_df[["item_name", "category", "qty", "unit_cost", "last_sale_date"]].copy() if not inv_df.empty else pd.DataFrame(
                    columns=["item_name", "category", "qty", "unit_cost", "last_sale_date"]
                )
                edit_i.columns = ["Mahsulot nomi", "Bo'lim", "Qoldiq soni", "Birlik tannarxi", "Oxirgi sotilgan sana"]
                edited_i = st.data_editor(edit_i, num_rows="dynamic", use_container_width=True, key="ed_inv")
                if st.button("💾 Ombor jadvalini saqlash", type="primary"):
                    save_i = edited_i.rename(columns={
                        "Mahsulot nomi": "item_name", "Bo'lim": "category",
                        "Qoldiq soni": "qty", "Birlik tannarxi": "unit_cost", "Oxirgi sotilgan sana": "last_sale_date"
                    })
                    replace_inventory(company["id"], save_i)
                    st.success("Ombor ma'lumotlari saqlandi!")
                    st.rerun()

        with t_prof:
            st.caption("Bu oddiy savollarga javob bersangiz, tizim faqat pulingizni emas, jamoa, mijozlar va xavfsizlikni ham aniq baholab beradi.")
            with st.form("profile_form"):
                st.markdown("#### 👥 Mijozlar va Reklama")
                p1, p2, p3, p4 = st.columns(4)
                davr = p1.number_input("Tahlil davri (necha kun?)", 7, 365, int(prof["davr_kun"]))
                j_mijoz = p2.number_input("Jami mijozlar soni", 1, 100000, int(prof["jami_mijozlar"]))
                y_mijoz = p3.number_input("Yangi kelgan mijozlar", 0, 100000, int(prof["yangi_mijozlar"]))
                q_mijoz = p4.number_input("Qayta xarid qilganlar", 0, 100000, int(prof["qayta_mijozlar"]))

                p5, p6, p7 = st.columns(3)
                rek = p5.number_input(f"Reklama xarajati ({curr})", 0.0, value=float(prof["reklama_xarajati"]), step=500_000.0)
                davom = p6.number_input("Mijoz o'rtacha necha oy xarid qiladi?", 1.0, 120.0, float(prof["mijoz_davomiyligi_oy"]))
                top3 = p7.slider("Eng yirik 3 ta mijoz savdoning necha % ini oladi?", 0, 100, int(prof["top3_mijoz_ulushi"]))

                st.markdown("#### 🧑‍💼 Xodimlar va Ish sifati")
                h1, h2, h3, h4 = st.columns(4)
                xodim = h1.number_input("Xodimlar soni", 1, 10000, int(prof["xodimlar_soni"]))
                oylik = h2.number_input(f"Jami oylik fondi ({curr})", 0.0, value=float(prof["oylik_fondi"]), step=1_000_000.0)
                ketgan = h3.number_input("Ishdan ketgan xodimlar", 0, 1000, int(prof["ketgan_xodimlar"]))
                reja = h4.slider("Jamoa oylik rejani necha % bajardi?", 0, 100, int(prof["reja_bajarilishi"]))

                o1, o2, o3 = st.columns(3)
                brak = o1.number_input("Qaytarilish / nuqson foizi (%)", 0.0, 100.0, float(prof["brak_qaytarilish"]), step=0.5)
                band = o2.slider("Ish quvvati necha % band?", 0, 100, int(prof["quvvat_bandligi"]))
                yetkaz = o3.slider("Asosiy yetkazib beruvchi ulushi (%)", 0, 100, int(prof["asosiy_yetkazuvchi_ulushi"]))

                if st.form_submit_button("💾 Ma'lumotlarni saqlash", type="primary"):
                    save_profile(company["id"], {
                        "davr_kun": davr, "jami_mijozlar": j_mijoz, "yangi_mijozlar": y_mijoz,
                        "qayta_mijozlar": q_mijoz, "reklama_xarajati": rek, "mijoz_davomiyligi_oy": davom,
                        "top3_mijoz_ulushi": top3, "xodimlar_soni": xodim, "oylik_fondi": oylik,
                        "ketgan_xodimlar": ketgan, "reja_bajarilishi": reja, "brak_qaytarilish": brak,
                        "bajarilish_vaqti_kun": float(prof["bajarilish_vaqti_kun"]),
                        "quvvat_bandligi": band, "asosiy_yetkazuvchi_ulushi": yetkaz,
                    })
                    st.success("Korxona ko'rsatkichlari yangilandi!")
                    st.rerun()

    # =====================================================
    # 3-BO'LIM: SAVDO VA MAHSULOTLAR
    # =====================================================
    elif menu == "📊 Savdo va Mahsulotlar":
        if tx_df.empty:
            st.info("Avval '📥 Ma'lumot kiritish' bo'limidan savdo ma'lumotlarini yuklang.")
            st.stop()

        s1, s2, s3 = st.tabs([
            "🏆 Eng foydali va zararli mahsulotlar",
            "⚖️ Zararsiz ishlash chegarasi",
            "📦 Bo'limlar bo'yicha tahlil",
        ])

        with s1:
            prod = res["prod_df"]
            k1, k2, k3 = st.columns(3)
            k1.metric("Asosiy (Top) mahsulotlar", f"{int((prod['Daraja'] == 'Asosiy (Top)').sum())} ta", help="Tushumning 80% ini beruvchi eng muhim tovarlar")
            mid_weak_cnt = int(prod["Daraja"].isin(["O'rtacha", "Zaif"]).sum())
            k2.metric("O'rtacha va zaif mahsulotlar", f"{mid_weak_cnt} ta")
            k3.metric("Zarar keltirayotganlar", f"{int((prod['Daraja'] == 'Zararli').sum())} ta")

            fig_p = go.Figure()
            fig_p.add_bar(
                x=prod["item_name"],
                y=prod["tushum"],
                name="Savdo (Tushum)",
                marker_color="#2563EB",
            )
            fig_p.add_bar(
                x=prod["item_name"],
                y=prod["sof_foyda"],
                name="Sof foyda",
                marker_color=["#16A34A" if v >= 0 else "#DC2626" for v in prod["sof_foyda"]],
            )
            fig_p.update_layout(
                title="Mahsulotlar bo'yicha Savdo va Sof Foyda",
                barmode="group",
                height=380,
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
                legend=dict(orientation="h", y=1.12),
            )
            st.plotly_chart(fig_p, use_container_width=True)

            show_prod = prod[["item_name", "miqdor", "tushum", "sof_foyda", "Daraja", "Talab holati", "Maslahat"]].rename(
                columns={"item_name": "Mahsulot", "miqdor": "Sotilgan soni", "tushum": f"Savdo ({curr})", "sof_foyda": f"Sof foyda ({curr})"}
            )
            st.dataframe(show_prod, use_container_width=True, hide_index=True)

        with s2:
            st.markdown(
                """
                <div class="hint-box">
                    <b>Bu nima?</b> Korxonangiz zarar qilmasligi uchun kamida qancha savdo qilishi kerakligini ko'rsatadi.
                    Pastdagi raqamlarni o'zgartirib, xarajat oshsa yoki kamaysa nima bo'lishini tekshirib ko'ring.
                </div>
                """,
                unsafe_allow_html=True,
            )
            sl1, sl2 = st.columns(2)
            doimiy = sl1.number_input(f"Doimiy xarajatlar — ijara, oylik ({curr})", 0.0, value=float(res["opex"]), step=500_000.0)
            tannarx_foiz = sl2.slider("Tannarx savdoning necha % ini oladi?", 5, 95, int(clamp(res["var_ratio"] * 100, 5, 95)))

            cmr = 1.0 - (tannarx_foiz / 100.0)
            bep = (doimiy / cmr) if cmr > 0 else float("inf")
            zaxira = res["rev"] - bep if np.isfinite(bep) else -doimiy

            b1, b2, b3 = st.columns(3)
            b1.metric("Minimal kerakli savdo", fmt_pul(bep, curr) if np.isfinite(bep) else "Hisoblanmadi")
            b2.metric("Hozirgi savdongiz", fmt_pul(res["rev"], curr))
            b3.metric("Xavfsizlik zaxirasi", fmt_pul(zaxira, curr), help="Savdo shuncha tushsa ham hali zarar qilmaysiz")

            if np.isfinite(bep) and bep > 0:
                max_x = max(res["rev"], bep) * 1.35
                x_v = np.linspace(0, max_x, 40)
                y_cost = doimiy + x_v * (tannarx_foiz / 100.0)
                fig_b = go.Figure()
                fig_b.add_scatter(x=x_v, y=x_v, name="Savdo (Tushum)", line=dict(color="#16A34A", width=3))
                fig_b.add_scatter(x=x_v, y=y_cost, name="Jami xarajat", line=dict(color="#DC2626", width=3))
                fig_b.add_scatter(
                    x=[bep], y=[bep], mode="markers+text", name="Zararsizlik nuqtasi",
                    text=[f"Chegara: {fmt_pul(bep, curr)}"], textposition="top left",
                    marker=dict(size=12, color="#1E3A8A", symbol="diamond"),
                )
                fig_b.update_layout(
                    height=380, xaxis_title=f"Savdo hajmi ({curr})", yaxis_title=f"Summa ({curr})",
                    plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", legend=dict(orientation="h", y=1.12)
                )
                st.plotly_chart(fig_b, use_container_width=True)

        with s3:
            grp = res["tdf"].groupby("category", as_index=False).agg(
                Savdo=("revenue", "sum"),
                Tannarx=("cogs", "sum"),
                Xarajat=("opex", "sum"),
                Sof_foyda=("foyda", "sum"),
            ).sort_values("Savdo", ascending=False)
            fig_g = go.Figure(
                go.Bar(
                    x=grp["category"], y=grp["Sof_foyda"],
                    marker_color=["#16A34A" if v >= 0 else "#DC2626" for v in grp["Sof_foyda"]],
                    text=[fmt_pul(v, "") for v in grp["Sof_foyda"]], textposition="outside",
                )
            )
            fig_g.update_layout(title="Bo'limlar bo'yicha Sof Foyda", height=360, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF")
            st.plotly_chart(fig_g, use_container_width=True)
            st.dataframe(grp.rename(columns={"category": "Bo'lim", "Sof_foyda": "Sof foyda"}), use_container_width=True, hide_index=True)

    # =====================================================
    # 4-BO'LIM: PUL, QARZ VA OMBOR
    # =====================================================
    elif menu == "💰 Pul, Qarz va Ombor":
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Bizga qarzdorlar", fmt_pul(res["receivables"], curr), delta=f"Kechikkan: {fmt_pul(res['overdue_rec'], curr)}" if res["overdue_rec"] > 0 else "Hammasi muddatida", delta_color="inverse" if res["overdue_rec"] > 0 else "normal")
        q2.metric("Bizning qarzlarimiz", fmt_pul(res["payables"], curr))
        q3.metric("Ombordagi tovar qiymati", fmt_pul(res["inv_val"], curr))
        q4.metric("Pul aylanish vaqti", f"{res['pul_aylanish_kun']:.0f} kun", help="Tovarga tikilgan pul o'rtacha necha kunda naqd bo'lib qaytadi")

        st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        p_tab1, p_tab2, p_tab3 = st.tabs(["🔄 Pul qayerda to'xtab qolyapti?", "📋 Qarzlar nazorati", "📦 Ombor va sotilmagan tovarlar"])

        with p_tab1:
            st.caption("Tovar omborda qancha uzoq yotsa va mijozlar qarzni qancha kech to'lasa, kassangizda naqd pul shuncha kamayadi.")
            fig_ccc = go.Figure(
                go.Bar(
                    x=["Tovar omborda yotishi", "Mijozdan qarz yig'ish", "Yetkazib beruvchiga kechiktirish", "Jami pul qaytish vaqti"],
                    y=[res["ombor_kun"], res["qarz_olish_kun"], -res["qarz_berish_kun"], res["pul_aylanish_kun"]],
                    marker_color=["#2563EB", "#D97706", "#16A34A", "#DC2626" if res["pul_aylanish_kun"] > 35 else "#1E3A8A"],
                    text=[f"{v:.0f} kun" for v in [res["ombor_kun"], res["qarz_olish_kun"], -res["qarz_berish_kun"], res["pul_aylanish_kun"]]],
                    textposition="outside",
                )
            )
            fig_ccc.update_layout(height=360, yaxis_title="Kunlar", plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF")
            st.plotly_chart(fig_ccc, use_container_width=True)

        with p_tab2:
            if res["ddf"].empty:
                st.info("Hozircha qarzlar kiritilmagan.")
            else:
                show_d = res["ddf"][["counterparty", "debt_type", "amount", "due_date", "status"]].rename(
                    columns={"counterparty": "Hamkor", "debt_type": "Qarz turi", "amount": f"Summa ({curr})", "due_date": "To'lov muddati", "status": "Holati"}
                )
                st.dataframe(show_d, use_container_width=True, hide_index=True)

        with p_tab3:
            if res["idf"].empty:
                st.info("Hozircha ombor ma'lumotlari kiritilmagan.")
            else:
                if not res["dead_items"].empty:
                    st.warning(f"Diqqat! Omborda {len(res['dead_items'])} ta tovar uzoq vaqtdan beri sotilmay yotibdi (jami {fmt_pul(res['dead_stock_val'], curr)}).")
                show_i = res["idf"][["item_name", "category", "qty", "unit_cost", "jami_qiymat", "yotgan_kun"]].rename(
                    columns={
                        "item_name": "Mahsulot", "category": "Bo'lim", "qty": "Qoldiq",
                        "unit_cost": "Birlik tannarxi", "jami_qiymat": f"Jami qiymat ({curr})", "yotgan_kun": "Necha kundan beri sotilmadi"
                    }
                )
                st.dataframe(show_i, use_container_width=True, hide_index=True)

    # =====================================================
    # 5-BO'LIM: MUAMMOLAR, REJA, PROGNOZ VA HISOBOT
    # =====================================================
    elif menu == "🩺 Muammolar, Reja va Hisobot":
        r1, r2, r3, r4 = st.tabs([
            "🎯 Biznes bahosi va Muammolar",
            "🗺️ 3 Oylik Harakatlar Rejasi",
            "📈 Kelgusi 12 Oylik Prognoz",
            "📄 Tayyor Hisobot (PDF / Excel)",
        ])

        with r1:
            col_rad, col_tbl = st.columns([1.2, 1])
            with col_rad:
                cats = list(res["ballar"].keys())
                vals = list(res["ballar"].values())
                fig_rad = go.Figure()
                fig_rad.add_trace(go.Scatterpolar(r=vals + [vals[0]], theta=cats + [cats[0]], fill="toself", name="Sizning korxonangiz", line=dict(color="#1E3A8A", width=2.5), fillcolor="rgba(37,99,235,0.22)"))
                fig_rad.add_trace(go.Scatterpolar(r=[80] * (len(cats) + 1), theta=cats + [cats[0]], name="Yaxshi daraja (80)", line=dict(color="#16A34A", dash="dash")))
                fig_rad.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 100])), height=360, margin=dict(l=40, r=40, t=30, b=30), legend=dict(orientation="h", y=-0.12))
                st.plotly_chart(fig_rad, use_container_width=True)

            with col_tbl:
                st.subheader(f"Umumiy baho: {res['umumiy_ball']:.0f} / 100")
                b_df = pd.DataFrame([
                    {"Yo'nalish": k, "Ball": v, "Izoh": "Yaxshi" if v >= 75 else ("Yaxshilash kerak" if v >= 55 else "Zaif joy!")}
                    for k, v in res["ballar"].items()
                ])
                st.dataframe(b_df, use_container_width=True, hide_index=True)

            st.subheader("🔍 Aniqlangan muammolar va aniq yechimlar")
            for idx, m in enumerate(res["muammolar"], start=1):
                render_issue_card(idx, m)

        with r2:
            st.caption("Barcha muammolar muhimligiga qarab 3 oyga bo'lib berildi — birinchi oyda eng shoshilinch ishlardan boshlang.")
            c30, c60, c90 = st.columns(3)
            stages = [
                ("1-oy (Shoshilinch)", c30, "🚨 1-oy: Tezkor natija"),
                ("2-oy (Tartibga solish)", c60, "🔧 2-oy: Tizimni sozlash"),
                ("3-oy (Rivojlanish)", c90, "🚀 3-oy: Barqaror o'sish"),
            ]
            for key, col_box, title in stages:
                with col_box:
                    st.markdown(f"### {title}")
                    items = [x for x in res["muammolar"] if x["bosqich"] == key]
                    if not items:
                        st.info("Bu bosqichda shoshilinch muammo yo'q.")
                    for item in items:
                        with st.container(border=True):
                            st.markdown(f"**{item['bolim']}:** {item['muammo']}")
                            st.write(item["yechim"])
                            st.caption(f"Kutilayotgan foyda: {item['samara_matn']}")

        with r3:
            if res["rev"] <= 0:
                st.info("Prognoz ko'rish uchun avval savdo ma'lumotlarini kiriting.")
            else:
                fc = res["forecast_df"]
                f1, f2, f3 = st.columns(3)
                f1.metric("Hozirgi holatda (1 yilda)", fmt_pul(fc["Hozirgi holat"].sum(), curr))
                f2.metric("Reja bajarilganda (1 yilda)", fmt_pul(fc["Reja bajarilganda"].sum(), curr), delta=fmt_pul(fc["Reja bajarilganda"].sum() - fc["Hozirgi holat"].sum(), curr))
                f3.metric("Yomon holatda (ehtiyot chorasi)", fmt_pul(fc["Yomon holat"].sum(), curr))

                fig_f = go.Figure()
                fig_f.add_scatter(x=fc["Oy"], y=fc["Reja bajarilganda"], name="Reja bajarilganda (Yaxshi)", mode="lines+markers", line=dict(color="#16A34A", width=3))
                fig_f.add_scatter(x=fc["Oy"], y=fc["Hozirgi holat"], name="Hozirgi holat (O'rtacha)", mode="lines+markers", line=dict(color="#2563EB", width=2.5))
                fig_f.add_scatter(x=fc["Oy"], y=fc["Yomon holat"], name="Yomon holat (Bozor tushsa)", mode="lines+markers", line=dict(color="#DC2626", dash="dash"))
                fig_f.add_hline(y=0, line_dash="dot", line_color="#64748B")
                fig_f.update_layout(title="Kelgusi 12 oyda oylik sof foyda qanday o'zgaradi?", height=400, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", legend=dict(orientation="h", y=1.12))
                st.plotly_chart(fig_f, use_container_width=True)

        with r4:
            st.markdown(
                """
                <div class="hint-box">
                    Rahbar, hamkor yoki investorlarga ko'rsatish uchun barcha natijalar, baholar va yechimlar jamlangan tayyor hisobotni bir tugma bilan yuklab oling.
                </div>
                """,
                unsafe_allow_html=True,
            )
            dl1, dl2 = st.columns(2)
            safe_fn = re.sub(r"[^A-Za-z0-9_-]", "_", company["name"])
            with dl1:
                if FPDF_AVAILABLE:
                    pdf_data = build_pdf_report(company, res)
                    st.download_button(
                        "📄 Tayyor PDF hisobotni yuklab olish",
                        data=pdf_data,
                        file_name=f"{safe_fn}_hisobot.pdf",
                        mime="application/pdf",
                        type="primary",
                        use_container_width=True,
                    )
                else:
                    st.warning("PDF uchun GitHub'dagi requirements.txt faylida 'fpdf2' bo'lishi kerak.")
            with dl2:
                xl_data = build_excel_report(company, res)
                st.download_button(
                    "📊 To'liq Excel hisobotni yuklab olish",
                    data=xl_data,
                    file_name=f"{safe_fn}_tahlil.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )


    # =====================================================
    # 6-BO'LIM: 1C INTEGRATSIYA (SMART IMPORT + ODATA + KO'PRIK)
    # =====================================================
    elif menu == "🔌 1C Integratsiya":
        onec_cfg = load_onec_settings(company["id"])

        if onec_cfg.get("last_sync_at"):
            st.success(f"Oxirgi 1C sinxronizatsiya: **{onec_cfg['last_sync_at']}** — {onec_cfg.get('last_sync_status', '')}")

        tab_1c_file, tab_1c_odata, tab_1c_bridge = st.tabs([
            "📄 1C Hisobotini Yuklash (Eng oson)",
            "🌐 Jonli 1C OData Ulanish",
            "💻 Lokal 1C uchun Avto-Ko'prik",
        ])

        # --- TAB 1: 1C SMART EXCEL IMPORT ---
        with tab_1c_file:
            st.markdown(
                """
                <div class="hint-box">
                    <b>1C:Buxgalteriya 8.3, 1C:UT va 1UZ uchun tayyor aqlli yuklash:</b>
                    1C dan chiqarilgan hisobotni (<i>Валовая прибыль, Продажи, Взаиморасчеты / ОСВ, Остатки товаров</i>)
                    tahrirlamasdan to'g'ridan-to'g'ri yuklang. Tizim tepasidagi 1C shapkasini, ruscha/o'zbekcha ustunlarni,
                    Debet/Kredit ustunlarini va pastdagi <i>Итого</i> qatorlarini o'zi ajratib tozalaydi.
                </div>
                """,
                unsafe_allow_html=True,
            )

            sc1, sc2 = st.columns([1.2, 1])
            sc1.download_button(
                "⬇️ 1C formatidagi namuna hisobotni yuklab olish (.xlsx)",
                data=build_1c_sample_excel(),
                file_name="1C_namuna_hisobot.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                help="1C da qanday ko'rinishda chiqishini ko'rish va darhol sinab ko'rish uchun tayyor 3 varaqli fayl",
            )
            report_hint_lbl = sc2.selectbox(
                "Hisobot turi",
                [
                    "Avtomatik aniqlash (tavsiya etiladi)",
                    "Faqat Savdo (Валовая прибыль / Продажи)",
                    "Faqat Qarzlar (Взаиморасчеты / ОСВ)",
                    "Faqat Ombor (Остатки товаров)",
                ],
                label_visibility="collapsed",
            )
            hint_map = {
                "Avtomatik aniqlash (tavsiya etiladi)": "auto",
                "Faqat Savdo (Валовая прибыль / Продажи)": "sales",
                "Faqat Qarzlar (Взаиморасчеты / ОСВ)": "debts",
                "Faqat Ombor (Остатки товаров)": "inv",
            }

            onec_file = st.file_uploader("1C dan chiqarilgan Excel faylini (.xlsx) yuklang:", type=["xlsx", "xls"], key="onec_uploader")
            onec_mode = st.radio(
                "Savdo ma'lumotlari qanday saqlansin?",
                ["Eskisini yangisiga almashtirish", "Eskisining ustiga qo'shish (faqat savdo)"],
                horizontal=True,
                key="onec_import_mode",
            )

            if onec_file is not None:
                try:
                    parsed_1c = parse_1c_smart_excel(onec_file.getvalue(), report_hint=hint_map[report_hint_lbl])
                    if not parsed_1c["messages"]:
                        st.warning(
                            "Fayl ichidan 1C savdo, qarz yoki ombor ustunlari topilmadi. "
                            "Yuqoridagi '1C formatidagi namuna hisobot'ni ochib ustun nomlarini solishtiring."
                        )
                    else:
                        st.info("Aniqlangan ma'lumotlar: " + " | ".join(parsed_1c["messages"]))

                        p_cols = st.columns(3)
                        p_cols[0].metric("Topilgan savdo qatorlari", f"{len(parsed_1c['tx'])} ta")
                        p_cols[1].metric("Topilgan qarz qatorlari", f"{len(parsed_1c['debts'])} ta")
                        p_cols[2].metric("Topilgan ombor tovarlari", f"{len(parsed_1c['inv'])} ta")

                        with st.expander("👀 Saqlashdan oldin o'qilgan ma'lumotlarni ko'rish"):
                            if not parsed_1c["tx"].empty:
                                st.markdown("**Savdo (birinchi 10 qator):**")
                                st.dataframe(parsed_1c["tx"].head(10), use_container_width=True, hide_index=True)
                            if not parsed_1c["debts"].empty:
                                st.markdown("**Qarzlar:**")
                                st.dataframe(parsed_1c["debts"].head(10), use_container_width=True, hide_index=True)
                            if not parsed_1c["inv"].empty:
                                st.markdown("**Ombor:**")
                                st.dataframe(parsed_1c["inv"].head(10), use_container_width=True, hide_index=True)

                        if st.button("📥 1C ma'lumotlarini bazaga saqlash", type="primary", use_container_width=True):
                            if not parsed_1c["tx"].empty:
                                if onec_mode.startswith("Eskisini"):
                                    replace_transactions(company["id"], parsed_1c["tx"])
                                else:
                                    append_transactions(company["id"], parsed_1c["tx"])
                            if not parsed_1c["debts"].empty:
                                replace_debts(company["id"], parsed_1c["debts"])
                            if not parsed_1c["inv"].empty:
                                replace_inventory(company["id"], parsed_1c["inv"])

                            onec_cfg["last_sync_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                            onec_cfg["last_sync_status"] = "1C Excel: " + "; ".join(parsed_1c["messages"])
                            save_onec_settings(company["id"], onec_cfg)
                            st.success("1C ma'lumotlari saqlandi! Endi 'Bosh sahifa' va tahlil bo'limlarini ko'rishingiz mumkin.")
                            st.rerun()
                except ImportError:
                    st.error("Eski .xls formati o'qilmadi. Iltimos, faylni Excel'da .xlsx formatida qayta saqlab yuklang.")
                except Exception as exc:
                    st.error(f"1C faylini o'qishda xatolik: {exc}")

        # --- TAB 2: JONLI 1C ODATA API ---
        with tab_1c_odata:
            st.markdown(
                """
                <div class="hint-box">
                    <b>Jonli OData ulanish (1C:Fresh yoki veb-serverga chiqarilgan 1C 8.3 uchun):</b>
                    1C bazangizda OData interfeysi yoqilgan bo'lsa, quyida server manzili, login va parolni saqlang —
                    keyin har safar 1 tugma bilan savdo, qarz va omborni avtomatik tortib olasiz.
                </div>
                """,
                unsafe_allow_html=True,
            )

            preset_names = list(ONEC_PRESETS.keys())
            cur_preset = onec_cfg.get("config_type", preset_names[0])
            if cur_preset not in preset_names:
                cur_preset = preset_names[0]

            selected_preset = st.selectbox("1C konfiguratsiyasi", preset_names, index=preset_names.index(cur_preset))
            preset_vals = ONEC_PRESETS[selected_preset]

            with st.form("onec_odata_form"):
                o_url = st.text_input(
                    "1C OData server manzili",
                    value=onec_cfg.get("odata_url", ""),
                    placeholder="Masalan: https://1c.korxonam.uz/buh/odata/standard.odata",
                )
                oc1, oc2 = st.columns(2)
                o_user = oc1.text_input("1C Login (OData foydalanuvchisi)", value=onec_cfg.get("odata_user", ""), placeholder="Masalan: odata_user")
                o_pass = oc2.text_input("1C Parol", value=onec_cfg.get("odata_pass", ""), type="password")

                with st.expander("⚙️ OData jadval nomlari (ixtiyoriy — avtomatik to'ldirilgan)"):
                    def_s = onec_cfg["sales_entity"] if selected_preset == cur_preset and onec_cfg.get("sales_entity") else preset_vals["sales_entity"]
                    def_i = onec_cfg["inv_entity"] if selected_preset == cur_preset and onec_cfg.get("inv_entity") else preset_vals["inv_entity"]
                    def_d = onec_cfg["debts_entity"] if selected_preset == cur_preset and onec_cfg.get("debts_entity") else preset_vals["debts_entity"]

                    s_ent = st.text_input("Savdo obyekti (Document / Register)", value=def_s)
                    d_ent = st.text_input("Qarzlar obyekti (Взаиморасчеты)", value=def_d)
                    i_ent = st.text_input("Ombor obyekti (Остатки товаров)", value=def_i)

                if st.form_submit_button("💾 1C ulanish sozlamalarini saqlash", type="primary"):
                    onec_cfg.update({
                        "config_type": selected_preset,
                        "odata_url": o_url.strip(),
                        "odata_user": o_user.strip(),
                        "odata_pass": o_pass,
                        "sales_entity": s_ent.strip(),
                        "debts_entity": d_ent.strip(),
                        "inv_entity": i_ent.strip(),
                    })
                    save_onec_settings(company["id"], onec_cfg)
                    st.success("1C ulanish sozlamalari saqlandi!")
                    st.rerun()

            days_sync = st.slider("Necha kunlik savdo hujjatlarini tortib olish?", 7, 180, 30, 1)
            btn_test, btn_sync = st.columns(2)

            if btn_test.button("🔍 1C serverga ulanishni tekshirish", use_container_width=True):
                if not onec_cfg.get("odata_url"):
                    st.warning("Avval yuqorida 1C OData manzilini kiritib saqlang.")
                else:
                    with st.spinner("1C serveri tekshirilmoqda..."):
                        ok_t, msg_t, ents = test_1c_odata_connection(
                            onec_cfg["odata_url"], onec_cfg["odata_user"], onec_cfg["odata_pass"]
                        )
                    if ok_t:
                        st.success(msg_t)
                        if ents:
                            with st.expander(f"1C bazasida topilgan obyektlar ({len(ents)} ta)"):
                                st.write(", ".join(ents[:60]))
                    else:
                        st.error(msg_t)

            if btn_sync.button("🔄 1C dan ma'lumotlarni hozir tortish", type="primary", use_container_width=True):
                if not onec_cfg.get("odata_url"):
                    st.warning("Avval yuqorida 1C OData manzilini kiritib saqlang.")
                else:
                    with st.spinner("1C bazasidan savdo, qarz va ombor tortilmoqda..."):
                        sync_res = sync_from_1c_odata(
                            onec_cfg["odata_url"],
                            onec_cfg["odata_user"],
                            onec_cfg["odata_pass"],
                            onec_cfg["sales_entity"],
                            onec_cfg["inv_entity"],
                            onec_cfg["debts_entity"],
                            days_back=days_sync,
                        )
                    if sync_res["errors"]:
                        for err in sync_res["errors"]:
                            st.error(err)
                    saved_any = False
                    if not sync_res["tx"].empty:
                        replace_transactions(company["id"], sync_res["tx"])
                        saved_any = True
                    if not sync_res["debts"].empty:
                        replace_debts(company["id"], sync_res["debts"])
                        saved_any = True
                    if not sync_res["inv"].empty:
                        replace_inventory(company["id"], sync_res["inv"])
                        saved_any = True

                    if saved_any:
                        onec_cfg["last_sync_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                        onec_cfg["last_sync_status"] = "OData: " + "; ".join(sync_res["messages"])
                        save_onec_settings(company["id"], onec_cfg)
                        st.success("Sinxronizatsiya yakunlandi! " + " ".join(sync_res["messages"]))
                        st.rerun()
                    elif not sync_res["errors"]:
                        st.info("Ulanish muvaffaqiyatli, lekin tanlangan davrda yangi yozuvlar topilmadi.")

        # --- TAB 3: LOKAL 1C UCHUN AVTO-KO'PRIK ---
        with tab_1c_bridge:
            st.markdown(
                """
                <div class="hint-box">
                    <b>1C faqat ofis kompyuterida (internetsiz) tursa-chi?</b>
                    Unda 1C bazangizni internetga ochish shart emas! Pastdagi tayyor <b>Avto-Ko'prik</b> skriptini
                    ofis kompyuteriga yuklab qo'ysangiz, u <code>C:\\1C_Export</code> papkasiga saqlangan 1C fayllarini
                    avtomatik ravishda to'g'ridan-to'g'ri sizning bulutli <b>Supabase</b> bazangizga uzatib turadi.
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown(
                f"""
                **Ushbu korxona uchun sozlash (3 qadam):**
                1. Pastdagi **`sync_1c_bridge.py`** faylini yuklab oling (korxonangiz ID raqami `{company['id']}` ichiga avtomatik yozilgan).
                2. Fayl ichidagi `SUPABASE_URL` qatoriga Streamlit Secrets'dagi bazangiz havolasini qo'ying.
                3. Ofis kompyuterida 1 marta `pip install pg8000 pandas openpyxl` bajaring va Windows **Task Scheduler** orqali har kuni soat 19:00 da ishga tushadigan qilib qo'ying.
                """
            )
            bridge_code = build_local_1c_bridge_script(company["id"], company["name"])
            st.download_button(
                "⬇️ Tayyor Lokal 1C Ko'prik skriptini yuklab olish (sync_1c_bridge.py)",
                data=bridge_code.encode("utf-8"),
                file_name=f"sync_1c_bridge_{company['id']}.py",
                mime="text/x-python",
                type="primary",
                use_container_width=True,
            )
            with st.expander("👁️ Skript kodini ko'rish"):
                st.code(bridge_code, language="python")


if __name__ == "__main__":
    main()
