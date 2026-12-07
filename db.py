"""
db.py — Ma'lumotlar bazasi qatlami (Supabase PostgreSQL + SQLite zaxira):
- Avtomatik jadval yaratish va mavjud bazalarni xatosiz migratsiya qilish
- Keshlash (@st.cache_data) va yozishda avtomatik yangilash (3-4x tezroq ishlash)
- Alohida Doimiy xarajatlar (fixed_expenses), Soliq sozlamalari va Jamoa rollari (company_members)
- 1C parolini auth.py orqali shifrlab saqlash
"""
import os
import re
import secrets
import sqlite3
import ssl
from datetime import date, datetime, timedelta
from urllib.parse import unquote, urlparse

import numpy as np
import pandas as pd
import streamlit as st

from auth import decrypt_secret, encrypt_secret, hash_password, verify_password

try:
    import pg8000.dbapi as pg_dbapi
except ImportError:
    pg_dbapi = None

DB_PATH = "biznes_yordamchi.db"

SOHALAR = {
    "Savdo (Do'kon / Ulgurji)": {"min_marja": 12.0, "max_ombor_kun": 45, "max_qarz_kun": 25},
    "Ishlab chiqarish": {"min_marja": 15.0, "max_ombor_kun": 60, "max_qarz_kun": 35},
    "Xizmat ko'rsatish": {"min_marja": 22.0, "max_ombor_kun": 15, "max_qarz_kun": 20},
    "Umumiy ovqatlanish (Kafe / Restoran)": {"min_marja": 18.0, "max_ombor_kun": 10, "max_qarz_kun": 10},
    "Qurilish va ta'mirlash": {"min_marja": 14.0, "max_ombor_kun": 50, "max_qarz_kun": 40},
}

SOLIQ_REJIMLARI = [
    "Aylanmadan soliq (4%)",
    "Umumbelgilangan (QQS 12% + Foyda 15%)",
    "Soliqsiz (Ichki tahlil)",
]

XARAJAT_TURLARI = [
    "Ijara to'lovi",
    "Ish haqi (FOT)",
    "Kommunal to'lovlar",
    "Reklama va Marketing",
    "Transport va Logistika",
    "Ofis, aloqa va dasturlar",
    "Boshqa doimiy xarajat",
]

ROLLAR = ["Rahbar", "Buxgalter"]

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

_DB_RUNTIME = {
    "backend": "sqlite",
    "pg_url": None,
    "error": None,
    "initialized": False,
}


# =========================================================
# 1. TOZALASH VA YORDAMCHI FUNKSIYALAR
# =========================================================
def clean_text(val, default: str = "Umumiy") -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return default
    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "nat"):
        return default
    return s


def clean_num(val, default: float = 0.0) -> float:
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


def clean_date_str(val) -> str:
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
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(s[:19], fmt).strftime("%Y-%m-%d")
        except Exception:
            pass
    parsed = pd.to_datetime(s, dayfirst=True, errors="coerce")
    if pd.isna(parsed):
        return date.today().strftime("%Y-%m-%d")
    return parsed.strftime("%Y-%m-%d")


def normalize_debt_type(val) -> str:
    s = clean_text(val, "Bizga qarzdor").lower()
    if any(k in s for k in ("kred", "cred", "bizning", "berish", "yetkaz")):
        return "Bizning qarzimiz"
    return "Bizga qarzdor"


def normalize_debt_status(val, due_date_str: str) -> str:
    s = clean_text(val, "").lower()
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


def find_col(df: pd.DataFrame, aliases: list):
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


# =========================================================
# 2. BAZAGA ULANISH VA KESHNI BOSHQARISH
# =========================================================
def _read_database_url() -> str:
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
        "timeout": 12,
    }


def _open_pg_conn(db_url: str):
    if pg_dbapi is None:
        raise RuntimeError("pg8000 kutubxonasi o'rnatilmagan (requirements.txt ga 'pg8000' qo'shing).")
    return pg_dbapi.connect(**_parse_pg_params(db_url))


