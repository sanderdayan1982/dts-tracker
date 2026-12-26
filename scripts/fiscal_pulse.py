"""Fiscal pulse: DTS cash flows compared with the same point of the previous year.

Reading, not forecasting: each indicator says whether that part of the economy is running
hotter or colder than a year ago, using official cumulative DTS amounts (MTD and FYTD).
Comparisons use the same number of DTS sessions (same position in the month or fiscal year),
never calendar sums. Income-type lines are also shown net of CPI inflation.
"""
from __future__ import annotations
import datetime as dt
from institutional_core import business_day, finite, iso, parse_time

# kind: pct (YoY %), net (level difference in USD bn). good: up | down | none (pressure/context)
INDICATORS = [
  # ---- Labour market -> NFP and unemployment rate
  {"id": "withheld", "theme": "labor", "parts": ["WITHHELD_FICA"], "good": "up", "real": True,
   "es": "Retenciones de nómina (IRPF + FICA)", "en": "Payroll withholding (income tax + FICA)",
   "up_es": "Más masa salarial: más empleo, horas o salarios que hace un año", "down_es": "Menos masa salarial que hace un año: empleo u horas pierden fuerza",
   "up_en": "Larger wage bill than a year ago: more jobs, hours or pay", "down_en": "Smaller wage bill than a year ago: labour losing momentum",
   "note_es": "Nominal: mezcla empleo, horas, salarios y normas fiscales. Se compara también descontando la inflación.",
   "note_en": "Nominal: mixes jobs, hours, pay and tax rules. Also shown net of inflation.", "feeds": ["nfp", "unemployment"]},
  {"id": "dol", "theme": "labor", "parts": ["DOL_UNEMP_BEN"], "good": "down",
   "es": "Prestaciones por desempleo (DOL)", "en": "Unemployment benefits (DOL)",
   "up_es": "Más prestaciones pagadas: más personas cobrando el paro", "down_es": "Menos prestaciones pagadas: menos personas cobrando el paro",
   "up_en": "More benefits paid: more people drawing unemployment", "down_en": "Fewer benefits paid: fewer people drawing unemployment",
   "note_es": "Va por detrás de las solicitudes iniciales; refleja el paro de continuación.", "note_en": "Lags initial claims; reflects continuing unemployment.",
   "feeds": ["unemployment", "claims"]},
  {"id": "snap", "theme": "labor", "parts": ["USDA_SNAP"], "good": "down",
   "es": "SNAP (cupones de alimentos)", "en": "SNAP (food stamps)",
   "up_es": "Más SNAP: más hogares o importes más altos", "down_es": "Menos SNAP: menos necesidad o normas de acceso más estrictas; el DTS no distingue",
   "up_en": "More SNAP: more households or larger benefits", "down_en": "Less SNAP: less need or tighter eligibility rules; DTS cannot tell which",
   "note_es": "También lo mueven las normas de elegibilidad y el ajuste anual de prestaciones de octubre.",
   "note_en": "Also driven by eligibility rules and the October benefit adjustment.", "feeds": ["unemployment", "retail"]},
  {"id": "fed_salaries", "theme": "labor", "parts": ["FED_SALARIES_EFT"], "good": "up", "real": True,
   "es": "Salarios federales (empleo público)", "en": "Federal salaries (public employment)",
   "up_es": "Más nómina federal que hace un año", "down_es": "Menos nómina federal que hace un año",
   "up_en": "Larger federal payroll than a year ago", "down_en": "Smaller federal payroll than a year ago",
   "note_es": "Nóminas quincenales: un mes puede tener una nómina más o menos. Incluye subidas salariales.",
   "note_en": "Bi-weekly payrolls: a month can hold one more or fewer payday. Includes pay raises.", "feeds": ["nfp"]},
  # ---- Consumption and saving -> retail sales
  {"id": "refunds", "theme": "consumption", "parts": ["INDIV_REFUNDS_EFT", "INDIV_REFUNDS_CHECKS"], "good": "up",
   "es": "Devoluciones de impuestos a hogares (transferencia + cheque)", "en": "Individual tax refunds (EFT + checks)",
   "up_es": "Más devoluciones: más liquidez para consumo a corto plazo o ahorro", "down_es": "Menos devoluciones: menos liquidez extra para los hogares",
   "up_en": "More refunds: more cash for near-term spending or saving", "down_en": "Fewer refunds: less extra cash for households",
   "note_es": "Total de la Tabla V. El IRS está pasando de cheque a transferencia: mirar solo las transferencias exagera la subida. Muy estacional (febrero-abril). El estado mensual contabiliza de otra forma: si no coinciden, vale la dirección, no el tamaño.",
   "note_en": "Table V total. The IRS is moving from checks to EFT, so EFT alone overstates the rise. Highly seasonal (Feb-Apr). The monthly statement books refunds differently: when both disagree, trust the direction, not the size.",
   "feeds": ["retail"]},
  {"id": "tsp_in", "theme": "consumption", "parts": ["TSP_DEP"], "good": "none",
   "es": "Plan de ahorro federal TSP · aportaciones", "en": "Thrift Savings Plan · contributions",
   "up_es": "Más aportaciones: más capacidad de ahorro de los empleados públicos", "down_es": "Menos aportaciones: menos ahorro o menos empleados aportando",
   "up_en": "More contributions: more saving by federal staff", "down_en": "Fewer contributions: less saving or fewer contributors",
   "note_es": "Ahorro del empleo federal, no consumo ni todo el país: se muestra, pero no puntúa en el bloque.", "note_en": "Saving by federal staff, not spending and not the whole country: shown, but not scored in the block.", "feeds": []},
  {"id": "tsp_out", "theme": "consumption", "parts": ["TSP_WD"], "good": "none",
   "es": "Plan de ahorro federal TSP · retiradas", "en": "Thrift Savings Plan · withdrawals",
   "up_es": "Más retiradas: jubilaciones, salidas del empleo público o necesidad de liquidez", "down_es": "Menos retiradas que hace un año",
   "up_en": "More withdrawals: retirements, separations or liquidity needs", "down_en": "Fewer withdrawals than a year ago",
   "note_es": "Con recortes federales suben las salidas y las retiradas; no es por sí solo sentimiento.",
   "note_en": "Federal cuts raise separations and withdrawals; not sentiment on its own.", "feeds": []},
  # ---- Growth and profits -> GDP
  {"id": "corporate", "theme": "growth", "parts": ["CORP_INCOME"], "good": "up", "real": True, "lumpy": True,
   "es": "Impuesto de sociedades", "en": "Corporate income tax",
   "up_es": "Más recaudación corporativa: beneficios empresariales más altos", "down_es": "Menos recaudación corporativa: beneficios más bajos o cambios fiscales",
   "up_en": "More corporate tax: higher profits", "down_en": "Less corporate tax: lower profits or tax changes",
   "note_es": "Pagos trimestrales (15 de abril, junio, septiembre y diciembre): se juzga con los últimos 12 meses, que contienen cada vencimiento una vez.",
   "note_en": "Quarterly payments (15 Apr, Jun, Sep, Dec): judged on the last 12 months, which hold every due date once.", "feeds": ["gdp"]},
  {"id": "self_employed", "theme": "growth", "parts": ["NON_WITHHELD_ELEC", "NON_WITHHELD_OTHER"], "good": "up", "real": True, "lumpy": True,
   "es": "Impuestos individuales sin retención", "en": "Non-withheld individual income taxes",
   "up_es": "Más impuestos por rentas no salariales: autónomos, plusvalías, dividendos, intereses o alquileres; el DTS no distingue", "down_es": "Menos impuestos por rentas no salariales; el DTS no distingue de cuál",
   "up_en": "More tax on non-wage income: self-employment, capital gains, dividends, interest or rents; DTS cannot tell which", "down_en": "Less tax on non-wage income; DTS cannot tell which",
   "note_es": "No son solo autónomos: una ganancia de bolsa también entra aquí. Suma electrónico + otros. Pagos trimestrales (15 de enero, abril, junio y septiembre) y liquidación de abril: se juzga con los últimos 12 meses, que contienen cada vencimiento una vez.",
   "note_en": "Not only the self-employed: a stock-market gain also lands here. Electronic + other. Quarterly payments (15 Jan, Apr, Jun, Sep) and April settlement: judged on the last 12 months, which hold every due date once.", "feeds": ["gdp"]},
  # ---- External sector -> trade balance, imports
  {"id": "customs", "theme": "trade", "parts": ["CUSTOMS_DUTIES", "-CBP_WD"], "gross": ["CUSTOMS_DUTIES"], "paid_back": ["CBP_WD"], "estimated": True, "good": "none",
   "es": "Caja neta de aduanas (aproximación)", "en": "Customs net cash proxy (duties − CBP payments)",
   "up_es": "Más aduanas netas que hace un año: aranceles, importaciones o menos devoluciones; el DTS no distingue", "down_es": "Menos aduanas netas que hace un año: devoluciones de aranceles, tipos más bajos o menos importaciones; el DTS no distingue",
   "up_en": "More net customs cash than a year ago: tariff rates, imports or fewer refunds; DTS cannot tell which", "down_en": "Less net customs cash than a year ago: tariff refunds, lower rates or fewer imports; DTS cannot tell which",
   "note_es": "Desde mayo de 2026 CBP devuelve los aranceles anulados por los tribunales. Su línea de pagos también incluye su gasto normal (1 a 3 mil millones al mes): por eso el neto es EST. La línea de ingresos cambió de nombre y contenido el 10-11-2025 (diferencia aproximada del 3 %).",
   "note_en": "Since May 2026 CBP has been paying back tariffs struck down in court. Its payments line also holds ordinary spending (1 to 3 bn a month), so the net is EST. The receipts line changed name and content on 2025-11-10 (about a 3% shift).", "feeds": ["trade", "retail"]},
  # ---- Debt and rates -> 2Y / 10Y
  {"id": "net_issuance", "theme": "rates", "kind": "net", "parts": ["I-R"], "good": "none",
   "es": "Emisión neta de deuda (emisiones − amortizaciones)", "en": "Net debt issuance (issues − redemptions)",
   "up_es": "Más emisión neta que hace un año: más títulos del Tesoro en manos de inversores; no marca por sí sola la dirección del rendimiento", "down_es": "Menos emisión neta: menos oferta de deuda que hace un año",
   "up_en": "More net issuance than a year ago: more Treasuries for investors to hold; it does not set the direction of yields on its own", "down_en": "Less net issuance: less supply than a year ago",
   "note_es": "Diferencia en miles de millones frente al año pasado. Contexto de oferta: crecimiento, inflación y Fed pueden mover la curva en sentido contrario.",
   "note_en": "Difference in USD bn versus last year. Supply context: growth, inflation and the Fed can move the curve the other way.", "feeds": ["two_year", "ten_year"]},
  {"id": "interest", "theme": "rates", "parts": ["TREAS_INTEREST"], "good": "none",
   "es": "Intereses de títulos del Tesoro", "en": "Interest on Treasury securities",
   "up_es": "Más intereses pagados: más ingreso para quien tiene los títulos del Tesoro y mayor partida de gasto público",
   "down_es": "Menos intereses pagados que hace un año",
   "up_en": "More interest paid: more income for holders of Treasuries and a larger budget line", "down_en": "Less interest paid than a year ago",
   "note_es": "Se paga en fechas de cupón (día 15 y fin de mes): el FYTD es la lectura fiable.", "note_en": "Paid on coupon dates (15th and month-end): FYTD is the reliable reading.",
   "feeds": ["ten_year"]},
  # ---- Public spending and fiscal pressure
  {"id": "health", "theme": "fiscal", "parts": ["MEDICARE_PART_A", "MEDICARE_PART_B", "MEDICARE_PART_D", "MEDICAID", "HHS_MISC_WD"], "good": "none",
   "es": "Gasto sanitario HHS (Medicare + Medicaid)", "en": "HHS health spending (Medicare + Medicaid)",
   "up_es": "Más gasto sanitario: más ingreso para hogares y proveedores", "down_es": "Menos gasto sanitario que hace un año",
   "up_en": "More health spending: more income for households and providers", "down_en": "Less health spending than a year ago",
   "note_es": "Medicare A, B y D, Medicaid y HHS varios. El calendario de transferencias a los estados añade ruido mensual.",
   "note_en": "Medicare A, B, D, Medicaid and HHS misc. State-grant timing adds monthly noise.", "feeds": []},
]
THEMES = {
  "labor": {"es": "Empleo y desempleo", "en": "Jobs and unemployment", "feeds_es": "NFP · tasa de paro · solicitudes", "feeds_en": "NFP · unemployment rate · claims"},
  "consumption": {"es": "Consumo y ahorro", "en": "Consumption and saving", "feeds_es": "Ventas minoristas · tasa de ahorro", "feeds_en": "Retail sales · saving rate"},
  "growth": {"es": "Crecimiento y beneficios", "en": "Growth and profits", "feeds_es": "PIB", "feeds_en": "GDP"},
  "trade": {"es": "Sector exterior", "en": "External sector", "feeds_es": "Importaciones · balanza comercial", "feeds_en": "Imports · trade balance"},
  "rates": {"es": "Deuda y tipos", "en": "Debt and rates", "feeds_es": "Rendimientos 2 y 10 años", "feeds_en": "2- and 10-year yields"},
  "fiscal": {"es": "Gasto público", "en": "Public spending", "feeds_es": "Déficit · aportación de activos financieros netos (NFA)", "feeds_en": "Deficit · net financial assets"},
}
# Known one-off events in the comparison base. If the base window overlaps an event, the
# indicator is shown as "distorted" and excluded from the block verdict (never silently scored).
BASE_EVENTS = [
  {"id": "shutdown_2025", "start": "2025-10-01", "end": "2025-11-12",
   "affects": ["fed_salaries", "tsp_in", "tsp_out", "snap", "dol"],
   "es": "Cierre del Gobierno federal (1-oct a 12-nov-2025): nóminas federales, TSP, SNAP y prestaciones alterados en el año base",
   "en": "Federal government shutdown (Oct 1-Nov 12, 2025): federal payroll, TSP, SNAP and benefits disrupted in the base year"},
  {"id": "irs_disaster_postponement_2025", "start": "2025-10-01", "end": "2025-10-31",
   "affects": ["self_employed", "corporate"],
   "es": "Aplazamientos del IRS por desastres (pagos movidos a octubre de 2025) inflan la base",
   "en": "IRS disaster postponements (payments moved into October 2025) inflate the base"},
]
STABLE_PCT = 3.0     # |YoY| below this is "stable"
STABLE_NET_BN = 25.0  # net issuance difference below this (USD bn) is "stable"
MIN_MTD_SESSIONS = 10  # early in the month, payment-date shifts dominate the MTD comparison

