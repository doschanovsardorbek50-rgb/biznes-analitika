"""
analytics.py — Moliyaviy tahlil, Sana filtri, Solishtirish, O'zbekiston soliq dvigateli va 360° diagnostika:
- Davr filtri (Oxirgi 7/30/90 kun, Shu oy, O'tgan oy, Barcha davr, Maxsus sana)
- Avtomatik "Joriy davr vs Oldingi davr" foizli solishtirish
- Real kunlik/oylik savdo va sof foyda trendi
- Alohida Doimiy xarajatlar (fixed_expenses) + O'zbekiston soliq kalkulyatori (4% vs QQS 12% + Foyda 15% + Ijtimoiy 12%)
- ABC-XYZ, Zararsizlik nuqtasi, Pul aylanishi (CCC), 360° 5-ustunli baholash, Sabab-oqibat va 12 oylik prognoz
"""
from datetime import date, timedelta

import numpy as np
import pandas as pd

from db import SOHALAR, SOLIQ_REJIMLARI

DAVR_VARIANTLARI = [
    "Oxirgi 30 kun",
    "Shu oy",
    "O'tgan oy",
    "Oxirgi 7 kun",
    "Oxirgi 90 kun",
    "Barcha davr",
    "Maxsus sana",
]


def fmt_pul(val: float, curr: str = "so'm") -> str:
    try:
        return f"{float(val):,.0f} {curr}".replace(",", " ").strip()
    except Exception:
        return f"0 {curr}".strip()


def clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return float(max(lo, min(hi, val)))


# =========================================================
# 1. SANA FILTRI VA OLDINGI DAVR BILAN SOLISHTIRISH
# =========================================================
def resolve_period_bounds(period_choice: str, custom_start: date = None, custom_end: date = None) -> dict:
    """Tanlangan davr va unga teng oldingi davrning aniq sana chegaralarini hisoblaydi."""
    today = date.today()

    if period_choice == "Barcha davr":
        return {
            "choice": period_choice,
            "start": None,
            "end": None,
            "prev_start": None,
            "prev_end": None,
            "days": 30,
            "label": "Barcha davr",
            "prev_label": "",
        }

    if period_choice == "Oxirgi 7 kun":
        start = today - timedelta(days=6)
        end = today
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=6)
        label, prev_label = "Oxirgi 7 kun", "Oldingi 7 kun"
    elif period_choice == "Oxirgi 90 kun":
        start = today - timedelta(days=89)
        end = today
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=89)
        label, prev_label = "Oxirgi 90 kun", "Oldingi 90 kun"
    elif period_choice == "Shu oy":
        start = today.replace(day=1)
        end = today
        prev_end = start - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
        label, prev_label = f"Shu oy ({start.strftime('%d.%m')}–{end.strftime('%d.%m')})", "O'tgan oy"
    elif period_choice == "O'tgan oy":
        first_this = today.replace(day=1)
        end = first_this - timedelta(days=1)
        start = end.replace(day=1)
        prev_end = start - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
        label, prev_label = f"O'tgan oy ({start.strftime('%m.%Y')})", f"Undan oldingi oy ({prev_start.strftime('%m.%Y')})"
    elif period_choice == "Maxsus sana" and custom_start and custom_end:
        start = min(custom_start, custom_end)
        end = max(custom_start, custom_end)
        span = max((end - start).days, 0)
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=span)
        label = f"{start.strftime('%d.%m.%Y')} – {end.strftime('%d.%m.%Y')}"
        prev_label = f"{prev_start.strftime('%d.%m.%Y')} – {prev_end.strftime('%d.%m.%Y')}"
    else:
        # Standart: Oxirgi 30 kun
        start = today - timedelta(days=29)
        end = today
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=29)
        label, prev_label = "Oxirgi 30 kun", "Oldingi 30 kun"

    days = max((end - start).days + 1, 1)
    return {
        "choice": period_choice,
        "start": start,
        "end": end,
        "prev_start": prev_start,
        "prev_end": prev_end,
        "days": days,
        "label": label,
        "prev_label": prev_label,
    }