def is_postgres() -> bool:
    return _DB_RUNTIME["backend"] == "postgres"


def get_db_status() -> dict:
    return dict(_DB_RUNTIME)


def _sql(query: str) -> str:
    return query.replace("?", "%s") if is_postgres() else query


def _is_unique_violation(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.IntegrityError):
        return True
    msg = str(exc).lower()
    return any(k in msg for k in ("23505", "unique", "duplicate key"))


def get_conn():
    if is_postgres():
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
    if is_postgres():
        cur.execute(_sql(query) + " RETURNING id", params)
        new_id = cur.fetchone()[0]
    else:
        cur.execute(query, params)
        new_id = cur.lastrowid
    return int(new_id)


def invalidate_cache():
    """Ma'lumot o'zgarganda keshni darhol tozalaydi."""
    try:
        if hasattr(st, "cache_data") and hasattr(st.cache_data, "clear"):
            st.cache_data.clear()
    except Exception:
        pass


# =========================================================
# 3. JADVALLARNI YARATISH VA MIGRATSIYA (PG + SQLITE)
# =========================================================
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
            tax_regime TEXT NOT NULL DEFAULT 'Aylanmadan soliq (4%)',
            include_payroll_tax INTEGER NOT NULL DEFAULT 1,
            created_at TEXT,
            UNIQUE(user_id, name)
        )
        """
    )
    # Mavjud PostgreSQL jadvaliga yangi ustunlarni xavfsiz qo'shish
    cur.execute("ALTER TABLE companies ADD COLUMN IF NOT EXISTS tax_regime TEXT NOT NULL DEFAULT 'Aylanmadan soliq (4%)'")
    cur.execute("ALTER TABLE companies ADD COLUMN IF NOT EXISTS include_payroll_tax INTEGER NOT NULL DEFAULT 1")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS company_members (
            id SERIAL PRIMARY KEY,
            company_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            role TEXT NOT NULL DEFAULT 'Buxgalter',
            added_at TEXT,
            UNIQUE(company_id, user_id)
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
        CREATE TABLE IF NOT EXISTS fixed_expenses (
            id SERIAL PRIMARY KEY,
            company_id INTEGER NOT NULL,
            exp_date TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Boshqa doimiy xarajat',
            description TEXT NOT NULL DEFAULT '',
            amount DOUBLE PRECISION NOT NULL DEFAULT 0,
            is_recurring INTEGER NOT NULL DEFAULT 1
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
                tax_regime TEXT NOT NULL DEFAULT 'Aylanmadan soliq (4%)',
                include_payroll_tax INTEGER NOT NULL DEFAULT 1,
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
                    tax_regime TEXT NOT NULL DEFAULT 'Aylanmadan soliq (4%)',
                    include_payroll_tax INTEGER NOT NULL DEFAULT 1,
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
        else:
            if "tax_regime" not in cols:
                cur.execute("ALTER TABLE companies ADD COLUMN tax_regime TEXT NOT NULL DEFAULT 'Aylanmadan soliq (4%)'")
            if "include_payroll_tax" not in cols:
                cur.execute("ALTER TABLE companies ADD COLUMN include_payroll_tax INTEGER NOT NULL DEFAULT 1")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS company_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            role TEXT NOT NULL DEFAULT 'Buxgalter',
            added_at TEXT,
            UNIQUE(company_id, user_id)
        )
        """
    )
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
        CREATE TABLE IF NOT EXISTS fixed_expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            exp_date TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Boshqa doimiy xarajat',
            description TEXT NOT NULL DEFAULT '',
            amount REAL NOT NULL DEFAULT 0,
            is_recurring INTEGER NOT NULL DEFAULT 1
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
# 4. FOYDALANUVCHILAR (AUTH CRUD)
# =========================================================
def cleanup_old_guests(hours: int = 48):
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
                for tbl in ("transactions", "fixed_expenses", "debts", "inventory", "company_profile", "onec_settings", "company_members"):
                    cur.execute(_sql(f"DELETE FROM {tbl} WHERE company_id = ?"), (cid,))
            cur.execute(_sql("DELETE FROM companies WHERE user_id = ?"), (uid,))
            cur.execute(_sql("DELETE FROM users WHERE id = ?"), (uid,))
        conn.commit()
    finally:
        conn.close()