def _value(row, part, mode):
    if part.startswith("-"):
        paid = _value(row, part[1:], mode)
        return -paid if finite(paid) else None
    if part == "I-R":
        p = row.get("periods", {}).get(mode, {})
        return p["I"] - p["R"] if finite(p.get("I")) and finite(p.get("R")) else None
    v = row.get("components", {}).get(part)
    return v[{"today": 0, "mtd": 1, "fytd": 2}[mode]] if v else None

def value(row, parts, mode):
    vals = [_value(row, p, mode) for p in parts]
    return sum(vals) if vals and all(finite(v) for v in vals) else None

def unique_sessions(rows):
    """One row per day, in order. An exact copy is dropped; two different rows for one day are both dropped, so the day counts as lost."""
    days = {}
    for r in rows: days.setdefault(r["d"], []).append(r)
    return [days[d][0] for d in sorted(days) if all(r == days[d][0] for r in days[d])]

def missing_sessions(rows, since=None, sessions="federal"):
    """Business days with no DTS row at all, up to the last session. A lost row is not an empty line.
    ``since`` is the first day a comparison needs: a book that starts later has lost those sessions too.
    ``sessions``: the real book declares "reserve_bank", because the DTS is open on the Friday before a Saturday holiday (3 July 2026)."""
    if not rows: return []
    have = {r["d"] for r in rows}; d, end, out = dt.date.fromisoformat(min(filter(None, (rows[0]["d"], since)))), dt.date.fromisoformat(rows[-1]["d"]), []
    while d <= end:
        if business_day(d, sessions) and d.isoformat() not in have: out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out

