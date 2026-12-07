"""
onec.py — 1C Integratsiya moduli:
- 1C Smart Excel Import (Валовая прибыль, Взаиморасчеты / ОСВ, Остатки товаров)
- Jonli 1C OData API (1C:Buxgalteriya 8.3, 1C:UT 11, 1C:UNF, 1UZ)
- Lokal ofis 1C -> Supabase Avto-Ko'prik skripti (Savdo + Qarzlar + Ombor)
"""
import base64
import io
import json
import ssl
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from urllib.parse import quote

import numpy as np
import pandas as pd

from db import (
    clean_date_str,
    clean_num,
    clean_text,
    find_col,
    normalize_debt_status,
    normalize_debt_type,
)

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
        [(today - timedelta(days=25)).strftime("%d.%m.%Y"), "Ноутбуки", "Ноутбук Lenovo IdeaPad 3", 4, 28800000, 23200000, 1200000],
        [(today - timedelta(days=20)).strftime("%d.%m.%Y"), "Смартфоны", "Смартфон Samsung Galaxy A55", 6, 27000000, 22200000, 950000],
        [(today - timedelta(days=15)).strftime("%d.%m.%Y"), "Мониторы", "Монитор Dell 24", 5, 12000000, 9500000, 500000],
        [(today - timedelta(days=10)).strftime("%d.%m.%Y"), "Принтеры", "Принтер HP LaserJet M111w", 2, 4600000, 4500000, 400000],
        [(today - timedelta(days=4)).strftime("%d.%m.%Y"), "Аксессуары", "Мышь и клавиатура", 25, 6250000, 3750000, 350000],
        ["Итого", "", "", 42, 78650000, 63150000, 3400000],
    ]

    debts_rows = [
        ["Оборотно-сальдовая ведомость по контрагентам (1C:Бухгалтерия 8.3)", "", "", ""],
        [f"На дату: {p_end}", "", "", ""],
        ["", "", "", ""],
        ["Контрагент", "Конечное сальдо Дебет", "Конечное сальдо Кредит", "Срок оплаты"],
        ["ООО МегаСавдо", 19500000, 0, (today - timedelta(days=10)).strftime("%d.%m.%Y")],
        ["Бухоро Офис Маркази", 8400000, 0, (today + timedelta(days=14)).strftime("%d.%m.%Y")],
        ["ТехноИмпорт Улгуржи", 0, 16200000, (today + timedelta(days=7)).strftime("%d.%m.%Y")],
        ["Тезкор Логистика МЧЖ", 0, 3900000, (today - timedelta(days=3)).strftime("%d.%m.%Y")],
        ["Итого", 27900000, 20100000, ""],
    ]

    inv_rows = [
        ["Ведомость по товарам на складах (1C)", "", "", "", ""],
        [f"На дату: {p_end}", "", "", "", ""],
        ["", "", "", "", ""],
        ["Номенклатура", "Склад", "Конечный остаток", "Стоимость остатка", "Последняя продажа"],
        ["Ноутбук Lenovo IdeaPad 3", "Основной склад", 6, 34800000, (today - timedelta(days=5)).strftime("%d.%m.%Y")],
        ["Смартфон Samsung Galaxy A55", "Основной склад", 10, 37000000, (today - timedelta(days=6)).strftime("%d.%m.%Y")],
        ["Старый VGA кабель 3м", "Архив склад", 40, 1400000, (today - timedelta(days=120)).strftime("%d.%m.%Y")],
        ["Всего", "", 56, 73200000, ""],
    ]

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame(sales_rows).to_excel(writer, sheet_name="Валовая прибыль", index=False, header=False)
        pd.DataFrame(debts_rows).to_excel(writer, sheet_name="Взаиморасчеты", index=False, header=False)
        pd.DataFrame(inv_rows).to_excel(writer, sheet_name="Остатки товаров", index=False, header=False)
    return buf.getvalue()