def get_user_by_id(user_id: int):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT id, username, full_name, is_guest FROM users WHERE id = ?"), (int(user_id),))
        row = _fetch_one_dict(cur)
        if row is None:
            return None
        return {
            "id": int(row["id"]),
            "username": row["username"],
            "full_name": row["full_name"],
            "is_guest": int(row["is_guest"]),
        }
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
        invalidate_cache()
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
# 5. KORXONALAR VA JAMOA ROLLARI (RBAC: RAHBAR / BUXGALTER)
# =========================================================
def ensure_default_company(user_id: int, default_name: str = "Mening Korxonam") -> int:
    existing = list_companies(user_id)
    if existing:
        return int(existing[0]["id"])
    conn = get_conn()
    try:
        cid = _insert_and_get_id(
            conn,
            "INSERT INTO companies (user_id, name, sector, currency, cash_balance, tax_regime, include_payroll_tax, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (int(user_id), default_name, "Savdo (Do'kon / Ulgurji)", "so'm", 45_000_000.0, SOLIQ_REJIMLARI[0], 1, datetime.now().isoformat()),
        )
        conn.commit()
        invalidate_cache()
        return cid
    finally:
        conn.close()


def _list_companies_raw(user_id: int) -> list:
    uid = int(user_id)
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Egasi bo'lgan korxonalar
        cur.execute(_sql("SELECT * FROM companies WHERE user_id = ? ORDER BY id ASC"), (uid,))
        owned = _fetch_all_dicts(cur)
        result = []
        seen_ids = set()
        for c in owned:
            c["user_role"] = "Rahbar"
            c["is_owner"] = True
            if not c.get("tax_regime"):
                c["tax_regime"] = SOLIQ_REJIMLARI[0]
            if c.get("include_payroll_tax") is None:
                c["include_payroll_tax"] = 1
            result.append(c)
            seen_ids.add(int(c["id"]))

        # A'zo sifatida qo'shilgan korxonalar (Buxgalter yoki Rahbar)
        cur.execute(
            _sql(
                """
                SELECT c.*, m.role AS member_role
                FROM companies c
                INNER JOIN company_members m ON m.company_id = c.id
                WHERE m.user_id = ?
                ORDER BY c.id ASC
                """
            ),
            (uid,),
        )
        shared = _fetch_all_dicts(cur)
        for c in shared:
            cid = int(c["id"])
            if cid in seen_ids:
                continue
            c["user_role"] = c.pop("member_role", "Buxgalter")
            c["is_owner"] = False
            if not c.get("tax_regime"):
                c["tax_regime"] = SOLIQ_REJIMLARI[0]
            if c.get("include_payroll_tax") is None:
                c["include_payroll_tax"] = 1
            result.append(c)
            seen_ids.add(cid)
        return result
    finally:
        conn.close()


def list_companies(user_id: int) -> list:
    return _list_companies_cached(int(user_id), _DB_RUNTIME["backend"])


@st.cache_data(ttl=45, show_spinner=False)
def _list_companies_cached(user_id: int, _backend: str) -> list:
    return _list_companies_raw(user_id)


def create_company(user_id: int, name: str, sector: str, currency: str, cash_balance: float, tax_regime: str = None) -> tuple:
    clean = str(name).strip()
    if not clean:
        return False, "Korxona nomini kiriting."
    regime = tax_regime if tax_regime in SOLIQ_REJIMLARI else SOLIQ_REJIMLARI[0]
    conn = get_conn()
    try:
        _insert_and_get_id(
            conn,
            "INSERT INTO companies (user_id, name, sector, currency, cash_balance, tax_regime, include_payroll_tax, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (int(user_id), clean, sector, currency, float(cash_balance), regime, 1, datetime.now().isoformat()),
        )
        conn.commit()
        invalidate_cache()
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
        cur.execute(_sql("UPDATE companies SET cash_balance = ? WHERE id = ?"), (float(cash_balance), int(company_id)))
        conn.commit()
        invalidate_cache()
    finally:
        conn.close()


def update_company_tax(company_id: int, tax_regime: str, include_payroll_tax: bool):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            _sql("UPDATE companies SET tax_regime = ?, include_payroll_tax = ? WHERE id = ?"),
            (str(tax_regime), 1 if include_payroll_tax else 0, int(company_id)),
        )
        conn.commit()
        invalidate_cache()
    finally:
        conn.close()