def _filter_df_by_dates(df: pd.DataFrame, date_col: str, start: date, end: date) -> pd.DataFrame:
    if df is None or df.empty or date_col not in df.columns:
        return pd.DataFrame(columns=df.columns if df is not None else [])
    if start is None or end is None:
        return df.copy()
    tmp = df.copy()
    dt_ser = pd.to_datetime(tmp[date_col], errors="coerce").dt.date
    mask = (dt_ser >= start) & (dt_ser <= end)
    return tmp.loc[mask].copy()


def _pct_delta(cur_val: float, prev_val: float):
    if prev_val is None or abs(prev_val) < 1e-6:
        return None
    return ((cur_val - prev_val) / abs(prev_val)) * 100.0


# =========================================================
# 2. O'ZBEKISTON SOLIQ KALKULYATORI
# =========================================================
def calculate_uzbek_taxes(
    rev: float,
    cogs: float,
    total_opex: float,
    payroll_amt: float,
    tax_regime: str,
    include_payroll_tax: bool = True,
) -> dict:
    """
    O'zbekiston Soliq Kodeksi asosida soliqlar va soliqdan keyingi haqiqiy sof foydani hisoblaydi:
    - Aylanmadan soliq (4%) + ixtiyoriy Ijtimoiy soliq (12% FOT dan)
    - Umumbelgilangan (QQS 12% + Foyda solig'i 15%) + ixtiyoriy Ijtimoiy soliq (12% FOT dan)
    - Soliqsiz (0%)
    """
    social_tax = (payroll_amt * 0.12) if (include_payroll_tax and payroll_amt > 0 and tax_regime != "Soliqsiz (Ichki tahlil)") else 0.0
    turnover_tax = 0.0
    vat_out = 0.0
    vat_in = 0.0
    vat_payable = 0.0
    profit_tax = 0.0

    operating_profit = rev - cogs - total_opex

    if tax_regime == "Aylanmadan soliq (4%)":
        turnover_tax = max(rev * 0.04, 0.0)
        total_tax = turnover_tax + social_tax
        net_after_tax = operating_profit - total_tax
    elif tax_regime == "Umumbelgilangan (QQS 12% + Foyda 15%)":
        # Narx ichidagi QQS (12/112)
        vat_out = max(rev * (12.0 / 112.0), 0.0)
        vat_in = max(cogs * (12.0 / 112.0), 0.0)
        vat_payable = max(vat_out - vat_in, 0.0)
        rev_net_vat = rev - vat_out
        cogs_net_vat = cogs - vat_in
        ebt = rev_net_vat - cogs_net_vat - total_opex - social_tax
        profit_tax = max(ebt * 0.15, 0.0)
        total_tax = vat_payable + profit_tax + social_tax
        net_after_tax = ebt - profit_tax
    else:
        total_tax = 0.0
        net_after_tax = operating_profit

    tax_burden_pct = (total_tax / rev * 100.0) if rev > 0 else 0.0
    return {
        "tax_regime": tax_regime,
        "include_payroll_tax": bool(include_payroll_tax),
        "operating_profit": operating_profit,
        "turnover_tax": turnover_tax,
        "vat_out": vat_out,
        "vat_in": vat_in,
        "vat_payable": vat_payable,
        "profit_tax": profit_tax,
        "social_tax": social_tax,
        "total_tax": total_tax,
        "net_after_tax": net_after_tax,
        "tax_burden_pct": tax_burden_pct,
    }


