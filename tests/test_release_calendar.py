import datetime as dt, sys, unittest
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_macro_radar as m, dts_bridge as b, refresh_schedule as rs, release_calendar as c

U = dt.timezone.utc
NOW = dt.datetime(2026, 12, 26, 20, tzinfo=U)
BEA = {"U.S. International Trade in Goods and Services": {"release_dates": ["2026-12-08T13:30:00+00:00", "2027-01-07T13:30:00+00:00", "2027-02-04T13:30:00+00:00"]}}

class CalendarTests(unittest.TestCase):
    def test_nfp_december_2026(self):
        r = c.resolve("nfp", "2026-12", NOW, "2026-12-04")           # FRED still shows the previous release
        self.assertEqual((r["event_id"], r["release_date"], r["release_at"]), ("nfp:2026-12", "2027-01-08", "2027-01-08T13:30:00Z"))
        self.assertEqual(dt.datetime(2027, 1, 8, 13, 30, tzinfo=U).astimezone(ZoneInfo("Africa/Malabo")).hour, 14)
    def test_every_monthly_card_has_twelve_ordered_business_days(self):
        for key in m.SERIES:
            if key == "claims": continue
            days = [dt.date.fromisoformat(d) for d in c.SCHEDULE[key].values()]
            self.assertEqual(len(days), 12, key); self.assertEqual(days, sorted(set(days)), key)
            self.assertTrue(all(c.business_day(d) for d in days), key)
    def test_summer_and_winter_clock(self):
        self.assertEqual(c.resolve("cpi", "2027-06", NOW)["release_at"], "2027-07-14T12:30:00Z")
        self.assertEqual(c.resolve("production", "2026-12", NOW)["release_at"], "2027-01-15T14:15:00Z")
    def test_claims_move_before_a_holiday(self):
        self.assertEqual(c.claims_release("2026-12-26"), dt.date(2026, 12, 31))
        self.assertEqual(c.claims_release("2027-11-20"), dt.date(2027, 11, 24))   # Thanksgiving
    def test_past_date_is_overdue_not_next(self):
        r = c.resolve("nfp", "2026-12", dt.datetime(2027, 1, 11, 12, tzinfo=U), "2026-12-04")
        self.assertEqual(r["release_state"], "OVERDUE")
    def test_without_schedule_a_past_source_date_is_not_used(self):
        r = c.resolve("nfp", "2027-12", dt.datetime(2027, 12, 20, tzinfo=U), "2027-12-03")
        self.assertIsNone(r["release_date"]); self.assertEqual(r["release_state"], "NOT_ANNOUNCED")
        self.assertEqual(c.resolve("nfp", "2027-12", dt.datetime(2027, 12, 20, tzinfo=U), "2028-01-07")["calendar_status"], "SOURCE_DATE")
    def test_rescheduled_by_the_source(self):
        moved = c.resolve("nfp", "2026-12", NOW, "2027-01-13")
        self.assertEqual((moved["release_date"], moved["calendar_status"]), ("2027-01-13", "RESCHEDULED"))
        late = c.resolve("nfp", "2026-12", dt.datetime(2027, 1, 12, tzinfo=U), "2027-02-05")   # that is January's release
        self.assertEqual((late["release_date"], late["release_state"]), ("2027-01-08", "OVERDUE"))
        self.assertEqual(c.resolve("trade", "2026-11", NOW, None, BEA)["calendar_status"], "OFFICIAL_SCHEDULE")
    def test_unknown_bea_layout_is_ignored(self):
        self.assertEqual(c.bea_dates("trade", {"U.S. International Trade in Goods and Services": "soon"}), [])
        self.assertEqual(c.bea_dates("nfp", BEA), [])
    def test_bridge_uses_the_official_nfp_date(self):
        for period, day in c.SCHEDULE["nfp"].items(): self.assertEqual(b.nfp_release(period).isoformat(), day)
        self.assertEqual(b.cutoff_for("nfp", "2026-12"), dt.date(2027, 1, 6))
        self.assertEqual(b.nfp_release("2020-12"), dt.date(2021, 1, 8))
    def test_refresh_passes_follow_the_event(self):
        card = dict(c.resolve("nfp", "2026-12", NOW), id="nfp", series_id="PAYEMS", reference_period="2026-12")
        target = rs.current_targets({"cards": [card]}, {})["nfp:2027-01-08"]
        self.assertEqual(target["release_at"], "2027-01-08T13:30:00Z")
    def test_consensus_attaches_to_the_event(self):
        feed = {"generated_at": "2027-01-04T18:00:00.000Z", "calendar": [{"currency": "USD", "title": "Non-Farm Employment Change", "event_at": "2027-01-08T13:30:00.000Z", "forecast": "60K"}]}
        card = dict(c.resolve("nfp", "2026-12", NOW, "2026-12-04"), id="nfp", reference_period="2026-12", unit="thousand_jobs")
        out = m.radar_news_consensus([card], dt.datetime(2027, 1, 4, 19, tzinfo=U), feed)
        self.assertEqual((out["nfp"]["value"], out["nfp"]["event_id"]), (60, "nfp:2026-12"))

class EstimateTests(unittest.TestCase):
    def card(self, primary):
        return {"id": "nfp", "group": "labor", "last": 100, "primary_estimate": primary, "consensus": {"value": 90},
                "forecast": {"point": 50, "range80": [0, 100], "validation": {"mae": 40}},
                "dts_bridge": {"point": 150, "range80": [120, 180], "validation": {"mae_bridge": 20}}}
    def test_number_and_band_come_from_the_same_model(self):
        card = self.card("DTS_BRIDGE"); m.set_published_estimate(card)
        self.assertEqual(card["published_estimate"]["range80"], [120, 180]); self.assertEqual(card["model_minus_consensus"], 60); self.assertEqual(card["signal"], "STRONGER")
        card = self.card("STATISTICAL"); m.set_published_estimate(card)
        self.assertEqual(card["published_estimate"]["point"], 50); self.assertEqual(card["model_minus_consensus"], -40); self.assertEqual(card["signal"], "WEAKER")

if __name__ == "__main__": unittest.main()