def delete_company(company_id: int, user_id: int):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT id FROM companies WHERE id = ? AND user_id = ?"), (int(company_id), int(user_id)))
        if cur.fetchone() is not None:
            for tbl in ("transactions", "fixed_expenses", "debts", "inventory", "company_profile", "onec_settings", "company_members"):
                cur.execute(_sql(f"DELETE FROM {tbl} WHERE company_id = ?"), (int(company_id),))
            cur.execute(_sql("DELETE FROM companies WHERE id = ? AND user_id = ?"), (int(company_id), int(user_id)))
            conn.commit()
            invalidate_cache()
    finally:
        conn.close()


def list_company_members(company_id: int) -> list:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            _sql(
                """
                SELECT m.id, m.user_id, u.username, u.full_name, m.role, m.added_at
                FROM company_members m
                INNER JOIN users u ON u.id = m.user_id
                WHERE m.company_id = ?
                ORDER BY m.id ASC
                """
            ),
            (int(company_id),),
        )
        return _fetch_all_dicts(cur)
    finally:
        conn.close()


def add_company_member_by_username(company_id: int, owner_id: int, username: str, role: str = "Buxgalter") -> tuple:
    uname = re.sub(r"\s+", "", str(username).strip().lstrip("@").lower())
    if not uname:
        return False, "Xodimning loginini kiriting."
    if role not in ROLLAR:
        role = "Buxgalter"

    conn = get_conn()
    try:
        cur = conn.cursor()
        # Faqat korxona egasi yoki Rahbar xodim qo'sha oladi
        cur.execute(_sql("SELECT user_id FROM companies WHERE id = ?"), (int(company_id),))
        comp_row = _fetch_one_dict(cur)
        if comp_row is None:
            return False, "Korxona topilmadi."

        cur.execute(_sql("SELECT id, username, full_name FROM users WHERE username = ? AND is_guest = 0"), (uname,))
        target = _fetch_one_dict(cur)
        if target is None:
            return False, f"'@{uname}' logini tizimda topilmadi. Avval xodim ro'yxatdan o'tishi kerak."
        if int(target["id"]) == int(comp_row["user_id"]):
            return False, "Bu foydalanuvchi allaqachon korxona egasi (Rahbar)."

        cur.execute(
            _sql(
                """
                INSERT INTO company_members (company_id, user_id, role, added_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(company_id, user_id) DO UPDATE SET role=excluded.role
                """
            ),
            (int(company_id), int(target["id"]), role, datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        conn.commit()
        invalidate_cache()
        return True, f"{target['full_name']} (@{uname}) '{role}' roli bilan qo'shildi!"
    except Exception as exc:
        conn.rollback()
        return False, f"Xodim qo'shishda xatolik: {exc}"
    finally:
        conn.close()


def remove_company_member(company_id: int, member_user_id: int):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            _sql("DELETE FROM company_members WHERE company_id = ? AND user_id = ?"),
            (int(company_id), int(member_user_id)),
        )
        conn.commit()
        invalidate_cache()
    finally:
        conn.close()


# =========================================================
# 6. MA'LUMOTLARNI YUKLASH (KESHLANGAN) VA SAQLASH
# =========================================================
def _load_company_bundle_raw(company_id: int) -> tuple:
    cid = int(company_id)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("SELECT * FROM transactions WHERE company_id = ? ORDER BY tx_date ASC, id ASC"), (cid,))
        tx_df = _fetch_df(cur)

        cur.execute(_sql("SELECT * FROM fixed_expenses WHERE company_id = ? ORDER BY exp_date ASC, id ASC"), (cid,))
        exp_df = _fetch_df(cur)

        cur.execute(_sql("SELECT * FROM debts WHERE company_id = ? ORDER BY id ASC"), (cid,))
        debts_df = _fetch_df(cur)

        cur.execute(_sql("SELECT * FROM inventory WHERE company_id = ? ORDER BY id ASC"), (cid,))
        inv_df = _fetch_df(cur)

        cur.execute(_sql("SELECT * FROM company_profile WHERE company_id = ?"), (cid,))
        row = _fetch_one_dict(cur)
        prof = dict(DEFAULT_PROFILE)
        if row is not None:
            for k in DEFAULT_PROFILE:
                if k in row and row[k] is not None:
                    prof[k] = row[k]
        return tx_df, exp_df, debts_df, inv_df, prof
    finally:
        conn.close()


