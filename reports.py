"""
reports.py — Hisobotlar va Excel shablon moduli:
- To'liq Unicode (DejaVuSans) PDF hisobot — kirill (1C) va o'zbekcha matnlar 100% xatosiz chiqadi
- 6 varaqli to'liq Excel tahlil hisoboti (Soliq solishtiruvi va Doimiy xarajatlar bilan)
- 4 varaqli tayyor Excel kirish shabloni va xatosiz yuklash parseri
"""
import inspect
import io
import os
import re
from datetime import date, timedelta

import pandas as pd

from analytics import fmt_pul
from db import (
    clean_date_str,
    clean_num,
    clean_text,
    find_col,
    normalize_debt_status,
    normalize_debt_type,
)

try:
    from fpdf import FPDF
    FPDF_AVAILABLE = True
except ImportError:
    FPDF = None
    FPDF_AVAILABLE = False


# =========================================================
# 1. UNICODE SHRIFTNI AVTOMATIK TOPISH (DEJAVUSANS)
# =========================================================
def _find_unicode_fonts() -> tuple:
    """Tizimda yoki matplotlib ichida DejaVuSans.ttf va DejaVuSans-Bold.ttf fayllarini topadi."""
    search_dirs = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts"),
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/TTF",
        "/usr/share/fonts/dejavu",
        "/usr/local/share/fonts",
        "/Library/Fonts",
        "C:\\Windows\\Fonts",
    ]
    try:
        import matplotlib
        mpl_ttf = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
        search_dirs.insert(1, mpl_ttf)
    except Exception:
        pass

    reg_path = None
    bold_path = None
    candidates_reg = ("DejaVuSans.ttf", "arial.ttf", "Arial.ttf", "FreeSans.ttf", "LiberationSans-Regular.ttf")
    candidates_bold = ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "FreeSansBold.ttf", "LiberationSans-Bold.ttf")

    for d in search_dirs:
        if not d or not os.path.isdir(d):
            continue
        if reg_path is None:
            for fn in candidates_reg:
                p = os.path.join(d, fn)
                if os.path.isfile(p):
                    reg_path = p
                    break
        if bold_path is None:
            for fn in candidates_bold:
                p = os.path.join(d, fn)
                if os.path.isfile(p):
                    bold_path = p
                    break
        if reg_path and bold_path:
            break

    if reg_path and not bold_path:
        bold_path = reg_path
    return reg_path, bold_path


def _clean_pdf_text(text, unicode_enabled: bool) -> str:
    if text is None:
        return ""
    s = re.sub(r"\s+", " ", str(text)).strip()
    if unicode_enabled:
        return s
    for k, v in {"‘": "'", "’": "'", "ʻ": "'", "ʼ": "'", "—": "-", "–": "-", "…": "...", "«": '"', "»": '"'}.items():
        s = s.replace(k, v)
    return s.encode("latin-1", "ignore").decode("latin-1")


def _register_font(pdf, family: str, style: str, path: str):
    sig = inspect.signature(pdf.add_font)
    if "uni" in sig.parameters:
        pdf.add_font(family, style, path, uni=True)
    else:
        pdf.add_font(family, style, path)


