import datetime as dt, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_dts_nowcast import automatic_ahe, organize_tax_refunds, match_canonical
from fiscal_pulse import build_pulse, month_names
from institutional_core import business_day
from treasury_book import build_book

NOW = dt.datetime(2026, 12, 26, tzinfo=dt.timezone.utc)
CPI = [{"date": "2025-11-01", "value": 100.0}, {"date": "2026-11-01", "value": 103.0}]

def book(amount, start="2024-10-01", end="2026-12-23"):
    """amount(component, day) -> USD millions of that session."""
    rows, cum, d = [], {}, dt.date.fromisoformat(start)
    names = ("WITHHELD_FICA", "INDIV_REFUNDS_EFT", "INDIV_REFUNDS_CHECKS", "CUSTOMS_DUTIES", "CBP_WD", "CORP_INCOME", "TSP_DEP")
    while d <= dt.date.fromisoformat(end):
        if business_day(d):
            fy, comp = d.year + (d.month >= 10), {}
            for n in names:
                v = amount(n, d)
                for k in ((n, fy), (n, d.strftime("%Y-%m"))): cum[k] = cum.get(k, 0) + v
                comp[n] = [v, cum[n, d.strftime("%Y-%m")], cum[n, fy]]
            rows.append({"d": d.isoformat(), "fy": fy, "components": comp, "periods": {k: {"I": 10.0, "R": 5.0} for k in ("today", "mtd", "fytd")}})
        d += dt.timedelta(days=1)
    return {"rows": rows, "asof": end, "valid_until_utc": "2026-12-29T21:45:00Z"}

def item(pulse, key): return next(x for x in pulse["indicators"] if x["id"] == key)

class Lote1Pulse(unittest.TestCase):
    def test_refunds_count_eft_and_checks(self):
        late = lambda n, d: {"INDIV_REFUNDS_EFT": 90, "INDIV_REFUNDS_CHECKS": 10}.get(n, 100) if d >= dt.date(2026, 10, 1) else {"INDIV_REFUNDS_EFT": 50, "INDIV_REFUNDS_CHECKS": 50}.get(n, 100)
        self.assertAlmostEqual(item(build_pulse(book(late), CPI, NOW), "refunds")["fytd"]["change"], 0.0)   # only the channel moved
    def test_customs_are_net_and_estimated_with_gross_visible(self):
        f = lambda n, d: (30 if d >= dt.date(2026, 5, 1) else 0) if n == "CBP_WD" else 100
        x = item(build_pulse(book(f), CPI, NOW), "customs")
        self.assertAlmostEqual(x["fytd"]["change"], -30.0, places=1); self.assertTrue(x["estimated"])
        self.assertAlmostEqual(x["gross"]["change"], 0.0, places=1); self.assertGreater(x["paid_back"]["current_bn"], 0)
        self.assertIn("EST", build_pulse(book(f), CPI, NOW)["verdicts"]["trade"]["summary_en"])
    def test_missing_payback_line_gives_no_data(self):
        bk = book(lambda n, d: 100); bk["rows"][-1]["components"].pop("CBP_WD")
        self.assertIsNone(item(build_pulse(bk, CPI, NOW), "customs")["fytd"]["change"])
    def test_quarterly_tax_uses_twelve_months(self):
        # Same yearly amount; one 2025 due date was paid late, in October 2025.
        def f(n, d):
            if n != "CORP_INCOME": return 100
            due = dt.date(d.year, d.month, 15)
            while not business_day(due): due += dt.timedelta(days=1)
            if d == dt.date(2025, 9, 15): return 0
            if d == dt.date(2025, 10, 15): return 5000
            return 5000 if d == due and d.month in (4, 6, 9, 12) else 1
        x = item(build_pulse(book(f), [], NOW), "corporate")
        self.assertEqual(x["judged_on"], "year12"); self.assertLess(abs(x["year12"]), 3); self.assertEqual(x["state"], "stable")
        self.assertLess(x["fytd"]["change"], -20)     # the cumulative reading would have said the opposite
    def test_months_are_named_in_both_languages(self):
        s = build_pulse(book(lambda n, d: 100), CPI, NOW)["verdicts"]["consumption"]
        self.assertIn("Jul, Aug, Sep 2026", s["summary_en"]); self.assertNotIn("meses", s["summary_en"]); self.assertIn("jul, ago, sep 2026", s["summary_es"])
        self.assertEqual(month_names(["2025-12", "2026-01"], "en"), "Dec 2025, Jan 2026")
    def test_one_tiny_month_cannot_decide(self):
        f = lambda n, d: 1 if n == "TSP_DEP" and (d.year, d.month) == (2025, 7) else 100
        self.assertLess(item(build_pulse(book(f), CPI, NOW), "tsp_in")["trend3"], 60)
    def test_no_automatic_yield_direction(self):
        for x in build_pulse(book(lambda n, d: 100), CPI, NOW)["indicators"]:
            self.assertNotRegex(x["reading_en"] + x["note_en"], "pressure on yields|fiscal pressure")
    def test_table_v_reaches_the_book(self):
        day = "2026-12-23"
        rows = [{"record_date": day, "tax_refund_type": "Taxes - Individual Tax Refunds (Checks)", "tax_refund_today_amt": "5", "tax_refund_mtd_amt": "50", "tax_refund_fytd_amt": "500"}]
        r = build_book({day: {}}, {}, {}, {}, {"asof": day}, None, organize_tax_refunds(rows))["rows"][0]
        self.assertEqual(r["components"]["INDIV_REFUNDS_CHECKS"], [5, 50, 500])
        self.assertEqual(build_book({day: {}}, {}, {}, {}, {"asof": day})["rows"][0]["components"]["INDIV_REFUNDS_CHECKS"], [None, None, None])
        self.assertEqual(match_canonical("Withdrawals", "DHS - Customs & Border Protection (CBP)"), ["CBP_WD"])
    def test_hourly_earnings_are_automatic(self):
        src = {"observations": [{"date": "2025-11-01", "value": 37.0}, {"date": "2026-11-01", "value": 38.1}]}
        yoy, vintage, released = automatic_ahe(src)
        self.assertAlmostEqual(yoy, 2.97, places=2); self.assertEqual((vintage, released), ("2026-11", "2026-12-04"))
        self.assertIsNone(automatic_ahe({"observations": []}))

