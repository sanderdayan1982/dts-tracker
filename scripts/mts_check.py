"""Official cross-check for two daily-cash readings: Monthly Treasury Statement, Table 4.

The MTS publishes customs refunds and individual income-tax refunds as their own lines, fiscal
year to date against the previous year. It arrives once a month and never replaces the daily
figure: it is shown beside it so the reader sees how far the cash measure is from the accounts.
"""
from __future__ import annotations
import datetime as dt

URL = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/mts/mts_table_4"
       "?fields=record_date,classification_desc,current_fytd_net_rcpt_amt,prior_fytd_net_rcpt_amt,current_fytd_refund_amt,prior_fytd_refund_amt"
       "&filter=classification_desc:in:(Customs%20Duties,Total%20--%20Individual%20Income%20Taxes)&sort=-record_date&page%5Bsize%5D=8")
# indicator id -> (MTS line, amount)
LINES = {"customs": ("Customs Duties", "net_rcpt"), "refunds": ("Total -- Individual Income Taxes", "refund")}

def parse(document):
    """{'through','fiscal_year_start','customs':{...},'refunds':{...}} of the latest month, or {} if the layout is not the known one."""
    rows = (document or {}).get("data") or []
    dates = sorted(r.get("record_date", "") for r in rows)
    if not dates: return {}
    last = dates[-1]; day = dt.date.fromisoformat(last)
    out = {"through": last[:7], "fiscal_year_start": f"{day.year - (day.month < 10)}-10"}
    for key, (line, kind) in LINES.items():
        hits = [r for r in rows if r.get("record_date") == last and r.get("classification_desc") == line]
        if len(hits) != 1: continue
        try: cur, old = (float(hits[0][f"{when}_fytd_{kind}_amt"]) / 1e9 for when in ("current", "prior"))
        except (KeyError, TypeError, ValueError): continue
        if old > 0: out[key] = {"current_bn": round(cur, 3), "prior_bn": round(old, 3), "change": round(100 * (cur / old - 1), 2)}
    return out