def parse_1c_smart_excel(file_bytes: bytes, report_hint: str = "auto") -> dict:
    """1C:Buxgalteriya 8.3, 1C:UT va 1UZ tayyor Excel hisobotlarini xatosiz o'qiydi."""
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
            base = clean_text(h, f"Ustun_{i+1}")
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

        # A. SAVDO / ВАЛОВАЯ ПРИБЫЛЬ
        if kind == "sales":
            c_date = find_col(df, ["дата", "период", "sana", "date"])
            c_cat = find_col(df, ["подразделение", "группа", "категория", "склад", "bo'lim", "guruh", "category"])
            c_item = find_col(df, ["номенклатура", "товар", "наименование", "услуга", "mahsulot nomi", "mahsulot", "item_name", "nomi"])
            c_qty = find_col(df, ["количество", "кол-во", "miqdor", "soni", "qty"])
            c_rev = find_col(df, ["выручка", "сумма продажи", "продажа", "сумма с ндс", "сумма", "оборот", "tushum", "savdo", "revenue"])
            c_cogs = find_col(df, ["себестоимость", "стоимость закупки", "закупка", "tannarx", "cogs"])
            c_opex = find_col(df, ["доп. расходы", "доп расходы", "расходы", "затраты", "boshqa xarajat", "xarajat", "opex"])

            if not (c_item or c_rev):
                continue

            rows = []
            for _, r in df.iterrows():
                item_v = clean_text(r[c_item], "") if c_item else ""
                first_cell = clean_text(r.iloc[0], "")
                if _is_summary_row(item_v) or _is_summary_row(first_cell):
                    continue
                rev_v = clean_num(r[c_rev], 0.0) if c_rev else 0.0
                cogs_v = clean_num(r[c_cogs], 0.0) if c_cogs else 0.0
                opex_v = clean_num(r[c_opex], 0.0) if c_opex else 0.0
                if (not item_v and rev_v == 0 and cogs_v == 0) or (rev_v == 0 and cogs_v == 0 and opex_v == 0):
                    continue
                rows.append({
                    "tx_date": clean_date_str(r[c_date]) if c_date else date.today().strftime("%Y-%m-%d"),
                    "category": clean_text(r[c_cat], "1C Savdo") if c_cat else "1C Savdo",
                    "item_name": item_v or "Nomsiz mahsulot",
                    "qty": max(clean_num(r[c_qty], 1.0), 0.0) if c_qty else 1.0,
                    "revenue": rev_v,
                    "cogs": cogs_v,
                    "opex": opex_v,
                })
            if rows:
                tx_frames.append(pd.DataFrame(rows))
                res["messages"].append(f"'{sheet_name}' (Savdo): {len(rows)} ta qator")

        # B. QARZLAR / ВЗАИМОРАСЧЕТЫ / ОСВ
        elif kind == "debts":
            c_cp = find_col(df, ["контрагент", "покупатель", "поставщик", "клиент", "hamkor", "mijoz", "counterparty", "наименование"])
            c_deb = find_col(df, ["конечное сальдо дебет", "сальдо дебет", "дебет", "долг клиента", "нам должны", "дебитор"])
            c_cred = find_col(df, ["конечное сальдо кредит", "сальдо кредит", "кредит", "наш долг", "мы должны", "кредитор"])
            c_amt = find_col(df, ["задолженность", "конечный остаток", "остаток", "сумма", "summa", "amount"])
            c_type = find_col(df, ["вид задолженности", "qarz turi", "тип", "turi"])
            c_due = find_col(df, ["срок оплаты", "дата оплаты", "muddat", "срок", "due", "дата"])
            c_st = find_col(df, ["статус", "состояние", "holat", "status"])

            if not c_cp:
                continue

            d_rows = []
            for _, r in df.iterrows():
                cp_v = clean_text(r[c_cp], "")
                if not cp_v or _is_summary_row(cp_v) or _is_summary_row(clean_text(r.iloc[0], "")):
                    continue
                due_s = clean_date_str(r[c_due]) if c_due else (date.today() + timedelta(days=10)).strftime("%Y-%m-%d")

                if c_deb or c_cred:
                    deb_v = abs(clean_num(r[c_deb], 0.0)) if c_deb else 0.0
                    cred_v = abs(clean_num(r[c_cred], 0.0)) if c_cred else 0.0
                    if deb_v > 0:
                        d_rows.append({
                            "counterparty": cp_v,
                            "debt_type": "Bizga qarzdor",
                            "amount": deb_v,
                            "due_date": due_s,
                            "status": normalize_debt_status(r[c_st] if c_st else "", due_s),
                        })
                    if cred_v > 0:
                        d_rows.append({
                            "counterparty": cp_v,
                            "debt_type": "Bizning qarzimiz",
                            "amount": cred_v,
                            "due_date": due_s,
                            "status": normalize_debt_status(r[c_st] if c_st else "", due_s),
                        })
                elif c_amt:
                    raw_amt = clean_num(r[c_amt], 0.0)
                    if abs(raw_amt) == 0:
                        continue
                    dtype = normalize_debt_type(r[c_type]) if c_type else ("Bizga qarzdor" if raw_amt >= 0 else "Bizning qarzimiz")
                    d_rows.append({
                        "counterparty": cp_v,
                        "debt_type": dtype,
                        "amount": abs(raw_amt),
                        "due_date": due_s,
                        "status": normalize_debt_status(r[c_st] if c_st else "", due_s),
                    })
            if d_rows:
                debt_frames.append(pd.DataFrame(d_rows))
                res["messages"].append(f"'{sheet_name}' (Qarzlar): {len(d_rows)} ta kontragent")

        # C. OMBOR / ОСТАТКИ ТОВАРОВ
        elif kind == "inv":
            c_item = find_col(df, ["номенклатура", "товар", "наименование", "mahsulot", "item_name", "nomi"])
            c_cat = find_col(df, ["склад", "группа", "категория", "bo'lim", "guruh", "category"])
            c_qty = find_col(df, ["конечный остаток", "в наличии", "остаток", "количество", "кол-во", "qoldiq", "qty"])
            c_unit = find_col(df, ["цена", "учетная цена", "себестоимость ед", "birlik tannarxi", "tannarx", "unit_cost"])
            c_tot = find_col(df, ["стоимость остатка", "стоимость", "сумма остатка", "сумма", "qiymat"])
            c_last = find_col(df, ["последняя продажа", "oxirgi", "дата", "last_sale"])

            if not c_item:
                continue

            i_rows = []
            for _, r in df.iterrows():
                item_v = clean_text(r[c_item], "")
                if not item_v or _is_summary_row(item_v) or _is_summary_row(clean_text(r.iloc[0], "")):
                    continue
                qty_v = clean_num(r[c_qty], 0.0) if c_qty else 0.0
                if qty_v <= 0:
                    continue
                unit_v = clean_num(r[c_unit], 0.0) if c_unit else 0.0
                if unit_v == 0 and c_tot:
                    tot_v = clean_num(r[c_tot], 0.0)
                    unit_v = (tot_v / qty_v) if qty_v > 0 else 0.0
                i_rows.append({
                    "item_name": item_v,
                    "category": clean_text(r[c_cat], "1C Ombor") if c_cat else "1C Ombor",
                    "qty": qty_v,
                    "unit_cost": unit_v,
                    "last_sale_date": clean_date_str(r[c_last]) if c_last else date.today().strftime("%Y-%m-%d"),
                })
            if i_rows:
                inv_frames.append(pd.DataFrame(i_rows))
                res["messages"].append(f"'{sheet_name}' (Ombor): {len(i_rows)} ta tovar")

    if tx_frames:
        res["tx"] = pd.concat(tx_frames, ignore_index=True)
    if debt_frames:
        res["debts"] = pd.concat(debt_frames, ignore_index=True)
    if inv_frames:
        res["inv"] = pd.concat(inv_frames, ignore_index=True)
    return res