def compare_tax_regimes(rev: float, cogs: float, total_opex: float, payroll_amt: float, include_payroll_tax: bool = True) -> pd.DataFrame:
    """Aylanmadan soliq (4%) va Umumbelgilangan (QQS 12% + Foyda 15%) rejimlarini yonma-yon solishtiradi."""
    t_ayl = calculate_uzbek_taxes(rev, cogs, total_opex, payroll_amt, "Aylanmadan soliq (4%)", include_payroll_tax)
    t_qqs = calculate_uzbek_taxes(rev, cogs, total_opex, payroll_amt, "Umumbelgilangan (QQS 12% + Foyda 15%)", include_payroll_tax)
    return pd.DataFrame([
        {
            "Soliq rejimi": "Aylanmadan soliq (4%)",
            "Aylanma / QQS solig'i": t_ayl["turnover_tax"],
            "Foyda solig'i (15%)": 0.0,
            "Ijtimoiy soliq (12%)": t_ayl["social_tax"],
            "Jami soliq yuki": t_ayl["total_tax"],
            "Soliqdan keyingi sof foyda": t_ayl["net_after_tax"],
            "Soliq yuki (%)": round(t_ayl["tax_burden_pct"], 1),
        },
        {
            "Soliq rejimi": "QQS 12% + Foyda 15%",
            "Aylanma / QQS solig'i": t_qqs["vat_payable"],
            "Foyda solig'i (15%)": t_qqs["profit_tax"],
            "Ijtimoiy soliq (12%)": t_qqs["social_tax"],
            "Jami soliq yuki": t_qqs["total_tax"],
            "Soliqdan keyingi sof foyda": t_qqs["net_after_tax"],
            "Soliq yuki (%)": round(t_qqs["tax_burden_pct"], 1),
        },
    ])


# =========================================================
# 3. REAL SAVDO VA FOYDA TRENDI
# =========================================================
def build_sales_trend(tdf: pd.DataFrame, edf: pd.DataFrame, days: int) -> pd.DataFrame:
    """Kunlik (<=65 kun) yoki oylik (>65 kun) real savdo va sof foyda dinamikasini quradi."""
    if tdf is None or tdf.empty:
        return pd.DataFrame(columns=["Davr", "Savdo", "Tannarx", "Xarajat", "Sof foyda"])

    tmp = tdf.copy()
    tmp["_dt"] = pd.to_datetime(tmp["tx_date"], errors="coerce")
    tmp = tmp.dropna(subset=["_dt"])
    if tmp.empty:
        return pd.DataFrame(columns=["Davr", "Savdo", "Tannarx", "Xarajat", "Sof foyda"])

    use_monthly = (days > 65) or ((tmp["_dt"].max() - tmp["_dt"].min()).days > 65)
    fmt = "%Y-%m" if use_monthly else "%Y-%m-%d"
    tmp["Davr"] = tmp["_dt"].dt.strftime(fmt)

    grp = tmp.groupby("Davr", as_index=False).agg(
        Savdo=("revenue", "sum"),
        Tannarx=("cogs", "sum"),
        Xarajat=("opex", "sum"),
    )

    if edf is not None and not edf.empty and "exp_date" in edf.columns:
        et = edf.copy()
        et["_dt"] = pd.to_datetime(et["exp_date"], errors="coerce")
        et = et.dropna(subset=["_dt"])
        if not et.empty:
            et["Davr"] = et["_dt"].dt.strftime(fmt)
            egrp = et.groupby("Davr", as_index=False).agg(Doimiy=("amount", "sum"))
            grp = pd.merge(grp, egrp, on="Davr", how="outer").fillna(0.0)
            grp["Xarajat"] = grp["Xarajat"] + grp["Doimiy"]
            grp = grp.drop(columns=["Doimiy"])

    grp["Sof foyda"] = grp["Savdo"] - grp["Tannarx"] - grp["Xarajat"]
    return grp.sort_values("Davr").reset_index(drop=True)