# =========================================================
# 2. TO'LIQ UNICODE PDF HISOBOT (KIRILL + O'ZBEKCHA)
# =========================================================
def build_pdf_report(company: dict, res: dict) -> bytes:
    if not FPDF_AVAILABLE:
        raise RuntimeError("PDF yaratish uchun requirements.txt faylida 'fpdf2' bo'lishi kerak.")

    curr = company["currency"]
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)

    reg_ttf, bold_ttf = _find_unicode_fonts()
    unicode_ok = False
    font_family = "Helvetica"
    if reg_ttf:
        try:
            _register_font(pdf, "DejaVu", "", reg_ttf)
            _register_font(pdf, "DejaVu", "B", bold_ttf)
            font_family = "DejaVu"
            unicode_ok = True
        except Exception:
            font_family = "Helvetica"
            unicode_ok = False

    def safe(t):
        return _clean_pdf_text(t, unicode_ok)

    pdf.add_page()
    usable_w = pdf.w - pdf.l_margin - pdf.r_margin
    period_lbl = res.get("period", {}).get("label", "Barcha davr")
    tax = res["tax"]

    # Sarlavha banneri
    pdf.set_fill_color(30, 58, 138)
    pdf.rect(0, 0, 210, 34, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(font_family, "B", 14)
    pdf.set_xy(12, 7)
    pdf.cell(0, 8, safe("BIZNES TAHLIL, SOLIQ VA RIVOJLANISH HISOBOTI"), ln=True)
    pdf.set_font(font_family, "", 9.5)
    pdf.set_xy(12, 16)
    pdf.cell(0, 6, safe(f"Korxona: {company['name']}  |  Soha: {company['sector']}"), ln=True)
    pdf.set_xy(12, 23)
    pdf.cell(0, 6, safe(f"Davr: {period_lbl}  |  Soliq rejimi: {tax['tax_regime']}  |  Sana: {date.today()}"), ln=True)

    pdf.ln(12)
    pdf.set_text_color(15, 23, 42)

    # 1. Moliyaviy natijalar va soliqlar
    pdf.set_font(font_family, "B", 11.5)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(0, 8, safe("1. Moliyaviy Natijalar, Doimiy Xarajatlar va Soliqlar"), ln=True)
    pdf.set_text_color(15, 23, 42)

    rows = [
        ("Jami savdo (Tushum)", fmt_pul(res["rev"], curr)),
        ("Mahsulot tannarxi", fmt_pul(res["cogs"], curr)),
        ("Yalpi foyda", f"{fmt_pul(res['gross_profit'], curr)} ({res['gross_margin']:.1f}%)"),
        ("Bevosita savdo xarajatlari", fmt_pul(res["tx_opex"], curr)),
        ("Doimiy xarajatlar (ijara, oylik va b.)", fmt_pul(res["fixed_opex"], curr)),
        ("Soliqdan oldingi foyda", fmt_pul(res["pre_tax_profit"], curr)),
        (f"Jami soliqlar ({tax['tax_regime']})", fmt_pul(tax["total_tax"], curr)),
        ("Haqiqiy sof foyda (soliqdan keyin)", f"{fmt_pul(res['net_profit'], curr)} ({res['net_margin']:.1f}%)"),
        ("Kassadagi pul", fmt_pul(res["cash_now"], curr)),
        ("Biznes 360° sog'lomlik bahosi", f"{res['umumiy_ball']:.1f} / 100"),
    ]
    for idx, (lbl, val) in enumerate(rows):
        pdf.set_fill_color(241, 245, 249) if idx % 2 == 0 else pdf.set_fill_color(255, 255, 255)
        is_bold = lbl in ("Haqiqiy sof foyda (soliqdan keyin)", "Biznes 360° sog'lomlik bahosi")
        pdf.set_font(font_family, "B" if is_bold else "", 9.5)
        pdf.cell(108, 6.8, safe(lbl), border=1, fill=True)
        pdf.cell(77, 6.8, safe(val), border=1, align="R", fill=True, ln=True)

    pdf.ln(5)

    # 2. 5 yo'nalish bahosi
    pdf.set_font(font_family, "B", 11.5)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(0, 8, safe("2. Korxonaning 5 Yo'nalish Bo'yicha 360° Bahosi"), ln=True)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font(font_family, "", 9.5)
    for k, v in res["ballar"].items():
        pdf.cell(108, 6.2, safe(k), border=1)
        pdf.cell(77, 6.2, safe(f"{v:.1f} / 100"), border=1, align="R", ln=True)

    pdf.ln(5)

    # 3. Top mahsulotlar (1C kirill nomlari ham to'liq chiqadi!)
    if not res["prod_df"].empty:
        pdf.set_font(font_family, "B", 11.5)
        pdf.set_text_color(30, 58, 138)
        pdf.cell(0, 8, safe("3. Asosiy Mahsulotlar Kesimi (Top 6)"), ln=True)
        pdf.set_text_color(15, 23, 42)
        pdf.set_font(font_family, "B", 9)
        pdf.set_fill_color(226, 232, 240)
        pdf.cell(75, 6.5, safe("Mahsulot nomi"), border=1, fill=True)
        pdf.cell(42, 6.5, safe("Savdo"), border=1, align="R", fill=True)
        pdf.cell(40, 6.5, safe("Foyda"), border=1, align="R", fill=True)
        pdf.cell(28, 6.5, safe("Daraja"), border=1, align="C", fill=True, ln=True)

        pdf.set_font(font_family, "", 8.8)
        for _, pr in res["prod_df"].head(6).iterrows():
            nm = safe(str(pr["item_name"])[:34])
            pdf.cell(75, 6.0, nm, border=1)
            pdf.cell(42, 6.0, safe(fmt_pul(pr["tushum"], "")), border=1, align="R")
            pdf.cell(40, 6.0, safe(fmt_pul(pr["sof_foyda"], "")), border=1, align="R")
            pdf.cell(28, 6.0, safe(pr["Daraja"]), border=1, align="C", ln=True)
        pdf.ln(5)

    # 4. Asosiy muammolar va yechimlar
    pdf.set_font(font_family, "B", 11.5)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(0, 8, safe("4. Aniqlangan Muammolar va 3 Oylik Harakatlar Rejasi"), ln=True)
    pdf.set_text_color(15, 23, 42)

    for i, m in enumerate(res["muammolar"][:6], start=1):
        pdf.set_x(pdf.l_margin)
        pdf.set_font(font_family, "B", 9.5)
        pdf.multi_cell(usable_w, 5.8, safe(f"{i}. [{m['bosqich']}] {m['muammo']}"))
        pdf.set_x(pdf.l_margin)
        pdf.set_font(font_family, "", 9)
        pdf.multi_cell(usable_w, 5.2, safe(f"   Sababi: {m['sabab']}"))
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(usable_w, 5.2, safe(f"   Yechim: {m['yechim']} ({m['samara_matn']})"))
        pdf.ln(2)

    try:
        out = pdf.output()
        if isinstance(out, (bytes, bytearray)):
            return bytes(out)
    except TypeError:
        pass
    out = pdf.output(dest="S")
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")


# =========================================================
# 3. 6 VARAQLI TO'LIQ EXCEL HISOBOT
# =========================================================
def build_excel_report(company: dict, res: dict) -> bytes:
    buf = io.BytesIO()
    tax = res["tax"]
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        summary = pd.DataFrame([
            {"Ko'rsatkich": "Korxona nomi", "Qiymat": company["name"]},
            {"Ko'rsatkich": "Faoliyat sohasi", "Qiymat": company["sector"]},
            {"Ko'rsatkich": "Tahlil davri", "Qiymat": res.get("period", {}).get("label", "Barcha davr")},
            {"Ko'rsatkich": "Soliq rejimi", "Qiymat": tax["tax_regime"]},
            {"Ko'rsatkich": "Jami savdo (Tushum)", "Qiymat": res["rev"]},
            {"Ko'rsatkich": "Mahsulot tannarxi", "Qiymat": res["cogs"]},
            {"Ko'rsatkich": "Bevosita xarajatlar", "Qiymat": res["tx_opex"]},
            {"Ko'rsatkich": "Doimiy xarajatlar", "Qiymat": res["fixed_opex"]},
            {"Ko'rsatkich": "Soliqdan oldingi foyda", "Qiymat": res["pre_tax_profit"]},
            {"Ko'rsatkich": "Jami soliqlar", "Qiymat": tax["total_tax"]},
            {"Ko'rsatkich": "Haqiqiy sof foyda (soliqdan keyin)", "Qiymat": res["net_profit"]},
            {"Ko'rsatkich": "Sof foyda ulushi (%)", "Qiymat": round(res["net_margin"], 1)},
            {"Ko'rsatkich": "Biznes bahosi (0-100)", "Qiymat": res["umumiy_ball"]},
        ])
        summary.to_excel(writer, sheet_name="Umumiy_Xulosa", index=False)

        res["tax_compare_df"].to_excel(writer, sheet_name="Soliq_Solishtirish", index=False)

        if not res["edf"].empty:
            res["edf"][["exp_date", "category", "description", "amount"]].rename(
                columns={"exp_date": "Sana", "category": "Xarajat turi", "description": "Izoh", "amount": "Summa"}
            ).to_excel(writer, sheet_name="Doimiy_Xarajatlar", index=False)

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
# 4. 4 VARAQLI EXCEL SHABLON VA XATOSIZ PARSER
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
            "Boshqa xarajat": 300000,
        },
        {
            "Sana": (today - timedelta(days=2)).strftime("%Y-%m-%d"),
            "Bo'lim": "Aksessuarlar",
            "Mahsulot nomi": "Sichqoncha",
            "Miqdor": 10,
            "Tushum": 1800000,
            "Tannarx": 1100000,
            "Boshqa xarajat": 80000,
        },
    ])
    exp_df = pd.DataFrame([
        {
            "Sana": today.strftime("%Y-%m-%d"),
            "Xarajat turi": "Ijara to'lovi",
            "Izoh": "Do'kon oylik ijarasi",
            "Summa": 6500000,
        },
        {
            "Sana": today.strftime("%Y-%m-%d"),
            "Xarajat turi": "Ish haqi (FOT)",
            "Izoh": "Xodimlar oyligi",
            "Summa": 12000000,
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
        exp_df.to_excel(writer, sheet_name="Doimiy_xarajatlar", index=False)
        debts_df.to_excel(writer, sheet_name="Qarzlar", index=False)
        inv_df.to_excel(writer, sheet_name="Ombor", index=False)
    return buf.getvalue()


def parse_uploaded_excel(file_bytes: bytes) -> dict:
    """4 varaqli (Savdo, Doimiy xarajatlar, Qarzlar, Ombor) Excel faylini xatosiz o'qiydi."""
    xls = pd.ExcelFile(io.BytesIO(file_bytes))
    sheet_names = xls.sheet_names
    result = {"tx": pd.DataFrame(), "exp": pd.DataFrame(), "debts": pd.DataFrame(), "inv": pd.DataFrame(), "messages": []}

    tx_sheet = exp_sheet = debt_sheet = inv_sheet = None
    for s in sheet_names:
        sl = s.lower()
        if any(k in sl for k in ("xarajat", "expense", "opex", "doimiy")):
            exp_sheet = exp_sheet or s
        elif any(k in sl for k in ("savdo", "operat", "trans", "sotuv", "data")):
            tx_sheet = tx_sheet or s
        elif any(k in sl for k in ("qarz", "debt")):
            debt_sheet = debt_sheet or s
        elif any(k in sl for k in ("ombor", "inv", "zaxira", "sklad")):
            inv_sheet = inv_sheet or s

    if tx_sheet is None and len(sheet_names) >= 1 and sheet_names[0] not in (exp_sheet, debt_sheet, inv_sheet):
        tx_sheet = sheet_names[0]

    # 1. Savdo
    if tx_sheet:
        raw = pd.read_excel(xls, sheet_name=tx_sheet).dropna(how="all")
        if not raw.empty:
            c_date = find_col(raw, ["sana", "date", "tx_date"])
            c_cat = find_col(raw, ["bo'lim", "guruh", "category", "filial", "tur"])
            c_item = find_col(raw, ["mahsulot nomi", "mahsulot", "item_name", "sku", "nomi", "product"])
            c_qty = find_col(raw, ["miqdor", "soni", "qty", "sotilgan"])
            c_rev = find_col(raw, ["tushum", "savdo", "revenue", "summa"])
            c_cogs = find_col(raw, ["tannarx", "cogs", "xarid"])
            c_opex = find_col(raw, ["boshqa xarajat", "operatsion xarajat", "opex", "xarajat"])

            rows = []
            for _, r in raw.iterrows():
                rev_v = clean_num(r[c_rev], 0.0) if c_rev else 0.0
                cogs_v = clean_num(r[c_cogs], 0.0) if c_cogs else 0.0
                opex_v = clean_num(r[c_opex], 0.0) if c_opex else 0.0
                item_v = clean_text(r[c_item], "") if c_item else ""
                if (not item_v and rev_v == 0 and cogs_v == 0 and opex_v == 0) or item_v.lower() in ("jami", "itogo", "total", "всего"):
                    continue
                rows.append({
                    "tx_date": clean_date_str(r[c_date]) if c_date else date.today().strftime("%Y-%m-%d"),
                    "category": clean_text(r[c_cat], "Umumiy") if c_cat else "Umumiy",
                    "item_name": item_v or "Nomsiz mahsulot",
                    "qty": max(clean_num(r[c_qty], 1.0), 0.0) if c_qty else 1.0,
                    "revenue": rev_v,
                    "cogs": cogs_v,
                    "opex": opex_v,
                })
            if rows:
                result["tx"] = pd.DataFrame(rows)
                result["messages"].append(f"Savdo: {len(rows)} qator")

    # 2. Doimiy xarajatlar
    if exp_sheet:
        raw_e = pd.read_excel(xls, sheet_name=exp_sheet).dropna(how="all")
        if not raw_e.empty:
            c_dt = find_col(raw_e, ["sana", "date", "exp_date"])
            c_cat = find_col(raw_e, ["xarajat turi", "turi", "category", "bo'lim"])
            c_desc = find_col(raw_e, ["izoh", "nomi", "tavsif", "description"])
            c_amt = find_col(raw_e, ["summa", "miqdor", "amount"])
            e_rows = []
            for _, r in raw_e.iterrows():
                amt_v = abs(clean_num(r[c_amt], 0.0)) if c_amt else 0.0
                if amt_v == 0:
                    continue
                cat_v = clean_text(r[c_cat], "Boshqa doimiy xarajat") if c_cat else "Boshqa doimiy xarajat"
                e_rows.append({
                    "exp_date": clean_date_str(r[c_dt]) if c_dt else date.today().strftime("%Y-%m-%d"),
                    "category": cat_v,
                    "description": clean_text(r[c_desc], cat_v) if c_desc else cat_v,
                    "amount": amt_v,
                    "is_recurring": 1,
                })
            if e_rows:
                result["exp"] = pd.DataFrame(e_rows)
                result["messages"].append(f"Doimiy xarajatlar: {len(e_rows)} qator")

    # 3. Qarzlar
    if debt_sheet:
        raw_d = pd.read_excel(xls, sheet_name=debt_sheet).dropna(how="all")
        if not raw_d.empty:
            c_cp = find_col(raw_d, ["hamkor", "kontragent", "mijoz", "counterparty", "nomi"])
            c_type = find_col(raw_d, ["qarz turi", "turi", "type", "debt_type"])
            c_amt = find_col(raw_d, ["summa", "amount", "qoldiq"])
            c_due = find_col(raw_d, ["muddat", "due", "sana"])
            c_st = find_col(raw_d, ["holat", "status"])
            d_rows = []
            for _, r in raw_d.iterrows():
                amt_v = clean_num(r[c_amt], 0.0) if c_amt else 0.0
                cp_v = clean_text(r[c_cp], "") if c_cp else ""
                if not cp_v and amt_v == 0:
                    continue
                due_s = clean_date_str(r[c_due]) if c_due else date.today().strftime("%Y-%m-%d")
                d_rows.append({
                    "counterparty": cp_v or "Noma'lum hamkor",
                    "debt_type": normalize_debt_type(r[c_type]) if c_type else "Bizga qarzdor",
                    "amount": amt_v,
                    "due_date": due_s,
                    "status": normalize_debt_status(r[c_st] if c_st else "", due_s),
                })
            if d_rows:
                result["debts"] = pd.DataFrame(d_rows)
                result["messages"].append(f"Qarzlar: {len(d_rows)} qator")

    # 4. Ombor
    if inv_sheet:
        raw_i = pd.read_excel(xls, sheet_name=inv_sheet).dropna(how="all")
        if not raw_i.empty:
            c_item = find_col(raw_i, ["mahsulot", "item", "tovar", "nomi"])
            c_cat = find_col(raw_i, ["bo'lim", "guruh", "category"])
            c_qty = find_col(raw_i, ["qoldiq", "miqdor", "soni", "qty"])
            c_cost = find_col(raw_i, ["tannarx", "narx", "cost"])
            c_last = find_col(raw_i, ["oxirgi", "sana", "last_sale"])
            i_rows = []
            for _, r in raw_i.iterrows():
                item_v = clean_text(r[c_item], "") if c_item else ""
                qty_v = clean_num(r[c_qty], 0.0) if c_qty else 0.0
                if not item_v and qty_v == 0:
                    continue
                i_rows.append({
                    "item_name": item_v or "Nomsiz tovar",
                    "category": clean_text(r[c_cat], "Umumiy") if c_cat else "Umumiy",
                    "qty": qty_v,
                    "unit_cost": clean_num(r[c_cost], 0.0) if c_cost else 0.0,
                    "last_sale_date": clean_date_str(r[c_last]) if c_last else date.today().strftime("%Y-%m-%d"),
                })
            if i_rows:
                result["inv"] = pd.DataFrame(i_rows)
                result["messages"].append(f"Ombor: {len(i_rows)} qator")

    return result