# =========================================================
# 2. JONLI 1C ODATA API
# =========================================================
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


def parse_odata_sales_payload(items: list, catalog_names: dict = None) -> pd.DataFrame:
    catalog_names = catalog_names or {}
    rows = []
    for rec in items or []:
        if not isinstance(rec, dict) or rec.get("DeletionMark") is True:
            continue
        dt_val = rec.get("Date") or rec.get("Period") or rec.get("Дата") or rec.get("Период")
        tx_date = clean_date_str(dt_val)
        cat_name = clean_text(rec.get("Склад") or rec.get("Подразделение") or "1C OData", "1C OData")

        goods = rec.get("Товары") or rec.get("Услуги")
        if isinstance(goods, list) and goods:
            for g in goods:
                if not isinstance(g, dict):
                    continue
                n_key = g.get("Номенклатура_Key") or ""
                item_name = clean_text(
                    g.get("Номенклатура") or catalog_names.get(n_key) or g.get("Содержание"),
                    f"1C Tovar ({str(n_key)[:6]})" if n_key else "1C Mahsulot",
                )
                qty = max(clean_num(g.get("Количество"), 1.0), 0.0)
                rev = clean_num(g.get("Сумма") or g.get("СуммаСНДС") or g.get("Выручка"), 0.0)
                cogs = clean_num(g.get("Себестоимость") or g.get("Стоимость"), 0.0)
                if rev == 0 and cogs == 0:
                    continue
                rows.append({
                    "tx_date": tx_date,
                    "category": cat_name,
                    "item_name": item_name,
                    "qty": qty,
                    "revenue": rev,
                    "cogs": cogs,
                    "opex": clean_num(g.get("ДопРасходы"), 0.0),
                })
        else:
            n_key = rec.get("Номенклатура_Key") or ""
            item_name = clean_text(
                rec.get("Номенклатура") or catalog_names.get(n_key) or rec.get("Number") or rec.get("Номер"),
                "1C Savdo hujjati",
            )
            qty = max(clean_num(rec.get("Количество") or rec.get("КоличествоTurnover"), 1.0), 0.0)
            rev = clean_num(
                rec.get("СуммаДокумента") or rec.get("СуммаВыручки") or rec.get("Выручка") or rec.get("Сумма") or rec.get("СтоимостьTurnover"),
                0.0,
            )
            cogs = clean_num(
                rec.get("Себестоимость") or rec.get("СтоимостьЗакупки") or rec.get("СебестоимостьTurnover"),
                0.0,
            )
            opex = clean_num(rec.get("ДопРасходы") or rec.get("Расходы"), 0.0)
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