def official_check(rows, parts, line, mts, sessions="federal"):
    """MTS figure next to our daily cash over the same months. Ours is None if a month is partial or any session of either year is lost."""
    if not line: return None
    start, through = mts["fiscal_year_start"], mts["through"]
    span = lambda shift: [f"{int(k[:4]) - shift}{k[4:]}" for k in (start, through)]
    lost = [d for d in missing_sessions(rows, span(1)[0] + "-01", sessions) if any(lo <= d[:7] <= hi for lo, hi in (span(0), span(1)))]
    def cash(shift):
        lo, hi = span(shift)
        if rows[-1]["d"][:7] <= hi or any(lo <= d[:7] <= hi for d in lost): return None
        vals = [value(r, parts, "today") for r in rows if lo <= r["d"][:7] <= hi]
        return sum(vals) / 1000 if vals and all(finite(v) for v in vals) else None
    cur, old = cash(0), cash(1)
    keys = [start, through] if start != through else [start]
    return {"source": "Monthly Treasury Statement, Table 4", "period_en": month_names(keys, "en").replace(", ", "-"), "period_es": month_names(keys, "es").replace(", ", "-"),
            **line, "sessions_missing": len(lost),
            # Statement minus our cash, USD bn. A gap that moves between years is what separates the two growth rates.
            "gap_bn": round(line["current_bn"] - cur, 2) if finite(cur) else None, "prior_gap_bn": round(line["prior_bn"] - old, 2) if finite(old) else None,
            "daily_cash_change": round(100 * (cur / old - 1), 2) if finite(cur) and finite(old) and old > 0 else None}

