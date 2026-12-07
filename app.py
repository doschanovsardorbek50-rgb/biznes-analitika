"""
app.py — Biznes Yordamchi (v3 — Zamonaviy Tijoriy SaaS Dizayni)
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
# 1. SAHIFA SOZLAMALARI VA FINTECH SAAS DIZAYN TIZIMI (CSS)
# =========================================================
st.set_page_config(
    page_title="Biznes Yordamchi — Moliyaviy Boshqaruv Platformasi",
    page_icon="◆",
    layout="wide",
    initial_sidebar_state="expanded",
)

def brand_logo_svg(size: int = 36) -> str:
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 36 36" fill="none" xmlns="http://www.w3.org/2000/svg">'
        f'<rect width="36" height="36" rx="10" fill="url(#by_grad_{size})"/>'
        f'<path d="M10 24.5V17.5C10 16.95 10.45 16.5 11 16.5H13.5C14.05 16.5 14.5 16.95 14.5 17.5V24.5" stroke="white" stroke-width="2.1" stroke-linecap="round"/>'
        f'<path d="M16.25 24.5V13.5C16.25 12.95 16.7 12.5 17.25 12.5H19.75C20.3 12.5 20.75 12.95 20.75 13.5V24.5" stroke="white" stroke-width="2.1" stroke-linecap="round"/>'
        f'<path d="M22.5 24.5V10.5C22.5 9.95 22.95 9.5 23.5 9.5H25.2C25.75 9.5 26.2 9.95 26.2 10.5V24.5" stroke="#93C5FD" stroke-width="2.1" stroke-linecap="round"/>'
        f'<line x1="8.5" y1="25.5" x2="27.5" y2="25.5" stroke="white" stroke-width="1.9" stroke-linecap="round"/>'
        f'<defs><linearGradient id="by_grad_{size}" x1="0" y1="0" x2="36" y2="36" gradientUnits="userSpaceOnUse">'
        f'<stop stop-color="#0F172A"/><stop offset="1" stop-color="#2563EB"/>'
        f'</linearGradient></defs></svg>'
    )


def render_html(markup: str):
    """HTML ichidagi ortiqcha bo'sh joylarni tozalab chiqaradi (Markdown kod bloki xatosini 100% oldini oladi)."""
    compact = "".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(compact, unsafe_allow_html=True)

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    :root {
        --bg-page: #F8FAFC;
        --bg-card: #FFFFFF;
        --border-subtle: #E2E8F0;
        --border-strong: #CBD5E1;
        --text-main: #0F172A;
        --text-secondary: #475569;
        --text-muted: #64748B;
        --brand-primary: #1D4ED8;
        --brand-hover: #1E40AF;
        --brand-soft: #EFF6FF;
        --good-bg: #ECFDF5;
        --good-text: #047857;
        --warn-bg: #FFFBEB;
        --warn-text: #B45309;
        --bad-bg: #FFF1F2;
        --bad-text: #BE123C;
    }

    /* Umumiy shrift va toza fon */
    html, body, [class*="css"], .stApp {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
        color: var(--text-main);
    }
    .stApp {
        background-color: var(--bg-page);
    }
    .block-container {
        padding-top: 3.4rem !important;
        padding-bottom: 3rem !important;
        max-width: 1260px;
    }

    /* Streamlit ortiqcha bezaklari va footerini yashirish */
    [data-testid="stDecoration"] { display: none !important; }
    footer { visibility: hidden !important; height: 0 !important; }
    header[data-testid="stHeader"] {
        background-color: rgba(248, 250, 252, 0.85) !important;
        backdrop-filter: blur(8px);
    }

    /* Barcha asosiy tugmalar — qizil emas, jiddiy korporativ ko'k */
    button[kind="primary"],
    button[data-testid="stBaseButton-primary"],
    button[data-testid="stBaseButton-primaryFormSubmit"],
    button[data-testid="baseButton-primary"],
    button[data-testid="baseButton-primaryFormSubmit"] {
        background: linear-gradient(180deg, #2563EB 0%, #1D4ED8 100%) !important;
        color: #FFFFFF !important;
        border: 1px solid #1D4ED8 !important;
        border-radius: 10px !important;
        font-weight: 600 !important;
        font-size: 0.90rem !important;
        padding: 0.52rem 1.05rem !important;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08) !important;
        transition: all 0.16s ease !important;
    }
    button[kind="primary"]:hover,
    button[data-testid="stBaseButton-primary"]:hover,
    button[data-testid="stBaseButton-primaryFormSubmit"]:hover,
    button[data-testid="baseButton-primary"]:hover,
    button[data-testid="baseButton-primaryFormSubmit"]:hover {
        background: linear-gradient(180deg, #1D4ED8 0%, #1E40AF 100%) !important;
        border-color: #1E40AF !important;
        box-shadow: 0 4px 12px rgba(29, 78, 216, 0.22) !important;
        transform: translateY(-1px);
    }

    /* Ikkilamchi tugmalar */
    button[kind="secondary"],
    button[data-testid="stBaseButton-secondary"],
    button[data-testid="baseButton-secondary"] {
        background-color: #FFFFFF !important;
        color: #1E293B !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 10px !important;
        font-weight: 500 !important;
        font-size: 0.88rem !important;
        transition: all 0.15s ease !important;
    }
    button[kind="secondary"]:hover,
    button[data-testid="stBaseButton-secondary"]:hover,
    button[data-testid="baseButton-secondary"]:hover {
        background-color: #F8FAFC !important;
        border-color: #94A3B8 !important;
        color: #0F172A !important;
    }

    /* Input va Selectbox lar */
    div[data-baseweb="input"] > div,
    div[data-baseweb="select"] > div {
        border-radius: 10px !important;
        border-color: #CBD5E1 !important;
        background-color: #FFFFFF !important;
    }
    div[data-baseweb="input"] > div:focus-within,
    div[data-baseweb="select"] > div:focus-within {
        border-color: #2563EB !important;
        box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12) !important;
    }

    /* Yon menyu (Minimalist SaaS Sidebar) */
    section[data-testid="stSidebar"] {
        background-color: #FFFFFF !important;
        border-right: 1px solid #E2E8F0 !important;
    }
    section[data-testid="stSidebar"] > div:first-child {
        padding-top: 1.1rem;
    }
    .brand-bar {
        display: flex;
        align-items: center;
        gap: 11px;
        padding: 4px 2px 14px 2px;
        border-bottom: 1px solid #F1F5F9;
        margin-bottom: 14px;
    }
    .brand-name {
        font-size: 1.05rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.02em;
        line-height: 1.15;
    }
    .brand-tag {
        font-size: 0.72rem;
        font-weight: 500;
        color: #64748B;
        margin-top: 2px;
    }

    /* Radio menyuni toza SaaS navigatsiyaga aylantirish (dumaloq belgisiz!) */
    section[data-testid="stSidebar"] .stRadio > div {
        gap: 3px !important;
    }
    section[data-testid="stSidebar"] .stRadio div[role="radiogroup"] label > div:first-child {
        display: none !important;
    }
    section[data-testid="stSidebar"] .stRadio label {
        width: 100% !important;
        background-color: transparent !important;
        border: 1px solid transparent !important;
        border-radius: 9px !important;
        padding: 9px 12px !important;
        margin: 0 !important;
        color: #475569 !important;
        font-size: 0.89rem !important;
        font-weight: 500 !important;
        transition: all 0.14s ease !important;
        cursor: pointer;
    }
    section[data-testid="stSidebar"] .stRadio label:hover {
        background-color: #F8FAFC !important;
        color: #0F172A !important;
    }
    section[data-testid="stSidebar"] .stRadio label:has(input:checked) {
        background-color: #EFF6FF !important;
        color: #1D4ED8 !important;
        border-color: #DBEAFE !important;
        font-weight: 600 !important;
    }
    section[data-testid="stSidebar"] .stRadio label:has(input:checked) p {
        color: #1D4ED8 !important;
        font-weight: 600 !important;
    }

    /* Foydalanuvchi va baza holati */
    .account-card {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 11px 13px;
        margin: 10px 0 12px 0;
    }
    .account-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
    }
    .account-name {
        font-size: 0.88rem;
        font-weight: 700;
        color: #0F172A;
        margin: 0;
    }
    .account-sub {
        font-size: 0.76rem;
        color: #64748B;
        margin: 2px 0 0 0;
    }
    .role-badge {
        font-size: 0.70rem;
        font-weight: 700;
        padding: 2px 8px;
        border-radius: 999px;
        letter-spacing: 0.01em;
        white-space: nowrap;
    }
    .role-boss { background: #DBEAFE; color: #1E40AF; }
    .role-acc  { background: #FEF3C7; color: #92400E; }

    .status-dot-wrap {
        display: flex;
        align-items: center;
        gap: 6px;
        font-size: 0.75rem;
        font-weight: 500;
        color: #475569;
        margin-top: 8px;
        padding-top: 8px;
        border-top: 1px solid #E2E8F0;
    }
    .dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        display: inline-block;
    }
    .dot-green { background-color: #10B981; box-shadow: 0 0 0 3px #D1FAE5; }
    .dot-slate { background-color: #94A3B8; box-shadow: 0 0 0 3px #E2E8F0; }

    /* Minimalist Executive Page Header */
    .page-header {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        padding: 18px 22px;
        margin-bottom: 16px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }
    .page-header-top {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
    }
    .page-title {
        font-size: 1.42rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.025em;
        margin: 0;
    }
    .meta-pills {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 7px;
        margin-top: 8px;
    }
    .meta-pill {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        font-size: 0.77rem;
        font-weight: 600;
        color: #475569;
        background: #F1F5F9;
        border: 1px solid #E2E8F0;
        border-radius: 999px;
        padding: 3px 10px;
    }
    .meta-pill-score-good { background: #ECFDF5; color: #047857; border-color: #A7F3D0; }
    .meta-pill-score-warn { background: #FFFBEB; color: #B45309; border-color: #FDE68A; }
    .meta-pill-score-bad  { background: #FFF1F2; color: #BE123C; border-color: #FECDD3; }

    /* Fintech KPI Kartalari */
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        padding: 18px 20px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        height: 100%;
        transition: border-color 0.16s ease, box-shadow 0.16s ease;
    }
    .kpi-card:hover {
        border-color: #CBD5E1;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.05);
    }
    .kpi-label {
        font-size: 0.76rem;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #64748B;
        font-weight: 600;
        margin-bottom: 8px;
    }
    .kpi-value {
        font-size: 1.44rem;
        font-weight: 700;
        color: #0F172A;
        letter-spacing: -0.02em;
        font-variant-numeric: tabular-nums;
        margin-bottom: 10px;
        line-height: 1.2;
    }
    .kpi-pill {
        display: inline-block;
        font-size: 0.76rem;
        font-weight: 600;
        padding: 3px 9px;
        border-radius: 999px;
        line-height: 1.3;
    }
    .kpi-good  { background: var(--good-bg); color: var(--good-text); }
    .kpi-warn  { background: var(--warn-bg); color: var(--warn-text); }
    .kpi-bad   { background: var(--bad-bg);  color: var(--bad-text);  }
    .kpi-muted { background: #F1F5F9; color: #475569; }

    /* Bo'lim sarlavhalari */
    .sec-title {
        font-size: 1.02rem;
        font-weight: 700;
        color: #0F172A;
        letter-spacing: -0.015em;
        margin: 0 0 2px 0;
    }
    .sec-sub {
        font-size: 0.82rem;
        color: #64748B;
        margin: 0 0 12px 0;
    }

    /* Muammo va tavsiya kartalari */
    .issue-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 13px;
        padding: 16px 18px;
        margin-bottom: 11px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }
    .issue-top {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 7px;
        margin-bottom: 8px;
    }
    .sev-tag {
        font-size: 0.72rem;
        font-weight: 700;
        padding: 2px 9px;
        border-radius: 999px;
    }
    .sev-high { background: #FFF1F2; color: #BE123C; }
    .sev-mid  { background: #FFFBEB; color: #B45309; }
    .sev-low  { background: #ECFDF5; color: #047857; }
    .issue-meta {
        font-size: 0.76rem;
        color: #64748B;
        font-weight: 500;
    }
    .issue-title {
        font-size: 0.98rem;
        font-weight: 700;
        color: #0F172A;
        margin-bottom: 8px;
    }
    .issue-body {
        font-size: 0.88rem;
        color: #475569;
        line-height: 1.5;
        margin-bottom: 5px;
    }
    .issue-action {
        font-size: 0.88rem;
        color: #0F172A;
        line-height: 1.5;
        margin-bottom: 9px;
    }
    .issue-impact {
        display: inline-block;
        background: #ECFDF5;
        color: #047857;
        font-size: 0.80rem;
        font-weight: 600;
        padding: 4px 10px;
        border-radius: 8px;
    }

    /* Toza yordamchi izoh qutisi */
    .callout-box {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-left: 3px solid #2563EB;
        border-radius: 10px;
        padding: 13px 16px;
        color: #334155;
        margin-bottom: 14px;
        font-size: 0.88rem;
        line-height: 1.5;
    }
    .callout-box b { color: #0F172A; }

    /* Zamonaviy Segmented Tablar (barcha Streamlit versiyalari uchun qizil chiziqsiz) */
    div[data-baseweb="tab-list"] {
        gap: 4px !important;
        background-color: #F1F5F9 !important;
        padding: 4px !important;
        border-radius: 11px !important;
        border: 1px solid #E2E8F0 !important;
        width: fit-content !important;
        max-width: 100% !important;
    }
    button[data-baseweb="tab"],
    div[data-baseweb="tab-list"] button {
        background-color: transparent !important;
        border: none !important;
        border-radius: 8px !important;
        padding: 7px 15px !important;
        font-size: 0.86rem !important;
        font-weight: 600 !important;
        color: #475569 !important;
        height: auto !important;
    }
    button[data-baseweb="tab"]:hover {
        color: #0F172A !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        background-color: #FFFFFF !important;
        color: #1D4ED8 !important;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.10) !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] p {
        color: #1D4ED8 !important;
        font-weight: 600 !important;
    }
    div[data-baseweb="tab-highlight"],
    div[data-baseweb="tab-border"] {
        display: none !important;
        background-color: transparent !important;
        height: 0 !important;
    }

    /* Standart st.metric kartalarini moslashtirish */
    div[data-testid="stMetric"] {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        padding: 15px 17px;
        border-radius: 13px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.78rem !important;
        color: #64748B !important;
        font-weight: 600 !important;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.32rem !important;
        font-weight: 700 !important;
        color: #0F172A !important;
        font-variant-numeric: tabular-nums;
    }

    /* Kirish ekrani (Auth SaaS Card) */
    .auth-brand {
        display: flex;
        flex-direction: column;
        align-items: center;
        text-align: center;
        margin: 12px 0 22px 0;
    }
    .auth-title {
        font-size: 1.65rem;
        font-weight: 800;
        color: #0F172A;
        letter-spacing: -0.03em;
        margin: 12px 0 4px 0;
    }
    .auth-sub {
        font-size: 0.92rem;
        color: #64748B;
        margin: 0;
        max-width: 400px;
    }
    .auth-trust {
        display: flex;
        justify-content: center;
        gap: 16px;
        flex-wrap: wrap;
        margin-top: 16px;
        font-size: 0.77rem;
        color: #64748B;
    }

    /* Expander va konteynerlar */
    div[data-testid="stExpander"] {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0 !important;
        border-radius: 11px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 14px !important;
        border-color: #E2E8F0 !important;
        background-color: #FFFFFF;
    }
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Yagona korporativ ranglar palitrasi (Plotly grafiklari uchun)
PALETTE = {
    "primary": "#2563EB",
    "primary_soft": "#BFDBFE",
    "navy": "#0F172A",
    "emerald": "#10B981",
    "amber": "#F59E0B",
    "rose": "#F43F5E",
    "violet": "#7C3AED",
    "slate": "#64748B",
    "grid": "#F1F5F9",
}


# =========================================================
# 2. YORDAMCHI UI VA GRAFIK KOMPONENTLARI
# =========================================================
def style_plotly_fig(fig: go.Figure, height: int = 340, yaxis_title: str = "", show_legend: bool = True) -> go.Figure:
    """Barcha Plotly grafiklariga yagona toza Fintech ko'rinishini beradi."""
    fig.update_layout(
        height=height,
        font=dict(family="Inter, sans-serif", size=12, color="#475569"),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        margin=dict(l=8, r=8, t=28 if show_legend else 14, b=16),
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.03,
            xanchor="left",
            x=0,
            font=dict(size=11.5, color="#475569"),
            bgcolor="rgba(0,0,0,0)",
        ),
        hoverlabel=dict(
            bgcolor="#0F172A",
            bordercolor="#0F172A",
            font=dict(family="Inter, sans-serif", size=12, color="#FFFFFF"),
        ),
        xaxis=dict(
            showgrid=False,
            linecolor="#E2E8F0",
            tickfont=dict(size=11, color="#64748B"),
        ),
        yaxis=dict(
            title=dict(text=yaxis_title, font=dict(size=11, color="#64748B")),
            showgrid=True,
            gridcolor=PALETTE["grid"],
            zeroline=True,
            zerolinecolor="#CBD5E1",
            tickfont=dict(size=11, color="#64748B"),
        ),
    )
    return fig


def render_kpi_card(label: str, value: str, note: str, tone: str = "muted"):
    tone_cls = {"good": "kpi-good", "warn": "kpi-warn", "bad": "kpi-bad"}.get(tone, "kpi-muted")
    render_html(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <span class="kpi-pill {tone_cls}">{note}</span>
        </div>
        """
    )


def render_issue_card(idx: int, item: dict):
    sev_cls = "sev-high" if item["daraja"] == "Yuqori" else ("sev-mid" if item["daraja"] == "O'rta" else "sev-low")
    sev_lbl = "Yuqori xavf" if item["daraja"] == "Yuqori" else ("O'rta ustuvorlik" if item["daraja"] == "O'rta" else "Tavsiya")
    render_html(
        f"""
        <div class="issue-card">
            <div class="issue-top">
                <span class="sev-tag {sev_cls}">{sev_lbl}</span>
                <span class="issue-meta">{item['bolim']} &nbsp;·&nbsp; {item['bosqich']}</span>
            </div>
            <div class="issue-title">{idx}. {item['muammo']}</div>
            <div class="issue-body"><b>Sababi:</b> {item['sabab']}</div>
            <div class="issue-action"><b>Harakat:</b> {item['yechim']}</div>
            <span class="issue-impact">Kutilayotgan natija: {item['samara_matn']}</span>
        </div>
        """
    )


def render_section_heading(title: str, subtitle: str = ""):
    sub_html = f'<p class="sec-sub">{subtitle}</p>' if subtitle else ""
    st.markdown(f'<p class="sec-title">{title}</p>{sub_html}', unsafe_allow_html=True)


def render_db_status_inline() -> str:
    if is_postgres():
        return '<div class="status-dot-wrap"><span class="dot dot-green"></span>Supabase bulutli baza faol</div>'
    return '<div class="status-dot-wrap"><span class="dot dot-slate"></span>Lokal baza (SQLite)</div>'


def _fmt_delta_note(delta_pct, fallback_note: str, prev_label: str) -> tuple:
    if delta_pct is None:
        return fallback_note, "muted"
    arrow = "↑" if delta_pct >= 0 else "↓"
    tone = "good" if delta_pct >= 0 else "bad"
    return f"{arrow} {delta_pct:+.1f}% · {prev_label}", tone


# =========================================================
# 3. KIRISH VA RO'YXATDAN O'TISH EKRANI (MINIMALIST SAAS)
# =========================================================
def render_auth_screen():
    _, center, _ = st.columns([1.05, 1.3, 1.05])
    with center:
        render_html(
            f"""
            <div class="auth-brand">
                {brand_logo_svg(44)}
                <div class="auth-title">Biznes Yordamchi</div>
                <p class="auth-sub">Kichik va o'rta biznes uchun sodda moliyaviy nazorat, soliq hisobi va 360° diagnostika</p>
            </div>
            """
        )

        with st.container(border=True):
            tab_login, tab_reg = st.tabs(["Kirish", "Ro'yxatdan o'tish"])

            with tab_login:
                with st.form("login_form", border=False):
                    l_user = st.text_input("Login", placeholder="masalan: sardor2026")
                    l_pass = st.text_input("Parol", type="password", placeholder="••••••••")
                    st.markdown("<div style='height:4px'></div>", unsafe_allow_html=True)
                    if st.form_submit_button("Kabinetga kirish", type="primary", use_container_width=True):
                        ok, msg, user = authenticate_user(l_user, l_pass)
                        if ok:
                            st.session_state["current_user"] = user
                            persist_session_in_url(user)
                            st.rerun()
                        else:
                            st.error(msg)

            with tab_reg:
                with st.form("register_form", border=False):
                    r_name = st.text_input("Ism va familiya", placeholder="Sardor Karimov")
                    r_user = st.text_input("Login (lotin harflari)", placeholder="sardor2026")
                    rc1, rc2 = st.columns(2)
                    r_pass1 = rc1.text_input("Parol", type="password", placeholder="Kamida 4 belgi")
                    r_pass2 = rc2.text_input("Parolni tasdiqlang", type="password", placeholder="Qayta yozing")
                    st.markdown("<div style='height:4px'></div>", unsafe_allow_html=True)
                    if st.form_submit_button("Hisob yaratish", type="primary", use_container_width=True):
                        if r_pass1 != r_pass2:
                            st.error("Parollar bir-biriga mos kelmadi.")
                        else:
                            ok, msg, user = register_user(r_user, r_name, r_pass1)
                            if ok:
                                ensure_default_company(user["id"])
                                st.session_state["current_user"] = user
                                persist_session_in_url(user)
                                st.rerun()
                            else:
                                st.error(msg)

            st.divider()
            st.caption("Ro'yxatdan o'tmasdan tayyor 60 kunlik namuna korxonada ko'rib chiqish:")
            if st.button("Mehmon rejimida sinab ko'rish", use_container_width=True):
                guest = create_guest_session_user()
                st.session_state["current_user"] = guest
                persist_session_in_url(guest)
                st.rerun()

        db_txt = "Bulutli saqlash faol (Supabase)" if is_postgres() else "Lokal rejim (SQLite)"
        render_html(
            f"""
            <div class="auth-trust">
                <span>● {db_txt}</span>
                <span>● Shifrlangan ulanish</span>
                <span>● 7 kunlik avto-sessiya</span>
            </div>
            """
        )
        err = get_db_status().get("error")
        if err:
            with st.expander("Ulanish tafsilotlari"):
                st.caption(err)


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

    # --- CHAP TOMONDAGI MINIMALIST SAAS SIDEBAR ---
    with st.sidebar:
        render_html(
            f"""
            <div class="brand-bar">
                {brand_logo_svg(34)}
                <div>
                    <div class="brand-name">Biznes Yordamchi</div>
                    <div class="brand-tag">Moliyaviy boshqaruv tizimi</div>
                </div>
            </div>
            """
        )

        comp_labels = {
            f"{c['name']}" + ("" if c.get("is_owner", True) else f" ({c.get('user_role', 'Buxgalter')})"): c
            for c in companies
        }
        selected_label = st.selectbox("Faol korxona", list(comp_labels.keys()))
        company = comp_labels[selected_label]
        role = company.get("user_role", "Rahbar")
        is_boss = (role == "Rahbar")

        if is_boss:
            menu_options = [
                "Bosh sahifa",
                "Ma'lumot kiritish",
                "Savdo va mahsulotlar",
                "Xarajatlar va soliqlar",
                "Pul, qarz va ombor",
                "Diagnostika va hisobot",
                "1C integratsiya",
                "Jamoa va rollar",
            ]
        else:
            menu_options = [
                "Ma'lumot kiritish",
                "Pul, qarz va ombor",
                "1C integratsiya",
            ]

        menu = st.radio("Navigatsiya", options=menu_options, label_visibility="collapsed")

        st.divider()

        # Tezkor kassa qoldig'i va korxona boshqaruvi
        new_cash = st.number_input(
            f"Kassadagi naqd pul ({company['currency']})",
            min_value=0.0,
            value=float(company["cash_balance"]),
            step=1_000_000.0,
            format="%.0f",
        )
        if abs(new_cash - float(company["cash_balance"])) > 0.01:
            update_company_cash(company["id"], user_id, new_cash)
            company["cash_balance"] = new_cash
            st.rerun()

        with st.expander("Yangi korxona qo'shish"):
            with st.form("add_comp_form", clear_on_submit=True):
                c_name = st.text_input("Korxona nomi", placeholder="Baraka Savdo MChJ")
                c_sector = st.selectbox("Faoliyat sohasi", list(SOHALAR.keys()))
                c_tax = st.selectbox("Soliq rejimi", SOLIQ_REJIMLARI)
                c_curr = st.selectbox("Valyuta", ["so'm", "USD", "RUB"])
                c_cash = st.number_input("Boshlang'ich kassa", min_value=0.0, value=0.0, step=1_000_000.0)
                if st.form_submit_button("Yaratish", use_container_width=True, type="primary"):
                    ok, msg = create_company(user_id, c_name, c_sector, c_curr, c_cash, c_tax)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

        if company.get("is_owner", False) and len([c for c in companies if c.get("is_owner")]) > 1:
            with st.expander("Korxonani o'chirish"):
                st.warning(f"'{company['name']}' va barcha ma'lumotlari o'chadi.")
                if st.button("Tasdiqlash va o'chirish", use_container_width=True):
                    delete_company(company["id"], user_id)
                    st.rerun()

        # Pastki foydalanuvchi profili kartasi
        role_sub = "Vaqtinchalik mehmon" if is_guest else f"@{user['username']}"
        role_cls = "role-boss" if is_boss else "role-acc"
        render_html(
            f"""
            <div class="account-card">
                <div class="account-row">
                    <div>
                        <p class="account-name">{user['full_name']}</p>
                        <p class="account-sub">{role_sub}</p>
                    </div>
                    <span class="role-badge {role_cls}">{role}</span>
                </div>
                {render_db_status_inline()}
            </div>
            """
        )

        if not is_guest:
            with st.expander("Parolni o'zgartirish"):
                with st.form("change_pw_form", clear_on_submit=True):
                    old_p = st.text_input("Joriy parol", type="password")
                    new_p1 = st.text_input("Yangi parol", type="password")
                    new_p2 = st.text_input("Tasdiqlash", type="password")
                    if st.form_submit_button("Yangilash", use_container_width=True):
                        if new_p1 != new_p2:
                            st.error("Yangi parollar mos kelmadi.")
                        else:
                            ok, msg = change_user_password(user_id, old_p, new_p1)
                            st.success(msg) if ok else st.error(msg)

        if st.button("Chiqish", use_container_width=True):
            st.session_state.pop("current_user", None)
            clear_session_in_url()
            st.rerun()

    # Ma'lumotlarni keshdan tezkor yuklash
    tx_df, exp_df, debts_df, inv_df, prof = load_company_bundle(company["id"])
    curr = company["currency"]

    analytical_menus = {
        "Bosh sahifa",
        "Savdo va mahsulotlar",
        "Xarajatlar va soliqlar",
        "Pul, qarz va ombor",
        "Diagnostika va hisobot",
    }

    # --- IXCHAM EXECUTIVE HEADER + SANA FILTRI ---
    if menu in analytical_menus:
        h_left, h_right = st.columns([2.2, 1])
        with h_right:
            p_choice = st.selectbox(
                "Tahlil davri",
                DAVR_VARIANTLARI,
                index=0,
                key="global_period_choice",
                label_visibility="collapsed",
            )
            custom_s = custom_e = None
            if p_choice == "Maxsus sana":
                today = date.today()
                dc1, dc2 = st.columns(2)
                custom_s = dc1.date_input("Dan", value=today - timedelta(days=29), key="cust_s", label_visibility="collapsed")
                custom_e = dc2.date_input("Gacha", value=today, key="cust_e", label_visibility="collapsed")
            period_bounds = resolve_period_bounds(p_choice, custom_s, custom_e)
    else:
        period_bounds = resolve_period_bounds(st.session_state.get("global_period_choice", "Oxirgi 30 kun"))
        h_left = st.container()

    res = compute_full_analysis(company, tx_df, exp_df, debts_df, inv_df, prof, period_bounds=period_bounds)
    score_cls = {"good": "meta-pill-score-good", "warn": "meta-pill-score-warn", "bad": "meta-pill-score-bad"}.get(res["holat_turi"], "")

    with h_left:
        render_html(
            f"""
            <div style="margin-bottom: 14px;">
                <h1 class="page-title">{menu}</h1>
                <div class="meta-pills">
                    <span class="meta-pill">{company['name']}</span>
                    <span class="meta-pill">{company['sector']}</span>
                    <span class="meta-pill">{period_bounds['label']}</span>
                    <span class="meta-pill {score_cls}">Sog'lomlik: {res['umumiy_ball']:.0f}/100</span>
                </div>
            </div>
            """
        )

    # =====================================================
    # 1-BO'LIM: BOSH SAHIFA
    # =====================================================
    if menu == "Bosh sahifa":
        if tx_df.empty:
            render_html(
                """
                <div class="callout-box">
                    <b>Shaxsiy kabinetingiz tayyor.</b> Tizim qanday ishlashini darhol ko'rish uchun 60 kunlik namuna ma'lumotlarni yuklang
                    yoki chap menyudan <b>Ma'lumot kiritish</b> / <b>1C integratsiya</b> bo'limiga o'ting.
                </div>
                """
            )
            b1, _ = st.columns([1, 2.2])
            if b1.button("60 kunlik namuna ma'lumotni yuklash", type="primary", use_container_width=True):
                load_demo_data(company["id"])
                st.rerun()
            st.stop()

        if res["tdf"].empty:
            st.info(f"Tanlangan '{period_bounds['label']}' davrida savdo qatorlari yo'q. O'ng yuqoridan 'Barcha davr' yoki boshqa davrni tanlang.")
            st.stop()

        # 4 ta Fintech KPI karta
        prev = res["prev"]
        rev_note, rev_tone = _fmt_delta_note(prev["rev_delta_pct"], f"{len(res['tdf'])} ta sotuv", period_bounds["prev_label"])
        prof_note, prof_tone = _fmt_delta_note(prev["profit_delta_pct"], f"Marja: {res['net_margin']:.1f}%", period_bounds["prev_label"])
        if res["net_profit"] < 0:
            prof_tone = "bad"

        kassa_tone = "good" if res["expected_cash_30"] >= 0 else "bad"
        kassa_note = f"Soliq yuki: {fmt_pul(res['tax']['total_tax'], curr)}" if res["expected_cash_30"] >= 0 else "30 kunda kassa uzilishi xavfi"

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            render_kpi_card("Jami savdo", fmt_pul(res["rev"], curr), rev_note, rev_tone)
        with c2:
            render_kpi_card("Sof foyda (soliqdan keyin)", fmt_pul(res["net_profit"], curr), prof_note, prof_tone)
        with c3:
            render_kpi_card("Kassadagi pul", fmt_pul(res["cash_now"], curr), kassa_note, kassa_tone)
        with c4:
            render_kpi_card("Biznes bahosi", f"{res['umumiy_ball']:.0f} / 100", res["holat_matni"], res["holat_turi"])

        st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

        # 2 ta toza grafik karta yonma-yon
        g_left, g_right = st.columns([1.25, 1])
        with g_left:
            with st.container(border=True):
                render_section_heading("Savdo va foyda dinamikasi", f"Tanlangan davr bo'yicha real o'zgarish ({period_bounds['label']})")
                tr = res["trend_df"]
                if not tr.empty:
                    fig_tr = go.Figure()
                    fig_tr.add_bar(x=tr["Davr"], y=tr["Savdo"], name="Savdo", marker_color=PALETTE["primary_soft"], marker_line_width=0)
                    fig_tr.add_scatter(
                        x=tr["Davr"], y=tr["Sof foyda"], name="Operatsion foyda",
                        mode="lines+markers", line=dict(color=PALETTE["primary"], width=2.8),
                        marker=dict(size=6, color=PALETTE["navy"]),
                    )
                    fig_tr.update_layout(hovermode="x unified")
                    style_plotly_fig(fig_tr, height=315, yaxis_title=curr)
                    st.plotly_chart(fig_tr, use_container_width=True, config={"displayModeBar": False})
                else:
                    st.info("Trend qurish uchun sana kiritilgan savdolar kerak.")

        with g_right:
            with st.container(border=True):
                render_section_heading("Pul taqsimoti", "Savdodan xarajatlarni va soliqlarni ayirgandagi ko'rinish")
                vals_w = [res["rev"], res["cogs"], res["opex"], res["tax"]["total_tax"], res["net_profit"]]
                fig_w = go.Figure(
                    go.Bar(
                        x=["Savdo", "Tannarx", "OPEX", "Soliq", "Sof foyda"],
                        y=vals_w,
                        marker_color=[
                            PALETTE["primary"],
                            PALETTE["slate"],
                            PALETTE["amber"],
                            PALETTE["violet"],
                            PALETTE["emerald"] if res["net_profit"] >= 0 else PALETTE["rose"],
                        ],
                        text=[fmt_pul(v, "") for v in vals_w],
                        textposition="outside",
                        textfont=dict(size=10.5, color="#334155"),
                    )
                )
                style_plotly_fig(fig_w, height=315, yaxis_title=curr, show_legend=False)
                st.plotly_chart(fig_w, use_container_width=True, config={"displayModeBar": False})

        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        render_section_heading("Diqqat talab qiluvchi 3 ta masala", "Eng katta moliyaviy ta'sirga ega muammolar va ularning yechimi")
        for idx, m in enumerate(res["muammolar"][:3], start=1):
            render_issue_card(idx, m)

    # =====================================================
    # 2-BO'LIM: MA'LUMOT KIRITISH
    # =====================================================
    elif menu == "Ma'lumot kiritish":
        tabs_list = ["Excel yuklash", "Jadvalda kiritish"]
        if is_boss:
            tabs_list.append("Mijozlar, jamoa va sifat")
        tabs_in = st.tabs(tabs_list)

        with tabs_in[0]:
            render_html(
                """
                <div class="callout-box">
                    <b>4 varaqli tayyor shablon:</b> Savdo, Doimiy xarajatlar (ijara, oylik, kommunal), Qarzlar va Ombor
                    bitta Excel faylida qabul qilinadi. Bo'sh qatorlar avtomatik tozalanadi.
                </div>
                """
            )
            with st.container(border=True):
                col_dl, col_demo = st.columns(2)
                col_dl.download_button(
                    "Excel shablonini yuklab olish (.xlsx)",
                    data=build_excel_template(),
                    file_name="biznes_shablon_v2.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )
                if col_demo.button("60 kunlik namuna ma'lumotni yuklash", use_container_width=True):
                    load_demo_data(company["id"])
                    st.success("Namuna ma'lumotlar yuklandi.")
                    st.rerun()

                st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
                uploaded = st.file_uploader("Excel faylni tanlang (.xlsx)", type=["xlsx", "xls"])
                mode = st.radio(
                    "Saqlash tartibi",
                    ["Eskisini yangisiga almashtirish", "Eskisining ustiga qo'shish (faqat savdo)"],
                    horizontal=True,
                )
                if uploaded is not None and st.button("Faylni o'qish va saqlash", type="primary"):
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
                            st.success("Saqlandi: " + " · ".join(parsed["messages"]))
                            st.rerun()
                    except Exception as exc:
                        st.error(f"Xatolik: {exc}")

        with tabs_in[1]:
            m1, m2, m3, m4 = st.tabs(["Savdo", "Doimiy xarajatlar", "Qarzlar", "Ombor"])

            with m1:
                edit_tx = tx_df[["tx_date", "category", "item_name", "qty", "revenue", "cogs", "opex"]].copy() if not tx_df.empty else pd.DataFrame(
                    columns=["tx_date", "category", "item_name", "qty", "revenue", "cogs", "opex"]
                )
                edit_tx.columns = ["Sana", "Bo'lim", "Mahsulot nomi", "Miqdor", "Tushum", "Tannarx", "Bevosita xarajat"]
                edited_tx = st.data_editor(edit_tx, num_rows="dynamic", use_container_width=True, key="ed_tx")
                if st.button("Savdoni saqlash", type="primary"):
                    save_df = edited_tx.rename(columns={
                        "Sana": "tx_date", "Bo'lim": "category", "Mahsulot nomi": "item_name",
                        "Miqdor": "qty", "Tushum": "revenue", "Tannarx": "cogs", "Bevosita xarajat": "opex"
                    })
                    replace_transactions(company["id"], save_df)
                    st.success("Savdo ma'lumotlari saqlandi.")
                    st.rerun()

            with m2:
                st.caption("Ijara, ish haqi (FOT), kommunal to'lovlar va reklama kabi umumiy xarajatlarni alohida yuriting.")
                edit_e = exp_df[["exp_date", "category", "description", "amount"]].copy() if not exp_df.empty else pd.DataFrame(
                    columns=["exp_date", "category", "description", "amount"]
                )
                edit_e.columns = ["Sana", "Xarajat turi", "Izoh", "Summa"]
                edited_e = st.data_editor(
                    edit_e, num_rows="dynamic", use_container_width=True,
                    column_config={"Xarajat turi": st.column_config.SelectboxColumn(options=XARAJAT_TURLARI)},
                    key="ed_exp",
                )
                if st.button("Doimiy xarajatlarni saqlash", type="primary"):
                    save_e = edited_e.rename(columns={"Sana": "exp_date", "Xarajat turi": "category", "Izoh": "description", "Summa": "amount"})
                    replace_fixed_expenses(company["id"], save_e)
                    st.success("Doimiy xarajatlar saqlandi.")
                    st.rerun()

            with m3:
                edit_d = debts_df[["counterparty", "debt_type", "amount", "due_date", "status"]].copy() if not debts_df.empty else pd.DataFrame(
                    columns=["counterparty", "debt_type", "amount", "due_date", "status"]
                )
                edit_d.columns = ["Hamkor nomi", "Qarz turi", "Summa", "To'lov muddati", "Holati"]
                edited_d = st.data_editor(
                    edit_d, num_rows="dynamic", use_container_width=True,
                    column_config={
                        "Qarz turi": st.column_config.SelectboxColumn(options=["Bizga qarzdor", "Bizning qarzimiz"]),
                        "Holati": st.column_config.SelectboxColumn(options=["Muddatida", "Kechikkan", "To'langan"]),
                    },
                    key="ed_debts",
                )
                if st.button("Qarzlarni saqlash", type="primary"):
                    save_d = edited_d.rename(columns={
                        "Hamkor nomi": "counterparty", "Qarz turi": "debt_type",
                        "Summa": "amount", "To'lov muddati": "due_date", "Holati": "status"
                    })
                    replace_debts(company["id"], save_d)
                    st.success("Qarzlar saqlandi.")
                    st.rerun()

            with m4:
                edit_i = inv_df[["item_name", "category", "qty", "unit_cost", "last_sale_date"]].copy() if not inv_df.empty else pd.DataFrame(
                    columns=["item_name", "category", "qty", "unit_cost", "last_sale_date"]
                )
                edit_i.columns = ["Mahsulot nomi", "Bo'lim", "Qoldiq soni", "Birlik tannarxi", "Oxirgi sotilgan sana"]
                edited_i = st.data_editor(edit_i, num_rows="dynamic", use_container_width=True, key="ed_inv")
                if st.button("Omborni saqlash", type="primary"):
                    save_i = edited_i.rename(columns={
                        "Mahsulot nomi": "item_name", "Bo'lim": "category",
                        "Qoldiq soni": "qty", "Birlik tannarxi": "unit_cost", "Oxirgi sotilgan sana": "last_sale_date"
                    })
                    replace_inventory(company["id"], save_i)
                    st.success("Ombor ma'lumotlari saqlandi.")
                    st.rerun()

        if is_boss:
            with tabs_in[2]:
                with st.container(border=True):
                    with st.form("profile_form", border=False):
                        render_section_heading("Mijozlar va reklama", "360° diagnostikada marketing samaradorligini baholash uchun")
                        p1, p2, p3, p4 = st.columns(4)
                        davr = p1.number_input("Standart davr (kun)", 7, 365, int(prof["davr_kun"]))
                        j_mijoz = p2.number_input("Jami mijozlar", 1, 100000, int(prof["jami_mijozlar"]))
                        y_mijoz = p3.number_input("Yangi mijozlar", 0, 100000, int(prof["yangi_mijozlar"]))
                        q_mijoz = p4.number_input("Qayta xarid qilganlar", 0, 100000, int(prof["qayta_mijozlar"]))

                        p5, p6, p7 = st.columns(3)
                        rek = p5.number_input(f"Reklama xarajati ({curr})", 0.0, value=float(prof["reklama_xarajati"]), step=500_000.0)
                        davom = p6.number_input("Mijoz o'rtacha necha oy qoladi?", 1.0, 120.0, float(prof["mijoz_davomiyligi_oy"]))
                        top3 = p7.slider("Top-3 mijoz ulushi (%)", 0, 100, int(prof["top3_mijoz_ulushi"]))

                        st.divider()
                        render_section_heading("Jamoa va ish sifati", "Doimiy xarajatlarda 'Ish haqi (FOT)' kiritilgan bo'lsa, o'sha real summa olinadi")
                        h1, h2, h3, h4 = st.columns(4)
                        xodim = h1.number_input("Xodimlar soni", 1, 10000, int(prof["xodimlar_soni"]))
                        oylik = h2.number_input(f"Zaxira oylik fondi ({curr})", 0.0, value=float(prof["oylik_fondi"]), step=1_000_000.0)
                        ketgan = h3.number_input("Ishdan ketganlar", 0, 1000, int(prof["ketgan_xodimlar"]))
                        reja = h4.slider("Reja bajarilishi (%)", 0, 100, int(prof["reja_bajarilishi"]))

                        o1, o2, o3 = st.columns(3)
                        brak = o1.number_input("Qaytarilish / nuqson (%)", 0.0, 100.0, float(prof["brak_qaytarilish"]), step=0.5)
                        band = o2.slider("Quvvat bandligi (%)", 0, 100, int(prof["quvvat_bandligi"]))
                        yetkaz = o3.slider("Asosiy yetkazuvchi ulushi (%)", 0, 100, int(prof["asosiy_yetkazuvchi_ulushi"]))

                        if st.form_submit_button("Ko'rsatkichlarni saqlash", type="primary"):
                            save_profile(company["id"], {
                                "davr_kun": davr, "jami_mijozlar": j_mijoz, "yangi_mijozlar": y_mijoz,
                                "qayta_mijozlar": q_mijoz, "reklama_xarajati": rek, "mijoz_davomiyligi_oy": davom,
                                "top3_mijoz_ulushi": top3, "xodimlar_soni": xodim, "oylik_fondi": oylik,
                                "ketgan_xodimlar": ketgan, "reja_bajarilishi": reja, "brak_qaytarilish": brak,
                                "bajarilish_vaqti_kun": float(prof["bajarilish_vaqti_kun"]),
                                "quvvat_bandligi": band, "asosiy_yetkazuvchi_ulushi": yetkaz,
                            })
                            st.success("Korxona ko'rsatkichlari yangilandi.")
                            st.rerun()

    # =====================================================
    # 3-BO'LIM: SAVDO VA MAHSULOTLAR
    # =====================================================
    elif menu == "Savdo va mahsulotlar":
        if res["tdf"].empty:
            st.info("Tanlangan davrda savdo ma'lumotlari topilmadi.")
            st.stop()

        s1, s2, s3 = st.tabs(["Mahsulotlar reytingi", "Zararsizlik chegarasi", "Bo'limlar kesimi"])

        with s1:
            prod = res["prod_df"]
            k1, k2, k3 = st.columns(3)
            k1.metric("Asosiy (Top) mahsulotlar", f"{int((prod['Daraja'] == 'Asosiy (Top)').sum())} ta")
            mid_weak_cnt = int(prod["Daraja"].isin(["O'rtacha", "Zaif"]).sum())
            k2.metric("O'rtacha va zaif", f"{mid_weak_cnt} ta")
            k3.metric("Zarar keltirayotganlar", f"{int((prod['Daraja'] == 'Zararli').sum())} ta")

            with st.container(border=True):
                render_section_heading("Mahsulotlar bo'yicha savdo va foyda", "Asosiy daromad beruvchi va zararli tovarlarni taqqoslash")
                fig_p = go.Figure()
                fig_p.add_bar(x=prod["item_name"], y=prod["tushum"], name="Savdo", marker_color=PALETTE["primary"])
                fig_p.add_bar(
                    x=prod["item_name"], y=prod["sof_foyda"], name="Foyda",
                    marker_color=[PALETTE["emerald"] if v >= 0 else PALETTE["rose"] for v in prod["sof_foyda"]],
                )
                fig_p.update_layout(barmode="group")
                style_plotly_fig(fig_p, height=350, yaxis_title=curr)
                st.plotly_chart(fig_p, use_container_width=True, config={"displayModeBar": False})

            show_prod = prod[["item_name", "miqdor", "tushum", "sof_foyda", "Daraja", "Talab holati", "Maslahat"]].rename(
                columns={"item_name": "Mahsulot", "miqdor": "Miqdor", "tushum": f"Savdo ({curr})", "sof_foyda": f"Foyda ({curr})"}
            )
            st.dataframe(show_prod, use_container_width=True, hide_index=True)

        with s2:
            with st.container(border=True):
                render_section_heading("Zararsizlik nuqtasi simulyatori", "Doimiy xarajatlar va tannarx ulushini o'zgartirib chegarani tekshiring")
                sl1, sl2 = st.columns(2)
                doimiy = sl1.number_input(f"Jami doimiy xarajatlar ({curr})", 0.0, value=float(res["bep_fixed"]), step=500_000.0)
                tannarx_foiz = sl2.slider("Tannarx ulushi (%)", 5, 95, int(clamp(res["var_ratio"] * 100, 5, 95)))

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
                    fig_b.add_scatter(x=x_v, y=x_v, name="Savdo (Tushum)", line=dict(color=PALETTE["emerald"], width=2.8))
                    fig_b.add_scatter(x=x_v, y=y_cost, name="Jami xarajat", line=dict(color=PALETTE["rose"], width=2.8))
                    fig_b.add_scatter(
                        x=[bep], y=[bep], mode="markers+text", name="Zararsizlik nuqtasi",
                        text=[f"Chegara: {fmt_pul(bep, curr)}"], textposition="top left",
                        marker=dict(size=11, color=PALETTE["navy"], symbol="diamond"),
                    )
                    style_plotly_fig(fig_b, height=350, yaxis_title=curr)
                    fig_b.update_xaxes(title_text=f"Savdo hajmi ({curr})")
                    st.plotly_chart(fig_b, use_container_width=True, config={"displayModeBar": False})

        with s3:
            grp = res["tdf"].groupby("category", as_index=False).agg(
                Savdo=("revenue", "sum"), Tannarx=("cogs", "sum"), Xarajat=("opex", "sum"), Foyda=("foyda", "sum")
            ).sort_values("Savdo", ascending=False)
            with st.container(border=True):
                render_section_heading("Bo'limlar bo'yicha foyda", "Har bir toifa keltirgan sof hissa")
                fig_g = go.Figure(
                    go.Bar(
                        x=grp["category"], y=grp["Foyda"],
                        marker_color=[PALETTE["emerald"] if v >= 0 else PALETTE["rose"] for v in grp["Foyda"]],
                        text=[fmt_pul(v, "") for v in grp["Foyda"]], textposition="outside",
                    )
                )
                style_plotly_fig(fig_g, height=330, yaxis_title=curr, show_legend=False)
                st.plotly_chart(fig_g, use_container_width=True, config={"displayModeBar": False})
            st.dataframe(grp.rename(columns={"category": "Bo'lim"}), use_container_width=True, hide_index=True)

    # =====================================================
    # 4-BO'LIM: XARAJATLAR VA SOLIQLAR
    # =====================================================
    elif menu == "Xarajatlar va soliqlar":
        tax = res["tax"]
        t_tax, t_exp = st.tabs(["Soliq kalkulyatori", "Doimiy xarajatlar"])

        with t_tax:
            with st.container(border=True):
                with st.form("tax_settings_form", border=False):
                    tc1, tc2, tc3 = st.columns([2, 1.3, 0.9])
                    cur_regime = company.get("tax_regime", SOLIQ_REJIMLARI[0])
                    if cur_regime not in SOLIQ_REJIMLARI:
                        cur_regime = SOLIQ_REJIMLARI[0]
                    sel_regime = tc1.selectbox("Soliq rejimi", SOLIQ_REJIMLARI, index=SOLIQ_REJIMLARI.index(cur_regime))
                    tc2.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
                    inc_soc = tc2.checkbox("Ijtimoiy soliq (FOT × 12%)", value=bool(company.get("include_payroll_tax", 1)))
                    tc3.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
                    if tc3.form_submit_button("Saqlash", type="primary", use_container_width=True):
                        update_company_tax(company["id"], sel_regime, inc_soc)
                        st.success("Soliq sozlamasi saqlandi.")
                        st.rerun()

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Soliqdan oldingi foyda", fmt_pul(res["pre_tax_profit"], curr))
            k2.metric("Jami soliqlar", fmt_pul(tax["total_tax"], curr), delta=f"{tax['tax_burden_pct']:.1f}% yuk", delta_color="off")
            k3.metric("Haqiqiy sof foyda", fmt_pul(res["net_profit"], curr), delta=f"Marja: {res['net_margin']:.1f}%", delta_color="off")
            k4.metric("FOT (Oylik fondi)", fmt_pul(res["effective_payroll"], curr), delta=f"Ijtimoiy: {fmt_pul(tax['social_tax'], curr)}", delta_color="off")

            st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
            with st.container(border=True):
                render_section_heading("Soliq rejimlarini taqqoslash", "Aylanmadan soliq (4%) vs QQS 12% + Foyda solig'i 15%")
                cmp_df = res["tax_compare_df"]
                ayl_net = float(cmp_df.iloc[0]["Soliqdan keyingi sof foyda"])
                qqs_net = float(cmp_df.iloc[1]["Soliqdan keyingi sof foyda"])
                diff = abs(ayl_net - qqs_net)
                if res["rev"] > 0:
                    better = "Aylanmadan soliq (4%)" if ayl_net >= qqs_net else "QQS 12% + Foyda 15%"
                    st.markdown(
                        f'<div class="callout-box">Joriy ko\'rsatkichlar bo\'yicha <b>{better}</b> rejimi '
                        f'<b>{fmt_pul(diff, curr)}</b> ko\'proq sof foyda qoldiradi.</div>',
                        unsafe_allow_html=True,
                    )
                st.dataframe(cmp_df, use_container_width=True, hide_index=True)
                if tax["tax_regime"] == "Umumbelgilangan (QQS 12% + Foyda 15%)":
                    st.caption(
                        f"QQS: Sotuv ({fmt_pul(tax['vat_out'], curr)}) − Xarid hisobga olish ({fmt_pul(tax['vat_in'], curr)}) "
                        f"= Byudjetga {fmt_pul(tax['vat_payable'], curr)} | Foyda solig'i (15%): {fmt_pul(tax['profit_tax'], curr)}"
                    )

        with t_exp:
            e1, e2, e3 = st.columns(3)
            e1.metric("Doimiy xarajatlar", fmt_pul(res["fixed_opex"], curr))
            e2.metric("Bevosita xarajatlar", fmt_pul(res["tx_opex"], curr))
            e3.metric("OPEX / Savdo nisbati", f"{(res['opex'] / res['rev'] * 100.0):.1f}%" if res["rev"] > 0 else "0%")

            if res["exp_by_cat"].empty:
                st.info("Tanlangan davrda doimiy xarajatlar yo'q. 'Ma'lumot kiritish → Doimiy xarajatlar' dan qo'shing.")
            else:
                ec_left, ec_right = st.columns([1.2, 1])
                with ec_left:
                    with st.container(border=True):
                        render_section_heading("Xarajatlar tarkibi", "Toifalar bo'yicha doimiy xarajatlar ulushi")
                        fig_e = go.Figure(
                            go.Bar(
                                x=res["exp_by_cat"]["category"],
                                y=res["exp_by_cat"]["Summa"],
                                marker_color=PALETTE["amber"],
                                text=[fmt_pul(v, "") for v in res["exp_by_cat"]["Summa"]],
                                textposition="outside",
                            )
                        )
                        style_plotly_fig(fig_e, height=330, yaxis_title=curr, show_legend=False)
                        st.plotly_chart(fig_e, use_container_width=True, config={"displayModeBar": False})
                with ec_right:
                    with st.container(border=True):
                        render_section_heading("Xarajatlar ro'yxati", f"Jami {len(res['edf'])} ta yozuv")
                        show_e = res["edf"][["exp_date", "category", "description", "amount"]].rename(
                            columns={"exp_date": "Sana", "category": "Tur", "description": "Izoh", "amount": f"Summa ({curr})"}
                        )
                        st.dataframe(show_e, use_container_width=True, hide_index=True)

    # =====================================================
    # 5-BO'LIM: PUL, QARZ VA OMBOR
    # =====================================================
    elif menu == "Pul, qarz va ombor":
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Bizga qarzdorlar", fmt_pul(res["receivables"], curr), delta=f"Kechikkan: {fmt_pul(res['overdue_rec'], curr)}" if res["overdue_rec"] > 0 else "Muddatida", delta_color="inverse" if res["overdue_rec"] > 0 else "normal")
        q2.metric("Bizning qarzlarimiz", fmt_pul(res["payables"], curr))
        q3.metric("Ombor qiymati", fmt_pul(res["inv_val"], curr))
        q4.metric("Pul aylanish vaqti", f"{res['pul_aylanish_kun']:.0f} kun")

        st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        p_tab1, p_tab2, p_tab3 = st.tabs(["Pul aylanishi (CCC)", "Qarzlar nazorati", "Ombor qoldiqlari"])

        with p_tab1:
            with st.container(border=True):
                render_section_heading("Pul qayerda muzlab qolyapti?", "Tovarga tikilgan pulning kassaga naqd qaytish davri (kunlarda)")
                fig_ccc = go.Figure(
                    go.Bar(
                        x=["Omborda yotish", "Qarz yig'ish", "Yetkazuvchiga kechiktirish", "Jami sikl"],
                        y=[res["ombor_kun"], res["qarz_olish_kun"], -res["qarz_berish_kun"], res["pul_aylanish_kun"]],
                        marker_color=[
                            PALETTE["primary"],
                            PALETTE["amber"],
                            PALETTE["emerald"],
                            PALETTE["rose"] if res["pul_aylanish_kun"] > 35 else PALETTE["navy"],
                        ],
                        text=[f"{v:.0f} kun" for v in [res["ombor_kun"], res["qarz_olish_kun"], -res["qarz_berish_kun"], res["pul_aylanish_kun"]]],
                        textposition="outside",
                    )
                )
                style_plotly_fig(fig_ccc, height=340, yaxis_title="Kunlar", show_legend=False)
                st.plotly_chart(fig_ccc, use_container_width=True, config={"displayModeBar": False})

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
                    st.warning(f"Omborda {len(res['dead_items'])} turdagi tovar uzoq vaqtdan beri sotilmay yotibdi (jami {fmt_pul(res['dead_stock_val'], curr)}).")
                show_i = res["idf"][["item_name", "category", "qty", "unit_cost", "jami_qiymat", "yotgan_kun"]].rename(
                    columns={
                        "item_name": "Mahsulot", "category": "Bo'lim", "qty": "Qoldiq",
                        "unit_cost": "Birlik tannarxi", "jami_qiymat": f"Jami qiymat ({curr})", "yotgan_kun": "Yotgan kun"
                    }
                )
                st.dataframe(show_i, use_container_width=True, hide_index=True)

    # =====================================================
    # 6-BO'LIM: DIAGNOSTIKA, REJA VA HISOBOT
    # =====================================================
    elif menu == "Diagnostika va hisobot":
        r1, r2, r3, r4 = st.tabs(["360° Diagnostika", "3 oylik reja", "12 oylik prognoz", "PDF / Excel hisobot"])

        with r1:
            col_rad, col_tbl = st.columns([1.15, 1])
            with col_rad:
                with st.container(border=True):
                    render_section_heading("5 yo'nalish profili", "Korxonaning kuchli va zaif tomonlari (me'yor: 80)")
                    cats = list(res["ballar"].keys())
                    vals = list(res["ballar"].values())
                    fig_rad = go.Figure()
                    fig_rad.add_trace(go.Scatterpolar(r=vals + [vals[0]], theta=cats + [cats[0]], fill="toself", name="Korxona", line=dict(color=PALETTE["primary"], width=2.4), fillcolor="rgba(37,99,235,0.16)"))
                    fig_rad.add_trace(go.Scatterpolar(r=[80] * (len(cats) + 1), theta=cats + [cats[0]], name="Me'yor (80)", line=dict(color=PALETTE["emerald"], dash="dash", width=1.8)))
                    fig_rad.update_layout(
                        polar=dict(
                            radialaxis=dict(visible=True, range=[0, 100], gridcolor="#E2E8F0", tickfont=dict(size=10)),
                            angularaxis=dict(tickfont=dict(size=11, color="#334155")),
                        ),
                        height=330, margin=dict(l=42, r=42, t=20, b=36),
                        font=dict(family="Inter, sans-serif"),
                        legend=dict(orientation="h", y=-0.12, x=0.25),
                    )
                    st.plotly_chart(fig_rad, use_container_width=True, config={"displayModeBar": False})

            with col_tbl:
                with st.container(border=True):
                    render_section_heading(f"Umumiy baho: {res['umumiy_ball']:.0f} / 100", res["holat_matni"])
                    b_df = pd.DataFrame([
                        {"Yo'nalish": k, "Ball": v, "Holat": "Yaxshi" if v >= 75 else ("Yaxshilash kerak" if v >= 55 else "Zaif")}
                        for k, v in res["ballar"].items()
                    ])
                    st.dataframe(b_df, use_container_width=True, hide_index=True)

            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            render_section_heading("Aniqlangan muammolar va tavsiyalar", "Barcha bo'limlar bo'yicha ustuvorlik tartibida")
            for idx, m in enumerate(res["muammolar"], start=1):
                render_issue_card(idx, m)

        with r2:
            c30, c60, c90 = st.columns(3)
            stages = [
                ("1-oy (Shoshilinch)", c30, "1-oy · Tezkor natija"),
                ("2-oy (Tartibga solish)", c60, "2-oy · Tizimni sozlash"),
                ("3-oy (Rivojlanish)", c90, "3-oy · Barqaror o'sish"),
            ]
            for key, col_box, title in stages:
                with col_box:
                    render_section_heading(title)
                    items = [x for x in res["muammolar"] if x["bosqich"] == key]
                    if not items:
                        st.info("Bu bosqichda shoshilinch vazifa yo'q.")
                    for item in items:
                        with st.container(border=True):
                            st.markdown(f"**{item['bolim']}**")
                            st.write(item["muammo"])
                            st.caption(item["yechim"])
                            st.markdown(f"<span class='issue-impact'>{item['samara_matn']}</span>", unsafe_allow_html=True)

        with r3:
            if res["rev"] <= 0:
                st.info("Prognoz ko'rish uchun savdo ma'lumotlarini kiriting.")
            else:
                fc = res["forecast_df"]
                f1, f2, f3 = st.columns(3)
                f1.metric("Hozirgi holatda (1 yil)", fmt_pul(fc["Hozirgi holat"].sum(), curr))
                f2.metric("Reja bajarilganda (1 yil)", fmt_pul(fc["Reja bajarilganda"].sum(), curr), delta=fmt_pul(fc["Reja bajarilganda"].sum() - fc["Hozirgi holat"].sum(), curr))
                f3.metric("Stress-test (yomon holat)", fmt_pul(fc["Yomon holat"].sum(), curr))

                with st.container(border=True):
                    render_section_heading("12 oylik sof foyda prognozi", "Soliqdan keyingi 3 ssenariyli hisob-kitob")
                    fig_f = go.Figure()
                    fig_f.add_scatter(x=fc["Oy"], y=fc["Reja bajarilganda"], name="Reja bajarilganda", mode="lines+markers", line=dict(color=PALETTE["emerald"], width=2.8))
                    fig_f.add_scatter(x=fc["Oy"], y=fc["Hozirgi holat"], name="Hozirgi holat", mode="lines+markers", line=dict(color=PALETTE["primary"], width=2.4))
                    fig_f.add_scatter(x=fc["Oy"], y=fc["Yomon holat"], name="Bozor tushganda", mode="lines+markers", line=dict(color=PALETTE["rose"], dash="dash", width=2))
                    fig_f.update_layout(hovermode="x unified")
                    style_plotly_fig(fig_f, height=370, yaxis_title=curr)
                    st.plotly_chart(fig_f, use_container_width=True, config={"displayModeBar": False})

        with r4:
            with st.container(border=True):
                render_section_heading("Rahbar va hamkorlar uchun tayyor hisobot", "Unicode PDF (kirill va o'zbekcha) hamda 6 varaqli batafsil Excel")
                dl1, dl2 = st.columns(2)
                safe_fn = re.sub(r"[^A-Za-z0-9_-]", "_", company["name"])
                with dl1:
                    if FPDF_AVAILABLE:
                        pdf_data = build_pdf_report(company, res)
                        st.download_button(
                            "PDF hisobotni yuklab olish",
                            data=pdf_data,
                            file_name=f"{safe_fn}_hisobot.pdf",
                            mime="application/pdf",
                            type="primary",
                            use_container_width=True,
                        )
                    else:
                        st.warning("PDF uchun requirements.txt da 'fpdf2' bo'lishi kerak.")
                with dl2:
                    xl_data = build_excel_report(company, res)
                    st.download_button(
                        "Excel tahlilni yuklab olish (6 varaqli)",
                        data=xl_data,
                        file_name=f"{safe_fn}_tahlil.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                    )

    # =====================================================
    # 7-BO'LIM: 1C INTEGRATSIYA
    # =====================================================
    elif menu == "1C integratsiya":
        onec_cfg = load_onec_settings(company["id"])
        if onec_cfg.get("last_sync_at"):
            st.success(f"Oxirgi sinxronizatsiya: {onec_cfg['last_sync_at']} — {onec_cfg.get('last_sync_status', '')}")

        tab_1c_file, tab_1c_odata, tab_1c_bridge = st.tabs(["1C Excel yuklash", "Jonli OData ulanish", "Lokal 1C ko'prik"])

        with tab_1c_file:
            render_html(
                """
                <div class="callout-box">
                    <b>1C:Buxgalteriya 8.3, 1C:UT va 1UZ hisobotlari:</b> <i>Валовая прибыль, Взаиморасчеты / ОСВ</i> va
                    <i>Остатки товаров</i> fayllarini tahrirlamasdan yuklang — shapka va <i>Итого</i> qatorlari avtomatik tozalanadi.
                </div>
                """
            )
            with st.container(border=True):
                sc1, sc2 = st.columns([1.2, 1])
                sc1.download_button(
                    "1C namuna hisobotini yuklab olish (.xlsx)",
                    data=build_1c_sample_excel(),
                    file_name="1C_namuna_hisobot.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )
                hint_map = {
                    "Avtomatik aniqlash": "auto",
                    "Faqat Savdo (Валовая прибыль)": "sales",
                    "Faqat Qarzlar (ОСВ / Взаиморасчеты)": "debts",
                    "Faqat Ombor (Остатки товаров)": "inv",
                }
                report_hint_lbl = sc2.selectbox("Hisobot turi", list(hint_map.keys()), label_visibility="collapsed")

                onec_file = st.file_uploader("1C Excel faylini yuklang (.xlsx)", type=["xlsx", "xls"], key="onec_uploader")
                onec_mode = st.radio(
                    "Savdo saqlash tartibi",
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
                            p_cols = st.columns(3)
                            p_cols[0].metric("Savdo qatorlari", f"{len(parsed_1c['tx'])} ta")
                            p_cols[1].metric("Qarz qatorlari", f"{len(parsed_1c['debts'])} ta")
                            p_cols[2].metric("Ombor tovarlari", f"{len(parsed_1c['inv'])} ta")

                            with st.expander("O'qilgan ma'lumotlarni ko'rish"):
                                if not parsed_1c["tx"].empty:
                                    st.dataframe(parsed_1c["tx"].head(10), use_container_width=True, hide_index=True)
                                if not parsed_1c["debts"].empty:
                                    st.dataframe(parsed_1c["debts"].head(10), use_container_width=True, hide_index=True)
                                if not parsed_1c["inv"].empty:
                                    st.dataframe(parsed_1c["inv"].head(10), use_container_width=True, hide_index=True)

                            if st.button("1C ma'lumotlarini saqlash", type="primary", use_container_width=True):
                                if not parsed_1c["tx"].empty:
                                    replace_transactions(company["id"], parsed_1c["tx"]) if onec_mode.startswith("Eskisini") else append_transactions(company["id"], parsed_1c["tx"])
                                if not parsed_1c["debts"].empty:
                                    replace_debts(company["id"], parsed_1c["debts"])
                                if not parsed_1c["inv"].empty:
                                    replace_inventory(company["id"], parsed_1c["inv"])
                                onec_cfg["last_sync_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                                onec_cfg["last_sync_status"] = "1C Excel: " + " · ".join(parsed_1c["messages"])
                                save_onec_settings(company["id"], onec_cfg)
                                st.success("1C ma'lumotlari saqlandi.")
                                st.rerun()
                    except Exception as exc:
                        st.error(f"Xatolik: {exc}")

        with tab_1c_odata:
            with st.container(border=True):
                render_section_heading("1C OData API sozlamalari", "Parolingiz bazada shifrlangan (Fernet) holda saqlanadi")
                preset_names = list(ONEC_PRESETS.keys())
                cur_preset = onec_cfg.get("config_type", preset_names[0])
                if cur_preset not in preset_names:
                    cur_preset = preset_names[0]
                selected_preset = st.selectbox("1C konfiguratsiyasi", preset_names, index=preset_names.index(cur_preset))
                preset_vals = ONEC_PRESETS[selected_preset]

                with st.form("onec_odata_form", border=False):
                    o_url = st.text_input("OData server manzili", value=onec_cfg.get("odata_url", ""), placeholder="https://1c.korxonam.uz/buh/odata/standard.odata")
                    oc1, oc2 = st.columns(2)
                    o_user = oc1.text_input("Login", value=onec_cfg.get("odata_user", ""))
                    o_pass = oc2.text_input("Parol", value=onec_cfg.get("odata_pass", ""), type="password")

                    with st.expander("OData obyekt nomlari (ixtiyoriy)"):
                        def_s = onec_cfg["sales_entity"] if selected_preset == cur_preset and onec_cfg.get("sales_entity") else preset_vals["sales_entity"]
                        def_i = onec_cfg["inv_entity"] if selected_preset == cur_preset and onec_cfg.get("inv_entity") else preset_vals["inv_entity"]
                        def_d = onec_cfg["debts_entity"] if selected_preset == cur_preset and onec_cfg.get("debts_entity") else preset_vals["debts_entity"]
                        s_ent = st.text_input("Savdo obyekti", value=def_s)
                        d_ent = st.text_input("Qarzlar obyekti", value=def_d)
                        i_ent = st.text_input("Ombor obyekti", value=def_i)

                    if st.form_submit_button("Sozlamalarni saqlash", type="primary"):
                        onec_cfg.update({
                            "config_type": selected_preset, "odata_url": o_url.strip(), "odata_user": o_user.strip(),
                            "odata_pass": o_pass, "sales_entity": s_ent.strip(), "debts_entity": d_ent.strip(), "inv_entity": i_ent.strip(),
                        })
                        save_onec_settings(company["id"], onec_cfg)
                        st.success("Sozlamalar shifrlanib saqlandi.")
                        st.rerun()

                st.divider()
                days_sync = st.slider("Necha kunlik hujjatlarni yuklash?", 7, 180, 30, 1)
                btn_test, btn_sync = st.columns(2)
                if btn_test.button("Ulanishni tekshirish", use_container_width=True):
                    if not onec_cfg.get("odata_url"):
                        st.warning("Avval OData manzilini saqlang.")
                    else:
                        ok_t, msg_t, ents = test_1c_odata_connection(onec_cfg["odata_url"], onec_cfg["odata_user"], onec_cfg["odata_pass"])
                        st.success(msg_t) if ok_t else st.error(msg_t)
                        if ok_t and ents:
                            with st.expander(f"Topilgan 1C obyektlari ({len(ents)} ta)"):
                                st.write(", ".join(ents[:60]))

                if btn_sync.button("1C dan ma'lumot tortish", type="primary", use_container_width=True):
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
                            onec_cfg["last_sync_status"] = "OData: " + " · ".join(sync_res["messages"])
                            save_onec_settings(company["id"], onec_cfg)
                            st.success("Sinxronizatsiya yakunlandi.")
                            st.rerun()

        with tab_1c_bridge:
            with st.container(border=True):
                render_section_heading("Ofisdagi lokal 1C uchun avto-ko'prik (v2)", "1C bazasini internetga ochmasdan Savdo, Qarzlar va Omborni Supabase'ga uzatadi")
                bridge_code = build_local_1c_bridge_script(company["id"], company["name"])
                st.download_button(
                    "sync_1c_bridge.py skriptini yuklab olish",
                    data=bridge_code.encode("utf-8"),
                    file_name=f"sync_1c_bridge_{company['id']}.py",
                    mime="text/x-python",
                    type="primary",
                    use_container_width=True,
                )
                with st.expander("Skript kodini ko'rish"):
                    st.code(bridge_code, language="python")

    # =====================================================
    # 8-BO'LIM: JAMOA VA ROLLAR
    # =====================================================
    elif menu == "Jamoa va rollar":
        render_html(
            """
            <div class="callout-box">
                <b>Rollar taqsimoti:</b> <b>Buxgalter</b> faqat ma'lumot kiritish, 1C yuklash va qarz/ombor nazoratini ko'radi.
                <b>Rahbar</b> esa sof foyda, soliq tahlili, 360° diagnostika va jamoani to'liq boshqaradi.
            </div>
            """
        )
        if is_guest:
            st.warning("Jamoa qo'shish uchun doimiy hisob bilan ro'yxatdan o'ting.")
            st.stop()

        with st.container(border=True):
            with st.form("add_member_form", clear_on_submit=True, border=False):
                mc1, mc2, mc3 = st.columns([2, 1.2, 1])
                m_login = mc1.text_input("Xodim logini", placeholder="buxgalter_ali")
                m_role = mc2.selectbox("Roli", ROLLAR, index=1)
                mc3.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
                if mc3.form_submit_button("Qo'shish", type="primary", use_container_width=True):
                    ok_m, msg_m = add_company_member_by_username(company["id"], user_id, m_login, m_role)
                    st.success(msg_m) if ok_m else st.error(msg_m)
                    if ok_m:
                        st.rerun()

        members = list_company_members(company["id"])
        if not members:
            st.info("Hozircha korxonaga boshqa xodim qo'shilmagan.")
        else:
            for mem in members:
                with st.container(border=True):
                    r_col1, r_col2, r_col3 = st.columns([2.5, 1.1, 0.9])
                    r_col1.markdown(f"**{mem['full_name']}** (`@{mem['username']}`) · {mem['added_at']}")
                    r_col2.markdown(f"<span class='role-badge {'role-boss' if mem['role']=='Rahbar' else 'role-acc'}'>{mem['role']}</span>", unsafe_allow_html=True)
                    if r_col3.button("Olib tashlash", key=f"rm_mem_{mem['user_id']}", use_container_width=True):
                        remove_company_member(company["id"], mem["user_id"])
                        st.rerun()


if __name__ == "__main__":
    main()