class CoverageAndOfficialCheck(unittest.TestCase):
    CORP = staticmethod(lambda n, d: 1000.0 if n == "CORP_INCOME" and d.month in (4, 6, 9, 12) and d.day == 15 else 10.0)
    def test_a_lost_session_blocks_the_twelve_month_reading(self):
        b = book(self.CORP); p = build_pulse(b, CPI, NOW)
        self.assertEqual(p["coverage"]["missing"], []); self.assertEqual(item(p, "corporate")["judged_on"], "year12")
        b["rows"] = [r for r in b["rows"] if r["d"] != "2026-09-15"]
        p = build_pulse(b, CPI, NOW); x = item(p, "corporate")
        self.assertEqual((p["coverage"]["missing"], x["state"], x["year12"]), (["2026-09-15"], "incomplete", None))
        self.assertIn("INCOMPLETE WINDOW", x["reading_en"]); self.assertEqual(p["verdicts"]["growth"]["better"] + p["verdicts"]["growth"]["worse"], 0)
        self.assertIsNone(next(m for m in x["monthly"] if m["month"] == "2026-09")["change"])
        # Both growth lines unusable: that is missing information, not a neutral economy.
        self.assertEqual(p["verdicts"]["growth"]["verdict"], "insufficient"); self.assertTrue(p["verdicts"]["growth"]["summary_en"].startswith("INSUFFICIENT DATA"))
    def test_a_lost_session_does_not_shift_the_year_or_fake_the_official_check(self):
        amount = lambda n, d: 10.0 + (d - dt.date(2024, 10, 1)).days % 7
        mts = {"through": "2026-11", "fiscal_year_start": "2026-10", "refunds": {"current_bn": 1.0, "prior_bn": 1.0, "change": 0.0}}
        whole = item(build_pulse(book(amount), CPI, NOW, mts), "refunds"); self.assertEqual(whole["official_check"]["sessions_missing"], 0)
        for day in ("2026-10-28", "2025-11-25"):
            b = book(amount); b["rows"] = [r for r in b["rows"] if r["d"] != day]; p = build_pulse(b, CPI, NOW, mts); x = item(p, "refunds")
            self.assertEqual((x["official_check"]["daily_cash_change"], x["official_check"]["sessions_missing"]), (None, 1), day)
            self.assertEqual((x["fytd"]["change"], p["compare_fytd_date"]), (whole["fytd"]["change"], "2025-12-23"), day)
        b = book(amount); b["rows"] = [r for r in b["rows"] if r["d"] != "2025-12-23"]      # the very session to compare with
        self.assertIsNone(item(build_pulse(b, CPI, NOW, mts), "refunds")["fytd"]["change"])
    def test_a_book_that_starts_late_or_repeats_a_day_shows_no_false_figure(self):
        amount = lambda n, d: 10.0 + (d - dt.date(2024, 10, 1)).days % 7
        mts = {"through": "2026-11", "fiscal_year_start": "2026-10", "refunds": {"current_bn": 1.0, "prior_bn": 1.0, "change": 0.0}}
        whole = build_pulse(book(amount), CPI, NOW, mts); good = item(whole, "refunds"); self.assertIsNotNone(good["official_check"]["daily_cash_change"])
        b = book(amount); b["rows"] = [r for r in b["rows"] if r["d"] >= "2025-10-02"]; p = build_pulse(b, CPI, NOW, mts); x = item(p, "refunds")
        self.assertEqual((x["official_check"]["daily_cash_change"], x["official_check"]["sessions_missing"]), (None, 1))
        self.assertEqual((x["fytd"]["change"], p["compare_fytd_date"]), (good["fytd"]["change"], whole["compare_fytd_date"]))
        b = book(amount); b["rows"].append(dict(next(r for r in b["rows"] if r["d"] == "2026-10-28")))          # exact copy, out of order
        self.assertEqual(item(build_pulse(b, CPI, NOW, mts), "refunds"), good)
        b["rows"][-1] = dict(b["rows"][-1], components={}); p = build_pulse(b, CPI, NOW, mts)                     # two versions of one day: none is trusted
        self.assertEqual((p["coverage"]["missing"], item(p, "refunds")["official_check"]["daily_cash_change"]), (["2026-10-28"], None))
    def test_the_friday_before_a_saturday_holiday_is_a_session(self):
        from fiscal_pulse import missing_sessions
        self.assertEqual(missing_sessions([{"d": "2026-07-02"}, {"d": "2026-07-06"}], None, "reserve_bank"), ["2026-07-03"])
        import json
        real = json.loads((Path(__file__).resolve().parents[1] / "data" / "treasury_book.json").read_text()); rows = real["rows"]
        if real.get("session_calendar") and any(r["d"] == "2026-07-03" for r in rows):
            real["rows"] = [r for r in rows if r["d"] != "2026-07-03"]
            self.assertIn("2026-07-03", build_pulse(real, None, NOW)["coverage"]["missing"])
    def test_non_withheld_is_not_only_the_self_employed(self):
        from fiscal_pulse import INDICATORS
        x = next(i for i in INDICATORS if i["id"] == "self_employed")
        self.assertEqual(x["en"], "Non-withheld individual income taxes"); self.assertIn("capital gains", x["up_en"])
    def test_official_monthly_check(self):
        import mts_check
        row = lambda line, **k: dict({"record_date": "2026-11-30", "classification_desc": line}, **k)
        doc = {"data": [row("Customs Duties", current_fytd_net_rcpt_amt="39120452732.52", prior_fytd_net_rcpt_amt="62109453101.52"),
                        row("Total -- Individual Income Taxes", current_fytd_refund_amt="31887794078.25", prior_fytd_refund_amt="30181406895.80"),
                        dict(row("Customs Duties", current_fytd_net_rcpt_amt="1", prior_fytd_net_rcpt_amt="1"), record_date="2026-10-31")]}
        mts = mts_check.parse(doc)
        self.assertEqual((mts["through"], mts["fiscal_year_start"], mts["customs"]["change"], mts["refunds"]["change"]), ("2026-11", "2026-10", -37.01, 5.65))
        self.assertEqual(mts_check.parse({"data": []}), {}); self.assertEqual(mts_check.parse({"data": [row("Customs Duties", current_fytd_net_rcpt_amt="null", prior_fytd_net_rcpt_amt="2")]}).get("customs"), None)
        x = item(build_pulse(book(lambda n, d: 20.0 if n == "INDIV_REFUNDS_EFT" and d.isoformat() >= "2026-10-01" else 10.0), CPI, NOW, mts), "refunds")["official_check"]
        self.assertEqual(x["period_en"], "Oct-Nov 2026"); self.assertGreater(x["daily_cash_change"], 40)
        self.assertIsNone(item(build_pulse(book(lambda n, d: 10.0), CPI, NOW), "refunds")["official_check"])

if __name__ == "__main__": unittest.main()