def monthly_yoy(rows, parts, net=False, months=13, events=(), gaps=()):
    """Calendar-month totals from daily DTS amounts; change vs the same month a year earlier.
    A month counts only if every DTS session in it reported the item (missing is never zero).
    The current month is partial and flagged as such."""
    totals, complete = {}, {}
    for r in rows:
        k = r["d"][:7]; v = value(r, parts, "today")
        totals[k] = totals.get(k, 0.0) + (v if finite(v) else 0.0)
        complete[k] = complete.get(k, True) and finite(v)
    for d in gaps: complete[d[:7]] = False
    keys = sorted(totals); current = rows[-1]["d"][:7] if rows else None
    out = []
    for k in keys[-months:]:
        prev = f"{int(k[:4]) - 1}{k[4:]}"
        ok = complete.get(k) and complete.get(prev) and prev in totals and k != current
        if not ok: chg = None
        elif net: chg = (totals[k] - totals[prev]) / 1000
        else: chg = 100 * (totals[k] / totals[prev] - 1) if totals[prev] > 0 else None
        hit = any(ev["start"][:7] <= prev <= ev["end"][:7] or ev["start"][:7] <= k <= ev["end"][:7] for ev in events)
        out.append({"month": k, "change": None if chg is None else round(chg, 2), "partial": k == current, "base_event": hit,
                    "current_bn": round(totals[k] / 1000, 3) if ok else None, "prior_bn": round(totals[prev] / 1000, 3) if ok else None})
    return out