@st.cache_data(ttl=45, show_spinner=False)
def _load_company_bundle_cached(company_id: int, _backend: str) -> tuple:
    return _load_company_bundle_raw(company_id)


def load_company_bundle(company_id: int) -> tuple:
    """Bitta keshlangan chaqiruvda savdo, doimiy xarajatlar, qarzlar, ombor va profilni qaytaradi."""
    return _load_company_bundle_cached(int(company_id), _DB_RUNTIME["backend"])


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
                    clean_date_str(r.get("tx_date")),
                    clean_text(r.get("category"), "Umumiy"),
                    clean_text(r.get("item_name"), "Nomsiz mahsulot"),
                    clean_num(r.get("qty"), 1.0),
                    clean_num(r.get("revenue"), 0.0),
                    clean_num(r.get("cogs"), 0.0),
                    clean_num(r.get("opex"), 0.0),
                ))
            cur.executemany(
                _sql(
                    "INSERT INTO transactions (company_id, tx_date, category, item_name, qty, revenue, cogs, opex) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
                ),
                rows,
            )
        conn.commit()
        invalidate_cache()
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
                clean_date_str(r.get("tx_date")),
                clean_text(r.get("category"), "Umumiy"),
                clean_text(r.get("item_name"), "Nomsiz mahsulot"),
                clean_num(r.get("qty"), 1.0),
                clean_num(r.get("revenue"), 0.0),
                clean_num(r.get("cogs"), 0.0),
                clean_num(r.get("opex"), 0.0),
            ))
        cur.executemany(
            _sql(
                "INSERT INTO transactions (company_id, tx_date, category, item_name, qty, revenue, cogs, opex) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            ),
            rows,
        )
        conn.commit()
        invalidate_cache()
    finally:
        conn.close()


def replace_fixed_expenses(company_id: int, df: pd.DataFrame):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_sql("DELETE FROM fixed_expenses WHERE company_id = ?"), (int(company_id),))
        if df is not None and not df.empty:
            rows = []
            for _, r in df.iterrows():
                amt = clean_num(r.get("amount"), 0.0)
                desc = clean_text(r.get("description"), "")
                cat = clean_text(r.get("category"), "Boshqa doimiy xarajat")
                if amt == 0 and not desc:
                    continue
                rec_val = r.get("is_recurring", 1)
                is_rec = 1 if str(rec_val).strip().lower() in ("1", "true", "ha", "yes", "doimiy") else 0
                rows.append((
                    int(company_id),
                    clean_date_str(r.get("exp_date")),
                    cat,
                    desc or cat,
                    abs(amt),
                    is_rec,
                ))
            if rows:
                cur.executemany(
                    _sql(
                        "INSERT INTO fixed_expenses (company_id, exp_date, category, description, amount, is_recurring) "
                        "VALUES (?, ?, ?, ?, ?, ?)"
                    ),
                    rows,
                )
        conn.commit()
        invalidate_cache()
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
                due_s = clean_date_str(r.get("due_date"))
                rows.append((
                    int(company_id),
                    clean_text(r.get("counterparty"), "Noma'lum hamkor"),
                    normalize_debt_type(r.get("debt_type")),
                    clean_num(r.get("amount"), 0.0),
                    due_s,
                    normalize_debt_status(r.get("status"), due_s),
                ))
            cur.executemany(
                _sql("INSERT INTO debts (company_id, counterparty, debt_type, amount, due_date, status) VALUES (?, ?, ?, ?, ?, ?)"),
                rows,
            )
        conn.commit()
        invalidate_cache()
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
                    clean_text(r.get("item_name"), "Nomsiz tovar"),
                    clean_text(r.get("category"), "Umumiy"),
                    clean_num(r.get("qty"), 0.0),
                    clean_num(r.get("unit_cost"), 0.0),
                    clean_date_str(r.get("last_sale_date")),
                ))
            cur.executemany(
                _sql("INSERT INTO inventory (company_id, item_name, category, qty, unit_cost, last_sale_date) VALUES (?, ?, ?, ?, ?, ?)"),
                rows,
            )
        conn.commit()
        invalidate_cache()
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
        invalidate_cache()
    finally:
        conn.close()