# =========================================================
# 4. YAGONA KOMPLEKS TAHLIL DVIGATELI
# =========================================================
def compute_full_analysis(
    company: dict,
    tx_df: pd.DataFrame,
    exp_df: pd.DataFrame,
    debts_df: pd.DataFrame,
    inv_df: pd.DataFrame,
    prof: dict,
    period_bounds: dict = None,
) -> dict:
    sector_norm = SOHALAR.get(company["sector"], SOHALAR["Savdo (Do'kon / Ulgurji)"])
    if period_bounds is None:
        period_bounds = resolve_period_bounds("Barcha davr")

    # Sana bo'yicha filtrlash (joriy davr va oldingi davr)
    cur_tx = _filter_df_by_dates(tx_df, "tx_date", period_bounds["start"], period_bounds["end"])
    cur_exp = _filter_df_by_dates(exp_df, "exp_date", period_bounds["start"], period_bounds["end"])

    # Davr kunlarini aniqlash
    if period_bounds["start"] and period_bounds["end"]:
        days = max(int(period_bounds["days"]), 1)
    elif cur_tx is not None and not cur_tx.empty and "tx_date" in cur_tx.columns:
        dts = pd.to_datetime(cur_tx["tx_date"], errors="coerce").dropna()
        days = max(int((dts.max() - dts.min()).days) + 1, 1) if len(dts) >= 2 else max(int(prof["davr_kun"]), 1)
    else:
        days = max(int(prof["davr_kun"]), 1)

    # --- 1. Savdo va Bevosita Xarajatlar ---
    if cur_tx is not None and not cur_tx.empty:
        tdf = cur_tx.copy()
        for c in ("qty", "revenue", "cogs", "opex"):
            tdf[c] = pd.to_numeric(tdf[c], errors="coerce").fillna(0.0)
        tdf["foyda"] = tdf["revenue"] - tdf["cogs"] - tdf["opex"]
        rev = float(tdf["revenue"].sum())
        cogs = float(tdf["cogs"].sum())
        tx_opex = float(tdf["opex"].sum())
    else:
        tdf = pd.DataFrame(columns=["tx_date", "category", "item_name", "qty", "revenue", "cogs", "opex", "foyda"])
        rev = cogs = tx_opex = 0.0

    # --- 2. Alohida Doimiy Xarajatlar (Fixed Expenses) ---
    if cur_exp is not None and not cur_exp.empty:
        edf = cur_exp.copy()
        edf["amount"] = pd.to_numeric(edf["amount"], errors="coerce").fillna(0.0)
        fixed_opex = float(edf["amount"].sum())
        exp_by_cat = edf.groupby("category", as_index=False).agg(Summa=("amount", "sum")).sort_values("Summa", ascending=False)
        # Doimiy xarajatlarda 'Ish haqi (FOT)' kiritilgan bo'lsa — real FOT sifatida olamiz!
        fot_mask = edf["category"].astype(str).str.lower().str.contains("ish haqi|oylik|fot")
        real_payroll = float(edf.loc[fot_mask, "amount"].sum())
    else:
        edf = pd.DataFrame(columns=["exp_date", "category", "description", "amount", "is_recurring"])
        fixed_opex = 0.0
        exp_by_cat = pd.DataFrame(columns=["category", "Summa"])
        real_payroll = 0.0

    total_opex = tx_opex + fixed_opex
    effective_payroll = real_payroll if real_payroll > 0 else float(prof["oylik_fondi"]) * (days / 30.0)

    # --- 3. O'zbekiston Soliq Hisob-Kitobi ---
    tax_regime = company.get("tax_regime") or SOLIQ_REJIMLARI[0]
    include_payroll_tax = bool(company.get("include_payroll_tax", 1))
    tax_info = calculate_uzbek_taxes(rev, cogs, total_opex, effective_payroll, tax_regime, include_payroll_tax)
    tax_compare_df = compare_tax_regimes(rev, cogs, total_opex, effective_payroll, include_payroll_tax)

    gross_profit = rev - cogs
    pre_tax_profit = tax_info["operating_profit"]
    net_profit = tax_info["net_after_tax"]
    gross_margin = (gross_profit / rev * 100.0) if rev > 0 else 0.0
    net_margin = (net_profit / rev * 100.0) if rev > 0 else 0.0

    # --- 4. Oldingi davr bilan solishtirish (Period-over-Period) ---
    prev_summary = {"has_prev": False, "rev": 0.0, "net_profit": 0.0, "rev_delta_pct": None, "profit_delta_pct": None}
    if period_bounds["prev_start"] and period_bounds["prev_end"]:
        prev_tx = _filter_df_by_dates(tx_df, "tx_date", period_bounds["prev_start"], period_bounds["prev_end"])
        prev_exp = _filter_df_by_dates(exp_df, "exp_date", period_bounds["prev_start"], period_bounds["prev_end"])
        if prev_tx is not None and not prev_tx.empty:
            p_rev = float(pd.to_numeric(prev_tx["revenue"], errors="coerce").fillna(0.0).sum())
            p_cogs = float(pd.to_numeric(prev_tx["cogs"], errors="coerce").fillna(0.0).sum())
            p_tx_op = float(pd.to_numeric(prev_tx["opex"], errors="coerce").fillna(0.0).sum())
            p_fix_op = float(pd.to_numeric(prev_exp["amount"], errors="coerce").fillna(0.0).sum()) if (prev_exp is not None and not prev_exp.empty) else 0.0
            p_fot = (
                float(pd.to_numeric(prev_exp.loc[prev_exp["category"].astype(str).str.lower().str.contains("ish haqi|oylik|fot"), "amount"], errors="coerce").fillna(0.0).sum())
                if (prev_exp is not None and not prev_exp.empty)
                else 0.0
            )
            p_eff_fot = p_fot if p_fot > 0 else float(prof["oylik_fondi"]) * (days / 30.0)
            p_tax = calculate_uzbek_taxes(p_rev, p_cogs, p_tx_op + p_fix_op, p_eff_fot, tax_regime, include_payroll_tax)
            prev_summary = {
                "has_prev": p_rev > 0,
                "rev": p_rev,
                "net_profit": p_tax["net_after_tax"],
                "rev_delta_pct": _pct_delta(rev, p_rev),
                "profit_delta_pct": _pct_delta(net_profit, p_tax["net_after_tax"]),
            }

    # Real savdo va foyda trendi
    trend_df = build_sales_trend(tdf, edf, days)

    # --- 5. Qarzlar ---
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

    # --- 6. Ombor va Sotilmay qolgan tovarlar ---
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

    # --- 7. Pul aylanish tezligi (CCC) ---
    daily_rev = rev / days if rev > 0 else 0.0
    daily_cogs = cogs / days if cogs > 0 else (daily_rev * 0.7 if daily_rev > 0 else 0.0)
    ombor_kun = (inv_val / daily_cogs) if daily_cogs > 0 else 0.0
    qarz_olish_kun = (receivables / daily_rev) if daily_rev > 0 else 0.0
    qarz_berish_kun = (payables / daily_cogs) if daily_cogs > 0 else 0.0
    pul_aylanish_kun = ombor_kun + qarz_olish_kun - qarz_berish_kun

    # --- 8. Mahsulotlar reytingi (ABC-XYZ) ---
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

    # --- 9. Zararsizlik nuqtasi ---
    var_ratio = (cogs / rev) if rev > 0 else 0.70
    cmr = 1.0 - var_ratio
    bep_fixed = total_opex + tax_info["social_tax"]
    bep_rev = (bep_fixed / cmr) if cmr > 0 else float("inf")
    safety_amt = (rev - bep_rev) if np.isfinite(bep_rev) else -bep_fixed
    safety_pct = (safety_amt / rev * 100.0) if (rev > 0 and np.isfinite(bep_rev)) else 0.0

    # --- 10. 360° 5 yo'nalish bahosi (0-100) ---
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
    xodim_tushumi = rev / emp if rev > 0 else 0.0
    oylik_ulushi = (effective_payroll / rev * 100.0) if rev > 0 else 0.0
    kadr_ketish = (max(int(prof["ketgan_xodimlar"]), 0) / emp) * 100.0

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

    # --- 11. Muammolar va Aniq Yechimlar ---
    curr = company["currency"]
    muammolar = []

    if rev > 0 and net_margin < sector_norm["min_marja"]:
        if gross_margin < 22.0:
            sabab = f"Sotuv narxi bilan tannarx orasidagi farq kichik ({gross_margin:.1f}%)."
            yechim = "Eng kam foyda berayotgan mahsulotlar narxini 5–8% ga oshiring yoki arzonroq yetkazib beruvchi toping."
            samara = rev * 0.04
        else:
            sabab = f"Asosiy daromad yaxshi ({gross_margin:.1f}%), lekin doimiy xarajatlar va soliqlar foydani yeb qo'ymoqda."
            yechim = "Ijara, ma'muriy xarajatlarni 10–12% qisqartiring va eng maqbul soliq rejimini tekshiring."
            samara = total_opex * 0.12
        muammolar.append({
            "daraja": "Yuqori" if net_profit < 0 else "O'rta",
            "bolim": "Foyda va xarajat",
            "muammo": f"Soliqdan keyingi sof foyda past ({net_margin:.1f}%, me'yor kamida {sector_norm['min_marja']:.0f}%)",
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
        ortiqcha = max(effective_payroll - rev * 0.24, 0.0)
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

    # --- 12. 12 oylik 3-ssenariyli prognoz (soliqdan keyingi sof foyda) ---
    oylik_koeff = 30.0 / days
    m_rev = rev * oylik_koeff
    m_opex = total_opex * oylik_koeff
    m_fot = effective_payroll * oylik_koeff
    m_var_ratio = var_ratio

    fc_rows = []
    for oy in range(1, 13):
        ramp = min(1.0, oy / 4.0)

        r_y = m_rev * (0.975 ** (oy - 1))
        c_y = r_y * min(m_var_ratio + 0.03, 0.96)
        o_y = m_opex * (1.015 ** (oy - 1))
        t_y = calculate_uzbek_taxes(r_y, c_y, o_y, m_fot, tax_regime, include_payroll_tax)["net_after_tax"]

        r_b = m_rev * (1.02 ** (oy - 1))
        c_b = r_b * m_var_ratio
        o_b = m_opex * (1.008 ** (oy - 1))
        t_b = calculate_uzbek_taxes(r_b, c_b, o_b, m_fot, tax_regime, include_payroll_tax)["net_after_tax"]

        r_g = m_rev * (1.045 ** (oy - 1))
        c_g = r_g * max(0.10, m_var_ratio - 0.035 * ramp)
        o_g = m_opex * (1.0 - 0.08 * ramp) * (1.005 ** (oy - 1))
        t_g = calculate_uzbek_taxes(r_g, c_g, o_g, m_fot, tax_regime, include_payroll_tax)["net_after_tax"]

        fc_rows.append({
            "Oy": f"{oy}-oy",
            "Yomon holat": t_y,
            "Hozirgi holat": t_b,
            "Reja bajarilganda": t_g,
        })
    forecast_df = pd.DataFrame(fc_rows)

    cash_now = float(company["cash_balance"])
    expected_cash_30 = cash_now + (net_profit * oylik_koeff) + (receivables * 0.6) - payables

    return {
        "period": period_bounds,
        "days": days,
        "tdf": tdf,
        "edf": edf,
        "exp_by_cat": exp_by_cat,
        "ddf": ddf,
        "idf": idf,
        "prod_df": prod_df,
        "dead_items": dead_items,
        "trend_df": trend_df,
        "forecast_df": forecast_df,
        "prev": prev_summary,
        "rev": rev,
        "cogs": cogs,
        "tx_opex": tx_opex,
        "fixed_opex": fixed_opex,
        "opex": total_opex,
        "effective_payroll": effective_payroll,
        "gross_profit": gross_profit,
        "pre_tax_profit": pre_tax_profit,
        "net_profit": net_profit,
        "gross_margin": gross_margin,
        "net_margin": net_margin,
        "tax": tax_info,
        "tax_compare_df": tax_compare_df,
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
        "bep_fixed": bep_fixed,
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