MONTHS = {"en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), "es": "ene feb mar abr may jun jul ago sep oct nov dic".split()}

def month_names(keys, lang):
    """['2026-07','2026-08','2026-09'] -> 'Jul, Aug, Sep 2026'. The year is repeated only when it changes."""
    out = []
    for i, k in enumerate(keys):
        last_of_year = i == len(keys) - 1 or keys[i + 1][:4] != k[:4]
        out.append(MONTHS[lang][int(k[5:7]) - 1] + (f" {k[:4]}" if last_of_year else ""))
    return ", ".join(out)

def rolling_year(rows, parts, gaps=()):
    """Last 12 months to the latest session vs the 12 months before. None if a session is lost or lacks the line."""
    end = dt.date.fromisoformat(rows[-1]["d"])
    back = lambda n: dt.date(end.year - n, end.month, min(end.day, 28) if end.month == 2 else end.day).isoformat()
    if rows[0]["d"] > back(2) or any(d > back(2) for d in gaps): return None
    sums = []
    for lo, hi in ((back(1), end.isoformat()), (back(2), back(1))):
        vals = [value(r, parts, "today") for r in rows if lo < r["d"] <= hi]
        if not vals or not all(finite(v) for v in vals): return None
        sums.append(sum(vals))
    return 100 * (sums[0] / sums[1] - 1) if sums[1] > 0 else None

def session_index(rows, i, key, gaps=()):
    """Position of a session in its period. A lost session still occupies its place."""
    k = key(rows[i])
    return sum(key(r) == k for r in rows[: i + 1]) + sum(key(_blank(d)) == k for d in gaps)

def same_session(rows, key_value, key, n, gaps=()):
    """n-th DTS session of a period (fiscal year or month); never a calendar-day substitute. None if that very session is lost."""
    hits = sorted([r for r in rows if key(r) == key_value] + [_blank(d) for d in gaps if key(_blank(d)) == key_value], key=lambda r: r["d"])
    hit = hits[n - 1] if 0 < n <= len(hits) else None
    return hit if hit and "components" in hit else None

def _blank(day):
    return {"d": day, "fy": int(day[:4]) + (int(day[5:7]) >= 10)}

def cpi_yoy(cpi_obs):
    obs = {o["date"]: o["value"] for o in cpi_obs or [] if finite(o.get("value"))}
    if not obs: return None, None
    last = max(obs); d = dt.date.fromisoformat(last); prev = dt.date(d.year - 1, d.month, 1).isoformat()
    return (100 * (obs[last] / obs[prev] - 1), last[:7]) if prev in obs else (None, None)

def classify(spec, change):
    if change is None: return "na"
    stable = STABLE_NET_BN if spec.get("kind") == "net" else STABLE_PCT
    if abs(change) < stable: return "stable"
    direction = "up" if change > 0 else "down"
    if spec["good"] == "none": return "pressure_" + direction
    return "better" if direction == spec["good"] else "worse"

def fmt_change(x, lang="es"):
    """Figure that decided the state, with its window written out. Deflated or netted figures carry EST."""
    f, on = x["fytd"], x.get("judged_on"); real = f["real_change"] is not None
    v = x["trend3"] if on == "trend3" else x["year12"] if on == "year12" else f["real_change"] if real else f["change"]
    if v is None: return "n/d" if lang == "es" else "NO DATA"
    unit = " bn" if x["kind"] == "net" else " %" if lang == "es" else "%"
    window = {"trend3": (" 3 meses: " if lang == "es" else " in ") + month_names(x.get("trend3_months") or [], lang),
              "year12": " 12 meses" if lang == "es" else " over 12 months"}.get(on, "")
    text = f"{v:+.1f}{unit}" + (" real" if real else "") + (" EST" if real or x.get("estimated") else "")
    return (text.replace(".", ",") if lang == "es" else text) + window

def build_pulse(book, cpi_obs=None, now=None, mts=None):
    rows = unique_sessions((book or {}).get("rows", []))
    out = {"schema": "fiscal-pulse-1.0", "asof": (book or {}).get("asof"), "generated_at": iso(now) if now else None,
           "valid_until_utc": (book or {}).get("valid_until_utc"), "unit": "USD_billions",
           "method": "Official DTS MTD/FYTD amounts compared with the same session number of the previous year; reading of direction, not a forecast of the release figure.",
           "themes": THEMES, "indicators": [], "status": "UNAVAILABLE"}
    if not rows: return out
    i = len(rows) - 1; last = rows[i]
    fy_key = lambda r: r["fy"]; mo_key = lambda r: r["d"][:7]
    sessions = (book or {}).get("session_calendar", "federal")
    # First day any comparison needs: the previous fiscal year, and 24 months for the monthly bars.
    base_start = f"{last['fy'] - 2}-10-01"
    gaps = missing_sessions(rows, min(base_start, f"{int(last['d'][:4]) - 2}{last['d'][4:7]}-01"), sessions)
    n_fy = session_index(rows, i, fy_key, gaps); n_mo = session_index(rows, i, mo_key, gaps)
    prior_fy = same_session(rows, last["fy"] - 1, fy_key, n_fy, gaps)
    y, m = int(last["d"][:4]), last["d"][5:7]
    prior_mo = same_session(rows, f"{y-1}-{m}", mo_key, n_mo, gaps)
    inflation, inflation_period = cpi_yoy(cpi_obs)
    out.update(status="OK", sessions_fytd=n_fy, sessions_mtd=n_mo, compare_fytd_date=prior_fy and prior_fy["d"],
               compare_mtd_date=prior_mo and prior_mo["d"], cpi_yoy_pct=inflation, cpi_period=inflation_period)
    out["coverage"] = {"from": rows[0]["d"], "to": last["d"], "sessions": len(rows), "missing": gaps}
    for spec in INDICATORS:
        net = spec.get("kind") == "net"
        def compare_parts(row, prior, parts, mode):
            cur, old = value(row, parts, mode), value(prior, parts, mode) if prior else None
            if not finite(cur) or not finite(old): return cur, old, None
            if net: return cur, old, (cur - old) / 1000
            return cur, old, (100 * (cur / old - 1) if old > 0 else None)
        f_cur, f_old, f_chg = compare_parts(last, prior_fy, spec["parts"], "fytd")
        m_cur, m_old, m_chg = compare_parts(last, prior_mo, spec["parts"], "mtd")
        real = f_chg - inflation if spec.get("real") and finite(f_chg) and finite(inflation) else None
        state = classify(spec, real if real is not None else f_chg)
        base_end = prior_fy and prior_fy["d"]
        events = [ev for ev in BASE_EVENTS if spec["id"] in ev["affects"] and base_end
                  and ev["start"] <= base_end and ev["end"] >= base_start]
        monthly = monthly_yoy(rows, spec["parts"], net, events=[ev for ev in BASE_EVENTS if spec["id"] in ev["affects"]], gaps=gaps)
        clean = [m for m in monthly if m["change"] is not None and not m["partial"] and not m["base_event"]][-3:]
        trend3_months = [m["month"] for m in clean] if len(clean) == 3 else None
        # Three months added together, not the mean of three percentages: one tiny base month cannot decide the reading.
        if len(clean) < 3: trend3 = None
        elif net: trend3 = round(sum(m["change"] for m in clean) / 3, 2)
        else:
            base3 = sum(m["prior_bn"] for m in clean)
            trend3 = round(100 * (sum(m["current_bn"] for m in clean) / base3 - 1), 2) if base3 > 0 else None
        if trend3 is not None and spec.get("real") and finite(inflation): trend3 = round(trend3 - inflation, 2)   # real, like FYTD
        if events and f_chg is not None:
            # The cumulative base is not comparable: judge the indicator on its last 3 comparable months instead.
            state = classify(spec, trend3) if trend3 is not None else "distorted"
        # Quarterly tax lines: any shorter window compares months with and without a due date.
        year12 = rolling_year(rows, spec["parts"], gaps) if spec.get("lumpy") else None
        if year12 is not None:
            year12 = round(year12 - inflation if spec.get("real") and finite(inflation) else year12, 2)
            state = classify(spec, year12)
        # Without two complete years a quarterly line is not classified: one lost due date would change the sign.
        incomplete = bool(spec.get("lumpy")) and year12 is None and f_chg is not None
        if incomplete: state = "incomplete"
        judged = "year12" if year12 is not None or incomplete else "trend3" if events and trend3 is not None else "fytd"
        # Charts: cumulative FYTD path by session, this fiscal year vs the previous one (USD bn).
        cur_path = [value(r, spec["parts"], "fytd") for r in rows if r["fy"] == last["fy"]]
        old_path = [value(r, spec["parts"], "fytd") for r in rows if r["fy"] == last["fy"] - 1]
        to_bn = lambda xs: [round(x / 1000, 3) if finite(x) else None for x in xs]
        basis = {"year12": year12, "trend3": trend3, "fytd": f_chg}[judged]
        gross = {}
        for name in ("gross", "paid_back"):
            if spec.get(name):
                g_cur, g_old, g_chg = compare_parts(last, prior_fy, spec[name], "fytd")
                gross[name] = {"current_bn": None if g_cur is None else round(g_cur / 1000, 3), "prior_bn": None if g_old is None else round(g_old / 1000, 3),
                               "change": None if g_chg is None else round(g_chg, 2)}
        lead = {"year12": (f"Últimos 12 meses frente a los 12 anteriores: ", "Last 12 months versus the 12 before: "),
                "trend3": (f"Acumulado no comparable; 3 meses comparables ({month_names(trend3_months or [], 'es')}): ",
                           f"Cumulative not comparable; 3 comparable months ({month_names(trend3_months or [], 'en')}): "), "fytd": ("", "")}[judged]
        shown = "" if judged == "fytd" or basis is None else f"{basis:+.1f}" + (" bn" if net else "%") + (" real EST" if real is not None else "") + ". "
        lead = (lead[0] + shown.replace(".", ",", 1).replace("%", " %"), lead[1] + shown) if shown else ("", "")
        # A missing basis is not a down reading. A real zero still selects the down copy,
        # and the stable/distorted states below keep that zero on its current sentence.
        if incomplete:
            text = ("VENTANA INCOMPLETA: faltan sesiones del DTS en los dos últimos años; no se clasifica", "INCOMPLETE WINDOW: DTS sessions missing in the last two years; not classified")
        elif basis is None:
            text = ("NO DATA", "NO DATA")
        elif basis > 0:
            text = (spec["up_es"], spec["up_en"])
        else:
            text = (spec["down_es"], spec["down_en"])
        out["indicators"].append({
            "id": spec["id"], "theme": spec["theme"], "es": spec["es"], "en": spec["en"], "kind": "net" if net else "pct",
            "good": spec["good"], "feeds": spec["feeds"], "note_es": spec["note_es"], "note_en": spec["note_en"],
            "fytd": {"current_bn": None if f_cur is None else round(f_cur / 1000, 3), "prior_bn": None if f_old is None else round(f_old / 1000, 3),
                     "change": None if f_chg is None else round(f_chg, 2), "real_change": None if real is None else round(real, 2)},
            "mtd": {"current_bn": None if m_cur is None else round(m_cur / 1000, 3), "prior_bn": None if m_old is None else round(m_old / 1000, 3),
                    # Shown only once the month has enough sessions; before that, payment-date shifts dominate.
                    "change": None if m_chg is None or n_mo < MIN_MTD_SESSIONS else round(m_chg, 2),
                    "sessions": n_mo, "reliable": n_mo >= MIN_MTD_SESSIONS},
            "base_effects": [{"id": ev["id"], "es": ev["es"], "en": ev["en"]} for ev in events],
            "state": state,
            "reading_es": lead[0] + (text[0] if incomplete else "NO DATA" if basis is None else text[0] if state not in ("stable", "distorted") else "Sin cambio relevante frente al año pasado"),
            "reading_en": lead[1] + (text[1] if incomplete else "NO DATA" if basis is None else text[1] if state not in ("stable", "distorted") else "No material change versus last year"),
            "chart": {"current": to_bn(cur_path), "prior": to_bn(old_path)},
            "monthly": monthly, "trend3": trend3, "trend3_months": trend3_months, "year12": year12,
            "judged_on": judged, "official_check": official_check(rows, spec["parts"], (mts or {}).get(spec["id"]), mts, sessions), "estimated": bool(spec.get("estimated")), **gross})
    # Theme verdicts: count indicators better/worse than a year ago (pressure lines are reported, not scored).
    verdicts = {}
    for theme in THEMES:
        items = [x for x in out["indicators"] if x["theme"] == theme]
        better = sum(x["state"] == "better" for x in items); worse = sum(x["state"] == "worse" for x in items)
        pressure = sum(x["state"].startswith("pressure_up") for x in items)
        relief = sum(x["state"] == "pressure_down" for x in items)
        # No usable reading is not a neutral economy. Where some lines are scored, only those can speak for the block.
        scored = [x for x in items if x["good"] != "none"] or items
        if all(x["state"] in ("na", "incomplete", "distorted") for x in scored): verdict = "insufficient"
        elif better + worse == 0: verdict = "pressure" if pressure else "relief" if relief else "neutral"
        elif better > worse: verdict = "stronger"
        elif worse > better: verdict = "weaker"
        else: verdict = "mixed"
        def names(state_set, lang):
            return ", ".join(f"{x[lang]} ({fmt_change(x, lang)})" for x in items if x["state"] in state_set)
        lead_es = {"stronger": "Mejor que hace un año", "weaker": "Peor que hace un año", "mixed": "Señales mixtas",
                   "pressure": "Importe mayor que hace un año", "relief": "Importe menor que hace un año", "neutral": "Sin cambio relevante", "insufficient": "DATOS INSUFICIENTES"}[verdict]
        lead_en = {"stronger": "Better than a year ago", "weaker": "Worse than a year ago", "mixed": "Mixed signals",
                   "pressure": "Higher amount than a year ago", "relief": "Lower amount than a year ago", "neutral": "No material change", "insufficient": "INSUFFICIENT DATA"}[verdict]
        parts_es, parts_en = [], []
        for st, es, en in ((("better",), "a favor", "supporting"), (("worse",), "en contra", "against"),
                           (("pressure_up",), "importe mayor", "higher amount"), (("pressure_down",), "importe menor", "lower amount"),
                           (("stable",), "sin cambio", "unchanged"), (("distorted",), "efecto base (excluido)", "base effect (excluded)"),
                           (("incomplete",), "ventana incompleta (excluido)", "incomplete window (excluded)")):
            if names(st, "es"): parts_es.append(f"{es}: {names(st, 'es')}"); parts_en.append(f"{en}: {names(st, 'en')}")
        verdicts[theme] = {"verdict": verdict, "better": better, "worse": worse, "pressure": pressure, "n": len(items),
                           "summary_es": f"{lead_es}. " + "; ".join(parts_es).capitalize()[:1] + "; ".join(parts_es)[1:] + "." if parts_es else lead_es + ".",
                           "summary_en": f"{lead_en}. " + "; ".join(parts_en)[:1].upper() + "; ".join(parts_en)[1:] + "." if parts_en else lead_en + "."}
    out["verdicts"] = verdicts
    return out

def pulse_contract(pulse, now):
    """Fail closed: an expired cash book blocks the pulse reading."""
    until = parse_time(pulse.get("valid_until_utc") or "")
    if pulse.get("status") == "OK" and (until is None or now >= until):
        pulse["status"] = "EXPIRED"
    return pulse