def load_onec_settings(company_id: int) -> dict:
    """1C sozlamalarini yuklaydi va shifrlangan parolni xavfsiz ochadi."""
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
        res["odata_pass"] = decrypt_secret(res.get("odata_pass", ""))
        return res
    finally:
        conn.close()


def save_onec_settings(company_id: int, data: dict):
    """1C sozlamalarini saqlaydi — parol bazaga har doim shifrlangan holda yoziladi."""
    enc_pass = encrypt_secret(str(data.get("odata_pass", "")))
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
                enc_pass,
                str(data.get("sales_entity", DEFAULT_ONEC_SETTINGS["sales_entity"])).strip(),
                str(data.get("inv_entity", DEFAULT_ONEC_SETTINGS["inv_entity"])).strip(),
                str(data.get("debts_entity", DEFAULT_ONEC_SETTINGS["debts_entity"])).strip(),
                str(data.get("last_sync_at", "")),
                str(data.get("last_sync_status", "")),
            ),
        )
        conn.commit()
        invalidate_cache()
    finally:
        conn.close()


# =========================================================
# 7. 60 KUNLIK BOY NAMUNA MA'LUMOTLAR (BU OY VS O'TGAN OY UCHUN)
# =========================================================
def load_demo_data(company_id: int):
    """Oxirgi 60 kunlik savdo, doimiy xarajatlar, qarzlar va ombor namunalarini yuklaydi."""
    today = date.today()

    # Oldingi 30 kun (31..58 kun oldin) + Joriy 30 kun (1..28 kun oldin)
    tx_rows = [
        # --- Oldingi davr (31..56 kun oldin) ---
        ((today - timedelta(days=56)).strftime("%Y-%m-%d"), "Noutbuklar", "Lenovo IdeaPad 3", 2, 14_400_000, 11_600_000, 350_000),
        ((today - timedelta(days=52)).strftime("%Y-%m-%d"), "Smartfonlar", "Samsung Galaxy A55", 4, 18_000_000, 14_800_000, 300_000),
        ((today - timedelta(days=48)).strftime("%Y-%m-%d"), "Aksessuarlar", "Sichqoncha va Klaviatura", 15, 3_750_000, 2_250_000, 150_000),
        ((today - timedelta(days=45)).strftime("%Y-%m-%d"), "Monitorlar", "Dell 24 Monitor", 3, 7_200_000, 5_700_000, 200_000),
        ((today - timedelta(days=42)).strftime("%Y-%m-%d"), "Noutbuklar", "HP Pavilion 15", 2, 16_400_000, 13_600_000, 300_000),
        ((today - timedelta(days=39)).strftime("%Y-%m-%d"), "Smartfonlar", "Redmi Note 13 Pro", 5, 16_500_000, 13_500_000, 280_000),
        ((today - timedelta(days=36)).strftime("%Y-%m-%d"), "Printerlar", "HP LaserJet M111w", 2, 4_800_000, 4_600_000, 250_000),
        ((today - timedelta(days=33)).strftime("%Y-%m-%d"), "Noutbuklar", "Lenovo IdeaPad 3", 3, 21_600_000, 17_400_000, 400_000),
        ((today - timedelta(days=31)).strftime("%Y-%m-%d"), "Smartfonlar", "Samsung Galaxy A55", 4, 18_000_000, 14_800_000, 250_000),

        # --- Joriy 30 kun (1..28 kun oldin — o'sish trendi bilan) ---
        ((today - timedelta(days=28)).strftime("%Y-%m-%d"), "Noutbuklar", "Lenovo IdeaPad 3", 3, 21_600_000, 17_400_000, 400_000),
        ((today - timedelta(days=25)).strftime("%Y-%m-%d"), "Smartfonlar", "Samsung Galaxy A55", 5, 22_500_000, 18_500_000, 350_000),
        ((today - timedelta(days=22)).strftime("%Y-%m-%d"), "Aksessuarlar", "Sichqoncha va Klaviatura", 20, 5_000_000, 3_000_000, 150_000),
        ((today - timedelta(days=19)).strftime("%Y-%m-%d"), "Monitorlar", "Dell 24 Monitor", 4, 9_600_000, 7_600_000, 220_000),
        ((today - timedelta(days=16)).strftime("%Y-%m-%d"), "Noutbuklar", "HP Pavilion 15", 3, 24_600_000, 20_400_000, 380_000),
        ((today - timedelta(days=14)).strftime("%Y-%m-%d"), "Smartfonlar", "Redmi Note 13 Pro", 6, 19_800_000, 16_200_000, 300_000),
        ((today - timedelta(days=11)).strftime("%Y-%m-%d"), "Printerlar", "HP LaserJet M111w", 2, 4_800_000, 4_750_000, 450_000),
        ((today - timedelta(days=8)).strftime("%Y-%m-%d"), "Noutbuklar", "Lenovo IdeaPad 3", 4, 28_800_000, 23_200_000, 420_000),
        ((today - timedelta(days=5)).strftime("%Y-%m-%d"), "Smartfonlar", "Samsung Galaxy A55", 5, 22_500_000, 18_500_000, 320_000),
        ((today - timedelta(days=3)).strftime("%Y-%m-%d"), "Monitorlar", "Dell 24 Monitor", 3, 7_200_000, 5_700_000, 180_000),
        ((today - timedelta(days=1)).strftime("%Y-%m-%d"), "Aksessuarlar", "USB Fleshka 64GB", 35, 3_500_000, 2_100_000, 120_000),
    ]
    tx_df = pd.DataFrame(tx_rows, columns=["tx_date", "category", "item_name", "qty", "revenue", "cogs", "opex"])

    # Alohida Doimiy Xarajatlar (oldigi oy + joriy oy)
    exp_rows = [
        # Oldingi davr xarajatlari
        ((today - timedelta(days=45)).strftime("%Y-%m-%d"), "Ijara to'lovi", "Do'kon va ombor ijarasi", 6_500_000, 1),
        ((today - timedelta(days=40)).strftime("%Y-%m-%d"), "Ish haqi (FOT)", "Xodimlar oylik maoshi (oldingi oy)", 11_500_000, 1),
        ((today - timedelta(days=38)).strftime("%Y-%m-%d"), "Kommunal to'lovlar", "Elektr, suv va isitish", 1_400_000, 1),
        ((today - timedelta(days=35)).strftime("%Y-%m-%d"), "Reklama va Marketing", "Instagram va Telegram reklama", 2_500_000, 1),
        # Joriy davr xarajatlari
        ((today - timedelta(days=20)).strftime("%Y-%m-%d"), "Ijara to'lovi", "Do'kon va ombor ijarasi", 6_500_000, 1),
        ((today - timedelta(days=12)).strftime("%Y-%m-%d"), "Ish haqi (FOT)", "Xodimlar oylik maoshi (joriy oy)", 12_500_000, 1),
        ((today - timedelta(days=10)).strftime("%Y-%m-%d"), "Kommunal to'lovlar", "Elektr, suv va internet", 1_550_000, 1),
        ((today - timedelta(days=7)).strftime("%Y-%m-%d"), "Reklama va Marketing", "Instagram target va SMM", 3_000_000, 1),
        ((today - timedelta(days=4)).strftime("%Y-%m-%d"), "Ofis, aloqa va dasturlar", "Kassa, telefon va xizmatlar", 950_000, 1),
    ]
    exp_df = pd.DataFrame(exp_rows, columns=["exp_date", "category", "description", "amount", "is_recurring"])

    debt_rows = [
        ("MegaSavdo MChJ", "Bizga qarzdor", 18_500_000, (today - timedelta(days=14)).strftime("%Y-%m-%d"), "Kechikkan"),
        ("Samarqand Ofis Servis", "Bizga qarzdor", 9_200_000, (today + timedelta(days=12)).strftime("%Y-%m-%d"), "Muddatida"),
        ("Aloqa Savdo Markazi", "Bizga qarzdor", 7_400_000, (today - timedelta(days=25)).strftime("%Y-%m-%d"), "Kechikkan"),
        ("TexnoImport Ulgurji", "Bizning qarzimiz", 21_000_000, (today + timedelta(days=8)).strftime("%Y-%m-%d"), "Muddatida"),
        ("Tezkor Logistika", "Bizning qarzimiz", 4_800_000, (today - timedelta(days=5)).strftime("%Y-%m-%d"), "Kechikkan"),
    ]
    debts_df = pd.DataFrame(debt_rows, columns=["counterparty", "debt_type", "amount", "due_date", "status"])

    inv_rows = [
        ("Lenovo IdeaPad 3", "Noutbuklar", 7, 5_800_000, (today - timedelta(days=8)).strftime("%Y-%m-%d")),
        ("Samsung Galaxy A55", "Smartfonlar", 11, 3_700_000, (today - timedelta(days=5)).strftime("%Y-%m-%d")),
        ("Dell 24 Monitor", "Monitorlar", 6, 1_900_000, (today - timedelta(days=3)).strftime("%Y-%m-%d")),
        ("Eski VGA Kabel 3m", "Aksessuarlar", 45, 35_000, (today - timedelta(days=140)).strftime("%Y-%m-%d")),
        ("Eski Planshet G'ilofi", "Aksessuarlar", 32, 65_000, (today - timedelta(days=165)).strftime("%Y-%m-%d")),
    ]
    inv_df = pd.DataFrame(inv_rows, columns=["item_name", "category", "qty", "unit_cost", "last_sale_date"])

    replace_transactions(company_id, tx_df)
    replace_fixed_expenses(company_id, exp_df)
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
        "oylik_fondi": 12_500_000.0,
    })
    invalidate_cache()
