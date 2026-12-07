"""
app.py — Biznes Yordamchi (v2 — Modullashtirilgan Professional Versiya)
Modullar:
  - auth.py       : Xavfsizlik, 1C parolini shifrlash, F5 sessiya tokeni
  - db.py         : Supabase PostgreSQL + SQLite, keshlash, doimiy xarajatlar, rollar
  - onec.py       : 1C Smart Excel Import, Jonli OData API, Lokal Avto-Ko'prik
  - analytics.py  : Sana filtri, solishtirish, trend, O'zbekiston soliq dvigateli, 360° diagnostika
  - reports.py    : Unicode DejaVuSans PDF (kirill+o'zbekcha), 6 varaqli Excel hisobot
"""
import re
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from analytics import (
    DAVR_VARIANTLARI,
    clamp,
    compute_full_analysis,
    fmt_pul,
    resolve_period_bounds,
)
from auth import (
    clear_session_in_url,
    persist_session_in_url,
    read_session_token_from_url,
    verify_session_token,
)
from db import (
    ROLLAR,
    SOHALAR,
    SOLIQ_REJIMLARI,
    XARAJAT_TURLARI,
    add_company_member_by_username,
    append_transactions,
    authenticate_user,
    change_user_password,
    create_company,
    create_guest_session_user,
    delete_company,
    ensure_default_company,
    get_db_status,
    get_user_by_id,
    init_db,
    is_postgres,
    list_companies,
    list_company_members,
    load_company_bundle,
    load_demo_data,
    load_onec_settings,
    register_user,
    remove_company_member,
    replace_debts,
    replace_fixed_expenses,
    replace_inventory,
    replace_transactions,
    save_onec_settings,
    save_profile,
    update_company_cash,
    update_company_tax,
)
from onec import (
    ONEC_PRESETS,
    build_1c_sample_excel,
    build_local_1c_bridge_script,
    parse_1c_smart_excel,
    sync_from_1c_odata,
    test_1c_odata_connection,
)
from reports import (
    FPDF_AVAILABLE,
    build_excel_report,
    build_excel_template,
    build_pdf_report,
    parse_uploaded_excel,
)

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
    .stApp { background-color: #F6F8FB; color: #1E293B; }
    .block-container { padding-top: 1.3rem; padding-bottom: 2.5rem; max-width: 1280px; }
    section[data-testid="stSidebar"] { background-color: #FFFFFF; border-right: 1px solid #E2E8F0; }
    section[data-testid="stSidebar"] .stRadio > div { gap: 6px; }
    section[data-testid="stSidebar"] .stRadio label {
        background-color: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 10px;
        padding: 9px 13px !important; transition: all 0.15s ease; cursor: pointer; font-weight: 500;
    }
    section[data-testid="stSidebar"] .stRadio label:hover {
        background-color: #EFF6FF; border-color: #93C5FD;
    }
    .auth-hero {
        background: linear-gradient(135deg, #1E3A8A 0%, #2563EB 100%);
        color: #FFFFFF; padding: 28px 30px; border-radius: 18px; margin-bottom: 18px;
        text-align: center; box-shadow: 0 6px 20px rgba(30, 58, 138, 0.18);
    }
    .auth-hero h1 { font-size: 1.85rem; font-weight: 800; margin: 0 0 8px 0; color: #FFFFFF; }
    .auth-hero p { font-size: 0.98rem; margin: 0; color: #E0E7FF; }
    .user-badge {
        background: #EFF6FF; border: 1px solid #BFDBFE; border-radius: 12px;
        padding: 11px 14px; margin-bottom: 8px;
    }
    .user-badge-name { font-size: 0.95rem; font-weight: 700; color: #1E3A8A; margin: 0; }
    .user-badge-sub { font-size: 0.79rem; color: #475569; margin: 2px 0 0 0; }
    .db-pill {
        font-size: 0.77rem; font-weight: 600; border-radius: 8px;
        padding: 5px 10px; margin-bottom: 10px; text-align: center;
    }
    .db-cloud { background: #F0FDF4; color: #15803D; border: 1px solid #BBF7D0; }
    .db-local { background: #F8FAFC; color: #475569; border: 1px solid #E2E8F0; }
    .role-pill {
        display: inline-block; font-size: 0.76rem; font-weight: 700; border-radius: 999px;
        padding: 3px 10px; margin-top: 5px;
    }
    .role-boss { background: #DBEAFE; color: #1E3A8A; }
    .role-acc  { background: #FEF3C7; color: #92400E; }
    .hero-card {
        background: linear-gradient(135deg, #1E3A8A 0%, #2563EB 100%);
        color: #FFFFFF; padding: 20px 24px; border-radius: 16px; margin-bottom: 14px;
        box-shadow: 0 4px 14px rgba(30, 58, 138, 0.14);
    }
    .hero-title { font-size: 1.50rem; font-weight: 700; margin: 0 0 5px 0; color: #FFFFFF; }
    .hero-sub { font-size: 0.93rem; opacity: 0.93; margin: 0; color: #E0E7FF; }
    .kpi-card {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 14px;
        padding: 16px 18px; box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04); height: 100%;
    }
    .kpi-label { font-size: 0.84rem; color: #64748B; font-weight: 600; margin-bottom: 5px; }
    .kpi-value { font-size: 1.38rem; font-weight: 700; color: #0F172A; margin-bottom: 4px; }
    .kpi-note { font-size: 0.81rem; font-weight: 500; }
    .kpi-good { color: #15803D; }
    .kpi-warn { color: #B45309; }
    .kpi-bad  { color: #B91C1C; }
    .kpi-muted { color: #64748B; }
    .issue-card {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 5px solid #2563EB;
        border-radius: 12px; padding: 15px 17px; margin-bottom: 11px;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }
    .issue-high { border-left-color: #DC2626; }
    .issue-mid  { border-left-color: #D97706; }
    .issue-low  { border-left-color: #16A34A; }
    .hint-box {
        background: #EFF6FF; border: 1px solid #BFDBFE; border-radius: 12px;
        padding: 13px 17px; color: #1E3A8A; margin-bottom: 14px; font-size: 0.92rem;
    }
    div[data-testid="stMetric"] {
        background-color: #FFFFFF; border: 1px solid #E2E8F0; padding: 13px 15px;
        border-radius: 12px; box-shadow: 0 1px 3px rgba(15, 23, 42, 0.03);
    }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; background-color: transparent; }
    .stTabs [data-baseweb="tab"] {
        background-color: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px;
        padding: 8px 15px; font-weight: 600; color: #334155;
    }
    .stTabs [aria-selected="true"] {
        background-color: #1E3A8A !important; color: #FFFFFF !important; border-color: #1E3A8A !important;
    }
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# =========================================================
# 2. YORDAMCHI UI KOMPONENTLARI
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
            <div style="font-size:0.81rem; color:#64748B; font-weight:600; margin-bottom:4px;">
                {badge} &nbsp;•&nbsp; {item['bolim']} &nbsp;•&nbsp; {item['bosqich']}
            </div>
            <div style="font-size:1.03rem; font-weight:700; color:#0F172A; margin-bottom:6px;">
                {idx}. {item['muammo']}
            </div>
            <div style="font-size:0.91rem; color:#334155; margin-bottom:4px;">
                <b>Nega bunday bo'ldi?</b> {item['sabab']}
            </div>
            <div style="font-size:0.91rem; color:#1E3A8A; margin-bottom:6px;">
                <b>Nima qilish kerak?</b> {item['yechim']}
            </div>
            <div style="font-size:0.85rem; font-weight:700; color:#15803D;">
                Kutilayotgan foyda: {item['samara_matn']}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_db_status_badge():
    if is_postgres():
        st.markdown('<div class="db-pill db-cloud">☁️ Bulutli baza: Supabase (Faol)</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="db-pill db-local">💾 Vaqtinchalik baza (SQLite)</div>', unsafe_allow_html=True)
        err = get_db_status().get("error")
        if err:
            with st.expander("⚠️ Supabase ulanish xatosi"):
                st.caption(err)


def render_period_filter_bar() -> dict:
    """Yuqori ixcham sana filtri paneli (Oxirgi 30 kun / Shu oy / O'tgan oy / Maxsus sana)."""
    with st.container(border=True):
        c1, c2, c3 = st.columns([1.4, 1, 1])
        choice = c1.selectbox(
            "📅 Tahlil davrini tanlang:",
            DAVR_VARIANTLARI,
            index=0,
            key="global_period_choice",
        )
        custom_start = custom_end = None
        if choice == "Maxsus sana":
            today = date.today()
            custom_start = c2.date_input("Boshlanish sanasi", value=today - timedelta(days=29), key="cust_s")
            custom_end = c3.date_input("Tugash sanasi", value=today, key="cust_e")
            bounds = resolve_period_bounds(choice, custom_start, custom_end)
        else:
            bounds = resolve_period_bounds(choice)
            if bounds["start"] and bounds["end"]:
                c2.caption(f"**Joriy davr:** {bounds['start'].strftime('%d.%m.%Y')} – {bounds['end'].strftime('%d.%m.%Y')}")
                c3.caption(f"**Solishtirish:** {bounds['prev_label']}")
            else:
                c2.caption("**Joriy davr:** Barcha saqlangan sanalar")
                c3.caption("**Solishtirish:** Davr tanlanganda yoqiladi")
    return bounds


def _fmt_delta_note(delta_pct, fallback_note: str, prev_label: str) -> tuple:
    if delta_pct is None:
        return fallback_note, "muted"
    arrow = "▲" if delta_pct >= 0 else "▼"
    tone = "good" if delta_pct >= 0 else "bad"
    return f"{arrow} {delta_pct:+.1f}% ({prev_label} ga nisbatan)", tone


# =========================================================
# 3. KIRISH VA RO'YXATDAN O'TISH EKRANI
# =========================================================
def render_auth_screen():
    _, center, _ = st.columns([1, 1.45, 1])
    with center:
        st.markdown(
            """
            <div class="auth-hero">
                <h1>📊 Biznes Yordamchi</h1>
                <p>Korxonangizning shaxsiy moliyaviy tahlil, soliq va 360° diagnostika kabineti</p>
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
                        persist_session_in_url(user)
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
                            persist_session_in_url(user)
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)

        st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown("**👀 Avval sinab ko'rmoqchimisiz?**")
            st.caption("Mehmon rejimida siz uchun alohida 60 kunlik tayyor namuna korxona ochiladi.")
            if st.button("✨ Ro'yxatdan o'tmasdan sinab ko'rish (Mehmon rejimi)", use_container_width=True):
                guest = create_guest_session_user()
                st.session_state["current_user"] = guest
                persist_session_in_url(guest)
                st.rerun()

        st.caption("🔒 Sessiya 7 kun saqlanadi (F5 bosganda chiqib ketmaydi). Ma'lumotlar faqat sizning kabinetingizda ko'rinadi.")


def _restore_session_if_needed():
    if st.session_state.get("current_user"):
        return
    tok = read_session_token_from_url()
    if not tok:
        return
    verified = verify_session_token(tok)
    if not verified:
        clear_session_in_url()
        return
    uid, _ = verified
    user = get_user_by_id(uid)
    if user:
        st.session_state["current_user"] = user
    else:
        clear_session_in_url()


# =========================================================
# 4. ASOSIY ILOVA OQIMI
# =========================================================
def main():
    init_db()
    _restore_session_if_needed()

    user = st.session_state.get("current_user")
    if not user:
        render_auth_screen()
        return

    user_id = int(user["id"])
    is_guest = bool(user.get("is_guest", 0))

    ensure_default_company(user_id)
    companies = list_companies(user_id)

    # --- CHAP TOMONDAGI MENYU (SIDEBAR) ---
    with st.sidebar:
        st.markdown("## 📊 Biznes Yordamchi")

        # Avval korxonani tanlaymiz (chunki rol har bir korxonada har xil bo'lishi mumkin!)
        comp_labels = {
            f"{c['name']}" + ("" if c.get("is_owner", True) else f" ({c.get('user_role', 'Buxgalter')})"): c
            for c in companies
        }
        selected_label = st.selectbox("🏢 Korxonangiz", list(comp_labels.keys()))
        company = comp_labels[selected_label]
        role = company.get("user_role", "Rahbar")
        is_boss = (role == "Rahbar")

        role_sub = "Vaqtinchalik mehmon" if is_guest else f"Login: @{user['username']}"
        role_cls = "role-boss" if is_boss else "role-acc"
        role_icon = "👑 Rahbar" if is_boss else "🧾 Buxgalter"
        st.markdown(
            f"""
            <div class="user-badge">
                <p class="user-badge-name">👤 {user['full_name']}</p>
                <p class="user-badge-sub">{role_sub}</p>
                <span class="role-pill {role_cls}">{role_icon}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        render_db_status_badge()

        # Rolga qarab menyu punktlari (RBAC)
        if is_boss:
            menu_options = [
                "🏠 Bosh sahifa",
                "📥 Ma'lumot kiritish",
                "📊 Savdo va Mahsulotlar",
                "💸 Xarajatlar va Soliqlar",
                "💰 Pul, Qarz va Ombor",
                "🩺 Muammolar, Reja va Hisobot",
                "🔌 1C Integratsiya",
                "👥 Jamoa va Rollar",
            ]
        else:
            st.caption("🧾 Buxgalter rejimi: ma'lumot kiritish, 1C yuklash va qarz/ombor nazorati.")
            menu_options = [
                "📥 Ma'lumot kiritish",
                "💰 Pul, Qarz va Ombor",
                "🔌 1C Integratsiya",
            ]

        menu = st.radio("Bo'limni tanlang:", options=menu_options, label_visibility="collapsed")

        st.divider()
        st.caption(f"Soha: {company['sector']}")
        st.caption(f"Soliq: {company.get('tax_regime', SOLIQ_REJIMLARI[0])}")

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
            st.rerun()

        with st.expander("➕ Yangi korxona qo'shish"):
            with st.form("add_comp_form", clear_on_submit=True):
                c_name = st.text_input("Korxona nomi", placeholder="Masalan: Baraka Savdo")
                c_sector = st.selectbox("Faoliyat sohasi", list(SOHALAR.keys()))
                c_tax = st.selectbox("Soliq rejimi", SOLIQ_REJIMLARI)
                c_curr = st.selectbox("Valyuta", ["so'm", "USD", "RUB"])
                c_cash = st.number_input("Boshlang'ich kassa", min_value=0.0, value=0.0, step=1_000_000.0)
                if st.form_submit_button("Qo'shish", use_container_width=True, type="primary"):
                    ok, msg = create_company(user_id, c_name, c_sector, c_curr, c_cash, c_tax)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

        if company.get("is_owner", False) and len([c for c in companies if c.get("is_owner")]) > 1:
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
                            st.success(msg) if ok else st.error(msg)

        if st.button("🚪 Kabinetdan chiqish", use_container_width=True):
            st.session_state.pop("current_user", None)
            clear_session_in_url()
            st.rerun()

    # Ma'lumotlarni keshdan tezkor yuklash
    tx_df, exp_df, debts_df, inv_df, prof = load_company_bundle(company["id"])
    curr = company["currency"]

    # Tahliliy bo'limlarda sana filtrini ko'rsatamiz
    analytical_menus = {
        "🏠 Bosh sahifa",
        "📊 Savdo va Mahsulotlar",
        "💸 Xarajatlar va Soliqlar",
        "💰 Pul, Qarz va Ombor",
        "🩺 Muammolar, Reja va Hisobot",
    }

    # Yuqori sarlavha kartasi
    period_bounds = resolve_period_bounds(st.session_state.get("global_period_choice", "Oxirgi 30 kun"))
    if menu in analytical_menus:
        period_bounds = render_period_filter_bar()

    res = compute_full_analysis(company, tx_df, exp_df, debts_df, inv_df, prof, period_bounds=period_bounds)

    st.markdown(
        f"""
        <div class="hero-card">
            <div class="hero-title">{company['name']} — {menu.split(' ', 1)[1]}</div>
            <div class="hero-sub">
                Soha: {company['sector']} &nbsp;|&nbsp; Davr: {period_bounds['label']} &nbsp;|&nbsp;
                Soliq: {res['tax']['tax_regime']} &nbsp;|&nbsp; Baho: {res['umumiy_ball']:.0f}/100
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # =====================================================
    # 1-BO'LIM: BOSH SAHIFA
    # =====================================================
    if menu == "🏠 Bosh sahifa":
        if tx_df.empty:
            st.markdown(
                """
                <div class="hint-box">
                    <b>👋 Shaxsiy kabinetingizga xush kelibsiz! Boshlash juda oson — atigi 2 ta qadam:</b><br>
                    1. 60 kunlik tayyor namuna (o'tgan oy + joriy oy) bilan darhol sinash uchun pastdagi tugmani bosing.<br>
                    2. O'zingizning ma'lumotlaringizni kiritish uchun <b>"📥 Ma'lumot kiritish"</b> yoki <b>"🔌 1C Integratsiya"</b> ga o'ting.
                </div>
                """,
                unsafe_allow_html=True,
            )
            b1, _ = st.columns([1, 2])
            if b1.button("✨ 60 kunlik namuna ma'lumotni yuklash", type="primary", use_container_width=True):
                load_demo_data(company["id"])
                st.success("Namuna ma'lumotlar yuklandi!")
                st.rerun()
            st.stop()

        if res["tdf"].empty:
            st.warning(f"Tanlangan '{period_bounds['label']}' davrida savdo qatorlari topilmadi. Yuqoridan 'Barcha davr' yoki boshqa sanani tanlang.")
            st.stop()

        # 4 ta asosiy KPI karta (oldingi davr bilan foizli solishtirish!)
        prev = res["prev"]
        rev_note, rev_tone = _fmt_delta_note(prev["rev_delta_pct"], f"{len(res['tdf'])} ta savdo qatori", period_bounds["prev_label"])
        prof_note, prof_tone = _fmt_delta_note(prev["profit_delta_pct"], f"Savdoning {res['net_margin']:.1f}% i (soliqdan keyin)", period_bounds["prev_label"])
        if res["net_profit"] < 0:
            prof_tone = "bad"

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            render_kpi_card("Jami savdo (Tushum)", fmt_pul(res["rev"], curr), rev_note, rev_tone)
        with c2:
            render_kpi_card("Haqiqiy sof foyda", fmt_pul(res["net_profit"], curr), prof_note, prof_tone)
        with c3:
            kassa_tone = "good" if res["expected_cash_30"] >= 0 else "bad"
            kassa_izoh = f"Soliq: {fmt_pul(res['tax']['total_tax'], curr)} | Kassa yetarli" if res["expected_cash_30"] >= 0 else "30 kunda pul yetishmasligi xavfi!"
            render_kpi_card("Kassadagi pul", fmt_pul(res["cash_now"], curr), kassa_izoh, kassa_tone)
        with c4:
            render_kpi_card("Biznes 360° bahosi", f"{res['umumiy_ball']:.0f} / 100 ball", res["holat_matni"], res["holat_turi"])

        st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

        # Real Savdo va Foyda Trendi + Pul qayerga ketyapti
        g_left, g_right = st.columns([1.25, 1])
        with g_left:
            st.subheader("📈 Real Savdo va Sof Foyda Trendi")
            tr = res["trend_df"]
            if not tr.empty:
                fig_tr = go.Figure()
                fig_tr.add_bar(x=tr["Davr"], y=tr["Savdo"], name="Savdo (Tushum)", marker_color="#93C5FD")
                fig_tr.add_scatter(x=tr["Davr"], y=tr["Sof foyda"], name="Foyda (soliqdan oldin)", mode="lines+markers", line=dict(color="#1E3A8A", width=3))
                fig_tr.add_hline(y=0, line_dash="dot", line_color="#94A3B8")
                fig_tr.update_layout(
                    height=330, margin=dict(l=10, r=10, t=15, b=20),
                    plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF",
                    legend=dict(orientation="h", y=1.14), yaxis_title=curr,
                )
                st.plotly_chart(fig_tr, use_container_width=True)
            else:
                st.info("Trend qurish uchun sana kiritilgan savdolar kerak.")

        with g_right:
            st.subheader("💸 Pul qayerga ketyapti?")
            fig_w = go.Figure(
                go.Bar(
                    x=["Savdo", "Tannarx", "Xarajatlar", "Soliqlar", "Sof foyda"],
                    y=[res["rev"], res["cogs"], res["opex"], res["tax"]["total_tax"], res["net_profit"]],
                    marker_color=["#2563EB", "#64748B", "#D97706", "#7C3AED", "#16A34A" if res["net_profit"] >= 0 else "#DC2626"],
                    text=[fmt_pul(v, "") for v in [res["rev"], res["cogs"], res["opex"], res["tax"]["total_tax"], res["net_profit"]]],
                    textposition="outside",
                )
            )
            fig_w.update_layout(
                height=330, margin=dict(l=10, r=10, t=15, b=20),
                plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", yaxis_title=curr,
            )
            st.plotly_chart(fig_w, use_container_width=True)

        st.subheader("🚨 Eng muhim 3 ta masala")
        for idx, m in enumerate(res["muammolar"][:3], start=1):
            render_issue_card(idx, m)

    # =====================================================
    # 2-BO'LIM: MA'LUMOT KIRITISH (EXCEL + QO'LDA + PROFIL)
    # =====================================================
    elif menu == "📥 Ma'lumot kiritish":
        tabs_list = ["📂 Excel yuklash (Eng oson)", "✍️ Jadvalda qo'lda kiritish"]
        if is_boss:
            tabs_list.append("🏢 Mijozlar, Jamoa va Sifat")
        tabs_in = st.tabs(tabs_list)

        with tabs_in[0]:
            st.markdown(
                """
                <div class="hint-box">
                    <b>4 varaqli yangi Excel shabloni:</b> Endi <i>Savdo</i>, <i>Doimiy xarajatlar</i> (ijara, oylik, kommunal),
                    <i>Qarzlar</i> va <i>Ombor</i> bir faylda qabul qilinadi. Bo'sh qatorlar avtomatik tozalanadi.
                </div>
                """,
                unsafe_allow_html=True,
            )
            col_dl, col_demo = st.columns(2)
            col_dl.download_button(
                "⬇️ Tayyor Excel shablonini yuklab olish (4 varaqli)",
                data=build_excel_template(),
                file_name="biznes_shablon_v2.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
            if col_demo.button("✨ 60 kunlik tayyor namuna ma'lumotlarni yuklash", use_container_width=True):
                load_demo_data(company["id"])
                st.success("Namuna ma'lumotlar yuklandi!")
                st.rerun()

            uploaded = st.file_uploader("Excel faylingizni (.xlsx) tanlang:", type=["xlsx", "xls"])
            mode = st.radio(
                "Yuklanganda eski savdo ma'lumotlari nima bo'lsin?",
                ["Eskisini yangisiga almashtirish", "Eskisining ustiga qo'shish (faqat savdo)"],
                horizontal=True,
            )
            if uploaded is not None and st.button("📥 Faylni o'qish va saqlash", type="primary"):
                try:
                    parsed = parse_uploaded_excel(uploaded.getvalue())
                    if not parsed["messages"]:
                        st.warning("Fayl ichidan mos ma'lumot topilmadi.")
                    else:
                        if not parsed["tx"].empty:
                            replace_transactions(company["id"], parsed["tx"]) if mode.startswith("Eskisini") else append_transactions(company["id"], parsed["tx"])
                        if not parsed["exp"].empty:
                            replace_fixed_expenses(company["id"], parsed["exp"])
                        if not parsed["debts"].empty:
                            replace_debts(company["id"], parsed["debts"])
                        if not parsed["inv"].empty:
                            replace_inventory(company["id"], parsed["inv"])
                        st.success("Muvaffaqiyatli yuklandi! " + " | ".join(parsed["messages"]))
                        st.rerun()
                except Exception as exc:
                    st.error(f"Faylni o'qishda xatolik: {exc}")

        with tabs_in[1]:
            st.caption("Excel kabi to'g'ridan-to'g'ri yozing, yangi qator (+) qo'shing va 'Saqlash' tugmasini bosing.")
            m1, m2, m3, m4 = st.tabs(["Savdo ro'yxati", "Doimiy xarajatlar", "Qarzlar ro'yxati", "Ombor ro'yxati"])

            with m1:
                edit_tx = tx_df[["tx_date", "category", "item_name", "qty", "revenue", "cogs", "opex"]].copy() if not tx_df.empty else pd.DataFrame(
                    columns=["tx_date", "category", "item_name", "qty", "revenue", "cogs", "opex"]
                )
                edit_tx.columns = ["Sana", "Bo'lim", "Mahsulot nomi", "Miqdor", "Tushum", "Tannarx", "Bevosita xarajat"]
                edited_tx = st.data_editor(edit_tx, num_rows="dynamic", use_container_width=True, key="ed_tx")
                if st.button("💾 Savdo jadvalini saqlash", type="primary"):
                    save_df = edited_tx.rename(columns={
                        "Sana": "tx_date", "Bo'lim": "category", "Mahsulot nomi": "item_name",
                        "Miqdor": "qty", "Tushum": "revenue", "Tannarx": "cogs", "Bevosita xarajat": "opex"
                    })
                    replace_transactions(company["id"], save_df)
                    st.success("Savdo ma'lumotlari saqlandi!")
                    st.rerun()

            with m2:
                st.caption("Ijara, xodimlar oyligi (FOT), kommunal to'lovlar, reklama va boshqa umumiy xarajatlarni shu yerga kiriting.")
                edit_e = exp_df[["exp_date", "category", "description", "amount"]].copy() if not exp_df.empty else pd.DataFrame(
                    columns=["exp_date", "category", "description", "amount"]
                )
                edit_e.columns = ["Sana", "Xarajat turi", "Izoh", "Summa"]
                edited_e = st.data_editor(
                    edit_e,
                    num_rows="dynamic",
                    use_container_width=True,
                    column_config={"Xarajat turi": st.column_config.SelectboxColumn(options=XARAJAT_TURLARI)},
                    key="ed_exp",
                )
                if st.button("💾 Doimiy xarajatlarni saqlash", type="primary"):
                    save_e = edited_e.rename(columns={"Sana": "exp_date", "Xarajat turi": "category", "Izoh": "description", "Summa": "amount"})
                    replace_fixed_expenses(company["id"], save_e)
                    st.success("Doimiy xarajatlar saqlandi!")
                    st.rerun()

            with m3:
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

            with m4:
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

        if is_boss:
            with tabs_in[2]:
                st.caption("360° diagnostika uchun mijozlar, jamoa va sifat ko'rsatkichlari. (Eslatma: agar 'Doimiy xarajatlar'da 'Ish haqi (FOT)' kiritilgan bo'lsa, tizim avtomatik o'sha real summani ishlatadi.)")
                with st.form("profile_form"):
                    st.markdown("#### 👥 Mijozlar va Reklama")
                    p1, p2, p3, p4 = st.columns(4)
                    davr = p1.number_input("Standart tahlil davri (kun)", 7, 365, int(prof["davr_kun"]))
                    j_mijoz = p2.number_input("Jami mijozlar soni", 1, 100000, int(prof["jami_mijozlar"]))
                    y_mijoz = p3.number_input("Yangi kelgan mijozlar", 0, 100000, int(prof["yangi_mijozlar"]))
                    q_mijoz = p4.number_input("Qayta xarid qilganlar", 0, 100000, int(prof["qayta_mijozlar"]))

                    p5, p6, p7 = st.columns(3)
                    rek = p5.number_input(f"Reklama xarajati ({curr})", 0.0, value=float(prof["reklama_xarajati"]), step=500_000.0)
                    davom = p6.number_input("Mijoz o'rtacha necha oy xarid qiladi?", 1.0, 120.0, float(prof["mijoz_davomiyligi_oy"]))
                    top3 = p7.slider("Top-3 mijoz savdoning necha % ini oladi?", 0, 100, int(prof["top3_mijoz_ulushi"]))

                    st.markdown("#### 🧑‍💼 Xodimlar va Ish sifati")
                    h1, h2, h3, h4 = st.columns(4)
                    xodim = h1.number_input("Xodimlar soni", 1, 10000, int(prof["xodimlar_soni"]))
                    oylik = h2.number_input(f"Oylik fondi — zaxira ({curr})", 0.0, value=float(prof["oylik_fondi"]), step=1_000_000.0)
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
        if res["tdf"].empty:
            st.info("Tanlangan davrda savdo ma'lumotlari topilmadi.")
            st.stop()

        s1, s2, s3 = st.tabs([
            "🏆 Eng foydali va zararli mahsulotlar",
            "⚖️ Zararsiz ishlash chegarasi",
            "📦 Bo'limlar bo'yicha tahlil",
        ])

        with s1:
            prod = res["prod_df"]
            k1, k2, k3 = st.columns(3)
            k1.metric("Asosiy (Top) mahsulotlar", f"{int((prod['Daraja'] == 'Asosiy (Top)').sum())} ta")
            mid_weak_cnt = int(prod["Daraja"].isin(["O'rtacha", "Zaif"]).sum())
            k2.metric("O'rtacha va zaif mahsulotlar", f"{mid_weak_cnt} ta")
            k3.metric("Zarar keltirayotganlar", f"{int((prod['Daraja'] == 'Zararli').sum())} ta")

            fig_p = go.Figure()
            fig_p.add_bar(x=prod["item_name"], y=prod["tushum"], name="Savdo (Tushum)", marker_color="#2563EB")
            fig_p.add_bar(
                x=prod["item_name"], y=prod["sof_foyda"], name="Mahsulot foydasi",
                marker_color=["#16A34A" if v >= 0 else "#DC2626" for v in prod["sof_foyda"]],
            )
            fig_p.update_layout(title="Mahsulotlar bo'yicha Savdo va Foyda", barmode="group", height=380, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", legend=dict(orientation="h", y=1.12))
            st.plotly_chart(fig_p, use_container_width=True)

            show_prod = prod[["item_name", "miqdor", "tushum", "sof_foyda", "Daraja", "Talab holati", "Maslahat"]].rename(
                columns={"item_name": "Mahsulot", "miqdor": "Sotilgan soni", "tushum": f"Savdo ({curr})", "sof_foyda": f"Foyda ({curr})"}
            )
            st.dataframe(show_prod, use_container_width=True, hide_index=True)

        with s2:
            st.markdown(
                """
                <div class="hint-box">
                    <b>Zararsiz ishlash chegarasi:</b> Endi barcha doimiy xarajatlar (ijara, oylik, kommunal, ijtimoiy soliq)
                    ham avtomatik hisobga olingan. Slayderlarni surib, xarajat o'zgarsa chegarangiz qayerga siljishini tekshiring.
                </div>
                """,
                unsafe_allow_html=True,
            )
            sl1, sl2 = st.columns(2)
            doimiy = sl1.number_input(f"Jami doimiy xarajatlar ({curr})", 0.0, value=float(res["bep_fixed"]), step=500_000.0)
            tannarx_foiz = sl2.slider("Tannarx savdoning necha % ini oladi?", 5, 95, int(clamp(res["var_ratio"] * 100, 5, 95)))

            cmr = 1.0 - (tannarx_foiz / 100.0)
            bep = (doimiy / cmr) if cmr > 0 else float("inf")
            zaxira = res["rev"] - bep if np.isfinite(bep) else -doimiy

            b1, b2, b3 = st.columns(3)
            b1.metric("Minimal kerakli savdo", fmt_pul(bep, curr) if np.isfinite(bep) else "Hisoblanmadi")
            b2.metric("Joriy davr savdosi", fmt_pul(res["rev"], curr))
            b3.metric("Xavfsizlik zaxirasi", fmt_pul(zaxira, curr))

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
                fig_b.update_layout(height=380, xaxis_title=f"Savdo hajmi ({curr})", yaxis_title=f"Summa ({curr})", plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", legend=dict(orientation="h", y=1.12))
                st.plotly_chart(fig_b, use_container_width=True)

        with s3:
            grp = res["tdf"].groupby("category", as_index=False).agg(
                Savdo=("revenue", "sum"), Tannarx=("cogs", "sum"), Xarajat=("opex", "sum"), Foyda=("foyda", "sum")
            ).sort_values("Savdo", ascending=False)
            fig_g = go.Figure(
                go.Bar(
                    x=grp["category"], y=grp["Foyda"],
                    marker_color=["#16A34A" if v >= 0 else "#DC2626" for v in grp["Foyda"]],
                    text=[fmt_pul(v, "") for v in grp["Foyda"]], textposition="outside",
                )
            )
            fig_g.update_layout(title="Bo'limlar bo'yicha Foyda", height=360, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF")
            st.plotly_chart(fig_g, use_container_width=True)
            st.dataframe(grp.rename(columns={"category": "Bo'lim"}), use_container_width=True, hide_index=True)

    # =====================================================
    # 4-BO'LIM: XARAJATLAR VA O'ZBEKISTON SOLIQLARI (YANGI!)
    # =====================================================
    elif menu == "💸 Xarajatlar va Soliqlar":
        tax = res["tax"]
        t_tax, t_exp = st.tabs(["🏛️ O'zbekiston Soliq Kalkulyatori", "🧾 Doimiy Xarajatlar Tahlili"])

        with t_tax:
            st.markdown(
                """
                <div class="hint-box">
                    <b>O'zbekiston soliq tizimi asosida haqiqiy sof foyda:</b> Korxonangizning soliq rejimini tanlang —
                    tizim avtomatik ravishda <b>Aylanmadan soliq (4%)</b> yoki <b>QQS (12%) + Foyda solig'i (15%)</b> hamda
                    xodimlar oyligidan <b>Ijtimoiy soliq (12%)</b> ni hisoblab, cho'ntagingizda qoladigan real foydani chiqaradi.
                </div>
                """,
                unsafe_allow_html=True,
            )

            with st.form("tax_settings_form"):
                tc1, tc2 = st.columns([2, 1.2])
                cur_regime = company.get("tax_regime", SOLIQ_REJIMLARI[0])
                if cur_regime not in SOLIQ_REJIMLARI:
                    cur_regime = SOLIQ_REJIMLARI[0]
                sel_regime = tc1.selectbox("Korxonangizning soliq rejimi:", SOLIQ_REJIMLARI, index=SOLIQ_REJIMLARI.index(cur_regime))
                inc_soc = tc2.checkbox("Ijtimoiy soliqni (FOT × 12%) qo'shish", value=bool(company.get("include_payroll_tax", 1)))
                if st.form_submit_button("💾 Soliq rejimini saqlash", type="primary"):
                    update_company_tax(company["id"], sel_regime, inc_soc)
                    st.success("Soliq rejimi yangilandi!")
                    st.rerun()

            # Asosiy soliq kartalari
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Soliqdan oldingi foyda", fmt_pul(res["pre_tax_profit"], curr))
            k2.metric("Jami soliqlar", fmt_pul(tax["total_tax"], curr), delta=f"Savdoning {tax['tax_burden_pct']:.1f}% i", delta_color="off")
            k3.metric("Haqiqiy sof foyda", fmt_pul(res["net_profit"], curr), delta=f"Marja: {res['net_margin']:.1f}%")
            k4.metric("FOT (Oylik fondi)", fmt_pul(res["effective_payroll"], curr), delta=f"Ijtimoiy soliq: {fmt_pul(tax['social_tax'], curr)}", delta_color="off")

            st.subheader("⚖️ Soliq rejimlarini solishtirish (4% vs QQS 12% + Foyda 15%)")
            cmp_df = res["tax_compare_df"]
            ayl_net = float(cmp_df.iloc[0]["Soliqdan keyingi sof foyda"])
            qqs_net = float(cmp_df.iloc[1]["Soliqdan keyingi sof foyda"])
            diff = abs(ayl_net - qqs_net)
            if res["rev"] > 0:
                better = "Aylanmadan soliq (4%)" if ayl_net >= qqs_net else "QQS 12% + Foyda 15%"
                st.success(f"💡 Joriy ko'rsatkichlaringiz bo'yicha **{better}** rejimi **{fmt_pul(diff, curr)}** ko'proq sof foyda qoldiradi (yillik aylanma 1 mlrd so'mgacha bo'lsa 4% tanlash mumkin).")

            st.dataframe(cmp_df, use_container_width=True, hide_index=True)

            if tax["tax_regime"] == "Umumbelgilangan (QQS 12% + Foyda 15%)":
                st.caption(
                    f"QQS hisob-kitobi: Sotuvdan QQS ({fmt_pul(tax['vat_out'], curr)}) − "
                    f"Tannarx/xariddan hisobga olinadigan QQS ({fmt_pul(tax['vat_in'], curr)}) = "
                    f"Byudjetga QQS ({fmt_pul(tax['vat_payable'], curr)}). Foyda solig'i (15%): {fmt_pul(tax['profit_tax'], curr)}."
                )

        with t_exp:
            e1, e2, e3 = st.columns(3)
            e1.metric("Doimiy xarajatlar (tanlangan davr)", fmt_pul(res["fixed_opex"], curr))
            e2.metric("Bevosita savdo xarajatlari", fmt_pul(res["tx_opex"], curr))
            e3.metric("Jami OPEX (savdoga nisbatan)", f"{(res['opex'] / res['rev'] * 100.0):.1f}%" if res["rev"] > 0 else "0%")

            if res["exp_by_cat"].empty:
                st.info("Tanlangan davrda doimiy xarajatlar kiritilmagan. '📥 Ma'lumot kiritish -> Doimiy xarajatlar' bo'limidan qo'shing.")
            else:
                ec_left, ec_right = st.columns([1.2, 1])
                with ec_left:
                    fig_e = go.Figure(
                        go.Bar(
                            x=res["exp_by_cat"]["category"],
                            y=res["exp_by_cat"]["Summa"],
                            marker_color="#D97706",
                            text=[fmt_pul(v, "") for v in res["exp_by_cat"]["Summa"]],
                            textposition="outside",
                        )
                    )
                    fig_e.update_layout(title="Doimiy xarajatlar tarkibi", height=360, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF")
                    st.plotly_chart(fig_e, use_container_width=True)
                with ec_right:
                    st.markdown("**Xarajatlar ro'yxati:**")
                    show_e = res["edf"][["exp_date", "category", "description", "amount"]].rename(
                        columns={"exp_date": "Sana", "category": "Tur", "description": "Izoh", "amount": f"Summa ({curr})"}
                    )
                    st.dataframe(show_e, use_container_width=True, hide_index=True)

    # =====================================================
    # 5-BO'LIM: PUL, QARZ VA OMBOR
    # =====================================================
    elif menu == "💰 Pul, Qarz va Ombor":
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Bizga qarzdorlar", fmt_pul(res["receivables"], curr), delta=f"Kechikkan: {fmt_pul(res['overdue_rec'], curr)}" if res["overdue_rec"] > 0 else "Hammasi muddatida", delta_color="inverse" if res["overdue_rec"] > 0 else "normal")
        q2.metric("Bizning qarzlarimiz", fmt_pul(res["payables"], curr))
        q3.metric("Ombordagi tovar qiymati", fmt_pul(res["inv_val"], curr))
        q4.metric("Pul aylanish vaqti", f"{res['pul_aylanish_kun']:.0f} kun")

        st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        p_tab1, p_tab2, p_tab3 = st.tabs(["🔄 Pul qayerda to'xtab qolyapti?", "📋 Qarzlar nazorati", "📦 Ombor va sotilmagan tovarlar"])

        with p_tab1:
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
    # 6-BO'LIM: MUAMMOLAR, REJA, PROGNOZ VA HISOBOT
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
                f3.metric("Yomon holatda (stress-test)", fmt_pul(fc["Yomon holat"].sum(), curr))

                fig_f = go.Figure()
                fig_f.add_scatter(x=fc["Oy"], y=fc["Reja bajarilganda"], name="Reja bajarilganda (Yaxshi)", mode="lines+markers", line=dict(color="#16A34A", width=3))
                fig_f.add_scatter(x=fc["Oy"], y=fc["Hozirgi holat"], name="Hozirgi holat (O'rtacha)", mode="lines+markers", line=dict(color="#2563EB", width=2.5))
                fig_f.add_scatter(x=fc["Oy"], y=fc["Yomon holat"], name="Yomon holat (Bozor tushsa)", mode="lines+markers", line=dict(color="#DC2626", dash="dash"))
                fig_f.add_hline(y=0, line_dash="dot", line_color="#64748B")
                fig_f.update_layout(title="Kelgusi 12 oylik Sof Foyda prognozi (soliqdan keyin)", height=400, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", legend=dict(orientation="h", y=1.12))
                st.plotly_chart(fig_f, use_container_width=True)

        with r4:
            st.markdown(
                """
                <div class="hint-box">
                    <b>Yangilangan Unicode PDF & 6 varaqli Excel:</b> Endi 1C dan yuklangan kirill (ruscha) va o'zbekcha
                    mahsulot nomlari PDF hisobotda 100% aniq chiqadi, soliq hisobi va doimiy xarajatlar ham kiritilgan.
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
                    st.warning("PDF uchun requirements.txt faylida 'fpdf2' bo'lishi kerak.")
            with dl2:
                xl_data = build_excel_report(company, res)
                st.download_button(
                    "📊 To'liq Excel hisobotni yuklab olish (6 varaqli)",
                    data=xl_data,
                    file_name=f"{safe_fn}_tahlil.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )

    # =====================================================
    # 7-BO'LIM: 1C INTEGRATSIYA
    # =====================================================
    elif menu == "🔌 1C Integratsiya":
        onec_cfg = load_onec_settings(company["id"])

        if onec_cfg.get("last_sync_at"):
            st.success(f"Oxirgi 1C sinxronizatsiya: **{onec_cfg['last_sync_at']}** — {onec_cfg.get('last_sync_status', '')}")

        tab_1c_file, tab_1c_odata, tab_1c_bridge = st.tabs([
            "📄 1C Hisobotini Yuklash (Eng oson)",
            "🌐 Jonli 1C OData Ulanish (Shifrlangan)",
            "💻 Lokal 1C uchun Avto-Ko'prik",
        ])

        with tab_1c_file:
            st.markdown(
                """
                <div class="hint-box">
                    <b>1C:Buxgalteriya 8.3, 1C:UT va 1UZ uchun tayyor aqlli yuklash:</b>
                    1C dan chiqarilgan hisobotni tahrirlamasdan yuklang — shapka, Debet/Kredit va <i>Итого</i> qatorlari o'zi tozalanadi.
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
            )
            hint_map = {
                "Avtomatik aniqlash (tavsiya etiladi)": "auto",
                "Faqat Savdo (Валовая прибыль / Продажи)": "sales",
                "Faqat Qarzlar (Взаиморасчеты / ОСВ)": "debts",
                "Faqat Ombor (Остатки товаров)": "inv",
            }
            report_hint_lbl = sc2.selectbox("Hisobot turi", list(hint_map.keys()), label_visibility="collapsed")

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
                        st.warning("Fayl ichidan 1C ustunlari topilmadi.")
                    else:
                        st.info("Aniqlangan ma'lumotlar: " + " | ".join(parsed_1c["messages"]))
                        p_cols = st.columns(3)
                        p_cols[0].metric("Topilgan savdo qatorlari", f"{len(parsed_1c['tx'])} ta")
                        p_cols[1].metric("Topilgan qarz qatorlari", f"{len(parsed_1c['debts'])} ta")
                        p_cols[2].metric("Topilgan ombor tovarlari", f"{len(parsed_1c['inv'])} ta")

                        with st.expander("👀 Saqlashdan oldin o'qilgan ma'lumotlarni ko'rish"):
                            if not parsed_1c["tx"].empty:
                                st.dataframe(parsed_1c["tx"].head(10), use_container_width=True, hide_index=True)
                            if not parsed_1c["debts"].empty:
                                st.dataframe(parsed_1c["debts"].head(10), use_container_width=True, hide_index=True)
                            if not parsed_1c["inv"].empty:
                                st.dataframe(parsed_1c["inv"].head(10), use_container_width=True, hide_index=True)

                        if st.button("📥 1C ma'lumotlarini bazaga saqlash", type="primary", use_container_width=True):
                            if not parsed_1c["tx"].empty:
                                replace_transactions(company["id"], parsed_1c["tx"]) if onec_mode.startswith("Eskisini") else append_transactions(company["id"], parsed_1c["tx"])
                            if not parsed_1c["debts"].empty:
                                replace_debts(company["id"], parsed_1c["debts"])
                            if not parsed_1c["inv"].empty:
                                replace_inventory(company["id"], parsed_1c["inv"])
                            onec_cfg["last_sync_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                            onec_cfg["last_sync_status"] = "1C Excel: " + "; ".join(parsed_1c["messages"])
                            save_onec_settings(company["id"], onec_cfg)
                            st.success("1C ma'lumotlari saqlandi!")
                            st.rerun()
                except Exception as exc:
                    st.error(f"1C faylini o'qishda xatolik: {exc}")

        with tab_1c_odata:
            st.markdown(
                """
                <div class="hint-box">
                    <b>🔒 Xavfsiz OData ulanish:</b> 1C parolingiz bazada ochiq matnda emas, shifrlangan holda saqlanadi.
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
                o_url = st.text_input("1C OData server manzili", value=onec_cfg.get("odata_url", ""), placeholder="https://1c.korxonam.uz/buh/odata/standard.odata")
                oc1, oc2 = st.columns(2)
                o_user = oc1.text_input("1C Login", value=onec_cfg.get("odata_user", ""))
                o_pass = oc2.text_input("1C Parol (bazada shifrlanadi)", value=onec_cfg.get("odata_pass", ""), type="password")

                with st.expander("⚙️ OData jadval nomlari"):
                    def_s = onec_cfg["sales_entity"] if selected_preset == cur_preset and onec_cfg.get("sales_entity") else preset_vals["sales_entity"]
                    def_i = onec_cfg["inv_entity"] if selected_preset == cur_preset and onec_cfg.get("inv_entity") else preset_vals["inv_entity"]
                    def_d = onec_cfg["debts_entity"] if selected_preset == cur_preset and onec_cfg.get("debts_entity") else preset_vals["debts_entity"]
                    s_ent = st.text_input("Savdo obyekti", value=def_s)
                    d_ent = st.text_input("Qarzlar obyekti", value=def_d)
                    i_ent = st.text_input("Ombor obyekti", value=def_i)

                if st.form_submit_button("💾 Sozlamalarni shifrlab saqlash", type="primary"):
                    onec_cfg.update({
                        "config_type": selected_preset, "odata_url": o_url.strip(), "odata_user": o_user.strip(),
                        "odata_pass": o_pass, "sales_entity": s_ent.strip(), "debts_entity": d_ent.strip(), "inv_entity": i_ent.strip(),
                    })
                    save_onec_settings(company["id"], onec_cfg)
                    st.success("1C sozlamalari shifrlanib saqlandi!")
                    st.rerun()

            days_sync = st.slider("Necha kunlik savdoni tortish?", 7, 180, 30, 1)
            btn_test, btn_sync = st.columns(2)
            if btn_test.button("🔍 Ulanishni tekshirish", use_container_width=True):
                if not onec_cfg.get("odata_url"):
                    st.warning("Avval OData manzilini saqlang.")
                else:
                    ok_t, msg_t, ents = test_1c_odata_connection(onec_cfg["odata_url"], onec_cfg["odata_user"], onec_cfg["odata_pass"])
                    st.success(msg_t) if ok_t else st.error(msg_t)
                    if ok_t and ents:
                        with st.expander(f"Topilgan 1C obyektlari ({len(ents)} ta)"):
                            st.write(", ".join(ents[:60]))

            if btn_sync.button("🔄 1C dan hozir tortish", type="primary", use_container_width=True):
                if not onec_cfg.get("odata_url"):
                    st.warning("Avval OData manzilini saqlang.")
                else:
                    sync_res = sync_from_1c_odata(
                        onec_cfg["odata_url"], onec_cfg["odata_user"], onec_cfg["odata_pass"],
                        onec_cfg["sales_entity"], onec_cfg["inv_entity"], onec_cfg["debts_entity"], days_back=days_sync,
                    )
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

        with tab_1c_bridge:
            st.markdown(
                """
                <div class="hint-box">
                    <b>Yangilangan Lokal 1C Ko'prik (v2):</b> Endi ofis kompyuteridagi <code>C:\\1C_Export</code> papkasidan
                    nafaqat <b>Savdo</b>, balki <b>Qarzlar (OSV)</b> va <b>Ombor</b> qoldiqlarini ham bir vaqtda Supabase'ga yuboradi.
                </div>
                """,
                unsafe_allow_html=True,
            )
            bridge_code = build_local_1c_bridge_script(company["id"], company["name"])
            st.download_button(
                "⬇️ Tayyor Lokal 1C Ko'prik (v2) skriptini yuklab olish",
                data=bridge_code.encode("utf-8"),
                file_name=f"sync_1c_bridge_{company['id']}.py",
                mime="text/x-python",
                type="primary",
                use_container_width=True,
            )
            with st.expander("👁️ Skript kodini ko'rish"):
                st.code(bridge_code, language="python")

    # =====================================================
    # 8-BO'LIM: JAMOA VA ROLLAR (RBAC — FAQAT RAHBAR UCHUN)
    # =====================================================
    elif menu == "👥 Jamoa va Rollar":
        st.markdown(
            """
            <div class="hint-box">
                <b>Jamoaviy ishlash (Rahbar va Buxgalter):</b>
                Buxgalteringizni uning tizimdagi <code>@login</code>i orqali korxonaga qo'shing.
                <ul>
                    <li><b>🧾 Buxgalter:</b> Faqat Excel/1C yuklaydi, savdo, xarajat, qarz va omborni kiritadi — korxona foydasi, 360° prognoz va o'chirish huquqi yopiq bo'ladi.</li>
                    <li><b>👑 Rahbar:</b> Barcha moliyaviy tahlil, soliqlar, 360° diagnostika, PDF hisobot va jamoani boshqaradi.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if is_guest:
            st.warning("Jamoa qo'shish uchun avval doimiy login-parol bilan ro'yxatdan o'ting.")
            st.stop()

        with st.form("add_member_form", clear_on_submit=True):
            mc1, mc2, mc3 = st.columns([2, 1.2, 1])
            m_login = mc1.text_input("Xodimning tizimdagi logini", placeholder="Masalan: buxgalter_ali")
            m_role = mc2.selectbox("Roli", ROLLAR, index=1)
            mc3.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
            if mc3.form_submit_button("➕ Qo'shish", type="primary", use_container_width=True):
                ok_m, msg_m = add_company_member_by_username(company["id"], user_id, m_login, m_role)
                if ok_m:
                    st.success(msg_m)
                    st.rerun()
                else:
                    st.error(msg_m)

        st.subheader("Korxonaga biriktirilgan xodimlar")
        members = list_company_members(company["id"])
        if not members:
            st.info("Hozircha bu korxonaga boshqa xodim qo'shilmagan — faqat siz (Rahbar) kirishingiz mumkin.")
        else:
            for mem in members:
                with st.container(border=True):
                    r_col1, r_col2, r_col3 = st.columns([2.5, 1.2, 1])
                    r_col1.markdown(f"**{mem['full_name']}** (`@{mem['username']}`)  •  Qo'shilgan: `{mem['added_at']}`")
                    r_col2.markdown(f"Rol: **{'👑 Rahbar' if mem['role'] == 'Rahbar' else '🧾 Buxgalter'}**")
                    if r_col3.button("🗑️ Olib tashlash", key=f"rm_mem_{mem['user_id']}", use_container_width=True):
                        remove_company_member(company["id"], mem["user_id"])
                        st.success(f"{mem['full_name']} korxonadan chiqarildi.")
                        st.rerun()


if __name__ == "__main__":
    main()