def parse_odata_debts_payload(items: list, partner_names: dict = None) -> pd.DataFrame:
    partner_names = partner_names or {}
    rows = []
    due_default = (date.today() + timedelta(days=10)).strftime("%Y-%m-%d")
    for rec in items or []:
        if not isinstance(rec, dict):
            continue
        p_key = rec.get("Контрагент_Key") or rec.get("Партнер_Key") or ""
        cp = clean_text(
            rec.get("Контрагент") or rec.get("Партнер") or partner_names.get(p_key),
            f"Kontragent ({str(p_key)[:6]})" if p_key else "1C Hamkor",
        )
        amt = clean_num(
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
        due_s = clean_date_str(rec.get("ДатаПлатежа") or rec.get("СрокОплаты")) if (rec.get("ДатаПлатежа") or rec.get("СрокОплаты")) else due_default
        rows.append({
            "counterparty": cp,
            "debt_type": dtype,
            "amount": abs(amt),
            "due_date": due_s,
            "status": normalize_debt_status("", due_s),
        })
    return pd.DataFrame(rows)


def parse_odata_inv_payload(items: list, catalog_names: dict = None) -> pd.DataFrame:
    catalog_names = catalog_names or {}
    rows = []
    today_s = date.today().strftime("%Y-%m-%d")
    for rec in items or []:
        if not isinstance(rec, dict):
            continue
        n_key = rec.get("Номенклатура_Key") or ""
        item_name = clean_text(
            rec.get("Номенклатура") or catalog_names.get(n_key),
            f"1C Tovar ({str(n_key)[:6]})" if n_key else "1C Tovar",
        )
        qty = clean_num(
            rec.get("ВНаличииBalance") or rec.get("КоличествоBalance") or rec.get("Остаток") or rec.get("Количество"),
            0.0,
        )
        if qty <= 0:
            continue
        tot_val = clean_num(rec.get("СтоимостьBalance") or rec.get("СуммаBalance") or rec.get("Стоимость"), 0.0)
        unit_cost = clean_num(rec.get("Цена"), 0.0)
        if unit_cost == 0 and tot_val > 0:
            unit_cost = tot_val / qty
        rows.append({
            "item_name": item_name,
            "category": clean_text(rec.get("Склад") or "1C Ombor", "1C Ombor"),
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
            tx_df = parse_odata_sales_payload(data.get("value", []), catalog_names)
            out["tx"] = tx_df
            out["messages"].append(f"Savdo: {len(tx_df)} ta")
        except Exception as exc:
            out["errors"].append(f"Savdo yuklashda xato: {exc}")

    if debts_entity:
        try:
            url = f"{base}/{quote(debts_entity)}?$format=json&$top=500"
            data = _odata_get_json(url, user, password, timeout=15)
            d_df = parse_odata_debts_payload(data.get("value", []), partner_names)
            out["debts"] = d_df
            out["messages"].append(f"Qarzlar: {len(d_df)} ta")
        except Exception as exc:
            out["errors"].append(f"Qarzlar yuklashda xato: {exc}")

    if inv_entity:
        try:
            url = f"{base}/{quote(inv_entity)}?$format=json&$top=500"
            data = _odata_get_json(url, user, password, timeout=15)
            i_df = parse_odata_inv_payload(data.get("value", []), catalog_names)
            out["inv"] = i_df
            out["messages"].append(f"Ombor: {len(i_df)} ta")
        except Exception as exc:
            out["errors"].append(f"Ombor yuklashda xato: {exc}")

    return out


# =========================================================
# 3. LOKAL 1C -> SUPABASE AVTO-KO'PRIK SKRIPTI (SAVDO + QARZ + OMBOR)
# =========================================================
def build_local_1c_bridge_script(company_id: int, company_name: str) -> str:
    safe_name = str(company_name).replace('"', "'")
    lines = [
        "# Biznes Yordamchi — Lokal 1C -> Supabase Avtomatik Ko'prik Skripti (v2)",
        f"# Korxona: {safe_name} (ID: {int(company_id)})",
        "# Savdo, Qarzlar (OSV) va Ombor qoldiqlarini bir vaqtda bulutga yuklaydi.",
        "#",
        "# O'rnatish (ofis kompyuterida 1 marta):  pip install pg8000 pandas openpyxl",
        "# Ishga tushirish:                        python sync_1c_bridge.py",
        "",
        "import glob",
        "import os",
        "import ssl",
        "from datetime import date, datetime, timedelta",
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
        '    keys = ("номенклатура", "товар", "выручка", "себестоимость", "контрагент", "дебет", "кредит", "остаток", "mahsulot", "tushum")',
        "    best_idx, best_score = 0, -1",
        "    for idx in range(min(len(raw_df), 25)):",
        "        vals = [str(v).strip().lower() for v in raw_df.iloc[idx].tolist() if pd.notna(v)]",
        "        score = sum(1 for cell in vals if any(k in cell for k in keys))",
        "        if score > best_score:",
        "            best_idx, best_score = idx, score",
        "    return best_idx if best_score >= 2 else 0",
        "",
        "",
        "def pick_col(df: pd.DataFrame, keys):",
        "    cols = {str(c).lower().strip(): c for c in df.columns}",
        "    for k in keys:",
        "        for cl, orig in cols.items():",
        "            if k in cl:",
        "                return orig",
        "    return None",
        "",
        "",
        "def sync_latest_1c_file():",
        '    files = sorted(glob.glob(os.path.join(EXPORT_FOLDER, "*.xlsx")), key=os.path.getmtime, reverse=True)',
        "    if not files:",
        '        print(f"Papkada .xlsx fayl topilmadi: {EXPORT_FOLDER}")',
        "        return",
        "",
        "    latest = files[0]",
        '    print(f"O\'qilmoqda: {latest}")',
        "    xls = pd.ExcelFile(latest)",
        "    tx_rows, debt_rows, inv_rows = [], [], []",
        '    today_s = date.today().strftime("%Y-%m-%d")',
        '    due_def = (date.today() + timedelta(days=10)).strftime("%Y-%m-%d")',
        "",
        "    for sh in xls.sheet_names:",
        "        raw = pd.read_excel(xls, sheet_name=sh, header=None)",
        "        if raw.empty:",
        "            continue",
        "        hdr = find_header_row(raw)",
        "        df = raw.iloc[hdr + 1:].copy()",
        "        df.columns = [str(c).strip() for c in raw.iloc[hdr].tolist()]",
        '        df = df.dropna(how="all")',
        '        cols_str = " | ".join(str(c).lower() for c in df.columns)',
        "        sl = sh.lower()",
        "",
        '        if any(k in sl for k in ("взаиморасчет", "осв", "qarz")) or ("контрагент" in cols_str and ("дебет" in cols_str or "кредит" in cols_str)):',
        '            c_cp = pick_col(df, ["контрагент", "покупатель", "hamkor"])',
        '            c_deb = pick_col(df, ["дебет"])',
        '            c_cred = pick_col(df, ["кредит"])',
        "            if c_cp:",
        "                for _, r in df.iterrows():",
        '                    cp = str(r[c_cp]).strip() if pd.notna(r[c_cp]) else ""',
        '                    if not cp or cp.lower().startswith(("итого", "всего", "jami")):',
        "                        continue",
        '                    deb = abs(float(pd.to_numeric(r[c_deb], errors="coerce") or 0)) if c_deb else 0.0',
        '                    cred = abs(float(pd.to_numeric(r[c_cred], errors="coerce") or 0)) if c_cred else 0.0',
        "                    if deb > 0:",
        '                        debt_rows.append((COMPANY_ID, cp, "Bizga qarzdor", deb, due_def, "Muddatida"))',
        "                    if cred > 0:",
        '                        debt_rows.append((COMPANY_ID, cp, "Bizning qarzimiz", cred, due_def, "Muddatida"))',
        '        elif any(k in sl for k in ("остат", "склад", "ombor")) or ("остаток" in cols_str and "выручка" not in cols_str):',
        '            c_it = pick_col(df, ["номенклатура", "товар", "mahsulot"])',
        '            c_q = pick_col(df, ["конечный остаток", "остаток", "qoldiq"])',
        '            c_tot = pick_col(df, ["стоимость", "сумма"])',
        "            if c_it and c_q:",
        "                for _, r in df.iterrows():",
        '                    nm = str(r[c_it]).strip() if pd.notna(r[c_it]) else ""',
        '                    if not nm or nm.lower().startswith(("итого", "всего", "jami")):',
        "                        continue",
        '                    q = float(pd.to_numeric(r[c_q], errors="coerce") or 0)',
        "                    if q <= 0:",
        "                        continue",
        '                    tot = float(pd.to_numeric(r[c_tot], errors="coerce") or 0) if c_tot else 0.0',
        '                    inv_rows.append((COMPANY_ID, nm, "1C Ombor", q, (tot / q if q > 0 else 0.0), today_s))',
        "        else:",
        '            c_it = pick_col(df, ["номенклатура", "товар", "mahsulot"])',
        '            c_rev = pick_col(df, ["выручка", "сумма продажи", "tushum", "сумма"])',
        '            c_cogs = pick_col(df, ["себестоимость", "tannarx"])',
        '            c_q = pick_col(df, ["количество", "кол-во", "miqdor"])',
        "            if c_it and c_rev:",
        "                for _, r in df.iterrows():",
        '                    nm = str(r[c_it]).strip() if pd.notna(r[c_it]) else ""',
        '                    if not nm or nm.lower().startswith(("итого", "всего", "jami")):',
        "                        continue",
        '                    rev = float(pd.to_numeric(r[c_rev], errors="coerce") or 0)',
        '                    cogs = float(pd.to_numeric(r[c_cogs], errors="coerce") or 0) if c_cogs else 0.0',
        '                    q = float(pd.to_numeric(r[c_q], errors="coerce") or 1) if c_q else 1.0',
        "                    if rev == 0 and cogs == 0:",
        "                        continue",
        '                    tx_rows.append((COMPANY_ID, today_s, "1C Avto", nm, q, rev, cogs, 0.0))',
        "",
        "    conn = connect_supabase(SUPABASE_URL)",
        "    try:",
        "        cur = conn.cursor()",
        "        if tx_rows:",
        '            cur.execute("DELETE FROM transactions WHERE company_id = %s", (COMPANY_ID,))',
        '            cur.executemany("INSERT INTO transactions (company_id, tx_date, category, item_name, qty, revenue, cogs, opex) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", tx_rows)',
        "        if debt_rows:",
        '            cur.execute("DELETE FROM debts WHERE company_id = %s", (COMPANY_ID,))',
        '            cur.executemany("INSERT INTO debts (company_id, counterparty, debt_type, amount, due_date, status) VALUES (%s,%s,%s,%s,%s,%s)", debt_rows)',
        "        if inv_rows:",
        '            cur.execute("DELETE FROM inventory WHERE company_id = %s", (COMPANY_ID,))',
        '            cur.executemany("INSERT INTO inventory (company_id, item_name, category, qty, unit_cost, last_sale_date) VALUES (%s,%s,%s,%s,%s,%s)", inv_rows)',
        '        status = f"Ko\'prik: savdo={len(tx_rows)}, qarz={len(debt_rows)}, ombor={len(inv_rows)}"',
        "        cur.execute(",
        '            "INSERT INTO onec_settings (company_id, last_sync_at, last_sync_status) VALUES (%s, %s, %s) "',
        '            "ON CONFLICT(company_id) DO UPDATE SET last_sync_at=excluded.last_sync_at, last_sync_status=excluded.last_sync_status",',
        '            (COMPANY_ID, datetime.now().strftime("%Y-%m-%d %H:%M"), status),',
        "        )",
        "        conn.commit()",
        '        print("TAYYOR!", status)',
        "    finally:",
        "        conn.close()",
        "",
        "",
        'if __name__ == "__main__":',
        '    if "LOYIHA_ID" in SUPABASE_URL:',
        '        print("DIQQAT: Avval skript ichidagi SUPABASE_URL qatoriga o\'z bazangiz havolasini yozing!")',
        "    else:",
        "        sync_latest_1c_file()",
    ]
    return "\n".join(lines) + "\n"
