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
        moved = c.resolve("trade", "2026-11", NOW, None, {"U.S. International Trade in Goods and Services": {"release_dates": ["2027-01-12T13:30:00+00:00", "2027-02-04T13:30:00+00:00"]}})
        self.assertEqual((moved["release_date"], moved["calendar_status"], moved["replaced_date"]), ("2027-01-12", "RESCHEDULED", "2027-01-07"))
    def test_a_near_date_without_period_is_only_a_doubt(self):
        doubt = c.resolve("nfp", "2026-12", NOW, "2027-01-06")
        self.assertEqual((doubt["release_date"], doubt["calendar_status"], doubt["alternative_date"]), ("2027-01-08", "RESCHEDULE_UNVERIFIED", "2027-01-06"))
        self.assertEqual(doubt["guard_at"], "2027-01-06T13:30:00Z")
        after = c.resolve("nfp", "2026-12", dt.datetime(2027, 1, 11, 12, tzinfo=U), "2027-01-15")
        self.assertEqual((after["release_date"], after["calendar_status"], after["replaced_date"]), ("2027-01-15", "RESCHEDULE_UNVERIFIED", "2027-01-08"))
        # BEA list without the next event on its day: the list itself is in doubt.
        odd = c.resolve("trade", "2026-11", NOW, None, {"U.S. International Trade in Goods and Services": {"release_dates": ["2027-01-12T13:30:00+00:00"]}})
        self.assertEqual(odd["calendar_status"], "RESCHEDULE_UNVERIFIED")
    def test_end_of_the_table_does_not_borrow_the_next_event(self):
        r = c.resolve("nfp", "2027-11", dt.datetime(2027, 12, 3, 13, 35, tzinfo=U), "2028-01-07")
        self.assertEqual((r["release_date"], r["release_state"], r["replaced_date"]), ("2027-12-03", "RELEASE_DAY", None))
    def test_late_date_is_checked_against_the_next_event(self):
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

class ArchiveTests(unittest.TestCase):
    def card(self, now, fred=None, period="2026-12"):
        return dict(c.resolve("nfp", period, now, fred), id="nfp", status="RESEARCH_ESTIMATE", reference_period=period, source_retrieved_at="2026-12-26T00:00:00Z")
    def test_nothing_issued_after_the_release_enters(self):
        before, at = dt.datetime(2027, 1, 8, 13, 29, tzinfo=U), dt.datetime(2027, 1, 8, 13, 30, tzinfo=U)
        good = m.archive_snapshot(self.card(before), before)
        self.assertEqual((good["evaluation"]["eligible"], good["event_id"], len(good["model_version"])), (True, "nfp:2026-12", 16))
        for now in (at, at + dt.timedelta(seconds=40), at + dt.timedelta(days=3)): self.assertIsNone(m.archive_snapshot(self.card(now), now))
        # The run started before the release but finished after it: the clock that counts is the writing one.
        self.assertIsNone(m.archive_snapshot(self.card(before), at))
    def test_unsure_dates_close_at_the_earliest_limit(self):
        now = dt.datetime(2027, 1, 11, 12, tzinfo=U)
        self.assertIsNone(m.archive_snapshot(self.card(now, "2027-01-15"), now))      # the official day has passed
        self.assertEqual(m.archive_snapshot(self.card(NOW, "2027-01-06"), dt.datetime(2027, 1, 5, tzinfo=U))["evaluation"]["eligible"], True)
        self.assertIsNone(m.archive_snapshot(self.card(NOW, "2027-01-06"), dt.datetime(2027, 1, 7, tzinfo=U)))
        self.assertEqual(m.archive_snapshot(dict(self.card(NOW), source_retrieved_at=None), NOW)["evaluation"]["reason"], "SOURCE_TIME_UNKNOWN")

class ConflictMemoryTests(unittest.TestCase):
    """Astra's stress test: a source once said 6 January for the 8 January payrolls."""
    AT = staticmethod(lambda d, h=14: dt.datetime(2027, 1, d, h, tzinfo=U))
    def run_day(self, now, fred, store, bea=None, key="nfp", period="2026-12"):
        e = c.resolve(key, period, now, fred, bea, store.get(f"{key}:{period}")); changed = c.remember_conflict(store, e, now)
        return e, changed, c.evaluation_gate(e, now, "2027-01-02T00:00:00Z")
    def test_a_closed_forecast_does_not_reopen_the_next_day(self):
        store = {}
        e, changed, gate = self.run_day(self.AT(5), "2027-01-06", store); self.assertEqual((changed, gate[0]), (True, True))
        self.assertFalse(self.run_day(self.AT(5, 20), "2027-01-06", store)[1])          # nothing new: the file is not rewritten
        self.assertEqual(self.run_day(self.AT(6), "2027-01-06", store)[2], (False, "AFTER_RELEASE"))
        for fred in ("2027-01-06", None, "2027-02-05"):
            e, _, gate = self.run_day(self.AT(7), fred, store)
            self.assertEqual((gate, e["calendar_status"], e["guard_at"], e["release_date"]), ((False, "AFTER_RELEASE"), "RESCHEDULE_UNVERIFIED", "2027-01-06T13:30:00Z", "2027-01-08"), fred)
        self.assertEqual(store["nfp:2026-12"]["state"], "OPEN")
    def test_only_the_same_source_or_the_agency_settles_it(self):
        store = {}; self.run_day(self.AT(5), "2027-01-06", store)
        e, changed, gate = self.run_day(self.AT(7), "2027-01-08", store)
        self.assertEqual((changed, gate[0], e["calendar_status"], store["nfp:2026-12"]["state"]), (True, True, "OFFICIAL_SCHEDULE", "SETTLED_OFFICIAL_DATE_CONFIRMED"))
        self.assertEqual(store["nfp:2026-12"]["other_dates"], ["2027-01-06"])              # the history stays
        store = {}; name = "U.S. International Trade in Goods and Services"
        self.run_day(self.AT(4), "2027-01-06", store, None, "trade", "2026-11"); self.assertEqual(store["trade:2026-11"]["state"], "OPEN")
        self.run_day(self.AT(5), None, store, {name: {"release_dates": ["2027-01-07T13:30:00+00:00", "2027-02-04T13:30:00+00:00"]}}, "trade", "2026-11")
        self.assertEqual(store["trade:2026-11"]["state"], "SETTLED_OFFICIAL_DATE_CONFIRMED")
    def test_two_doubts_keep_the_earliest_limit(self):
        store = {}; self.run_day(self.AT(4), "2027-01-07", store); self.run_day(self.AT(4, 20), "2027-01-12", store)
        self.assertEqual((store["nfp:2026-12"]["guard_at"], store["nfp:2026-12"]["other_dates"]), ("2027-01-07T13:30:00Z", ["2027-01-07", "2027-01-12"]))
        self.assertEqual(self.run_day(self.AT(8, 10), "2027-01-12", store)[2][1], "AFTER_RELEASE")

class AgencyDateTests(unittest.TestCase):
    """The trade release of 7 January is moved by BEA. The change must outlive the list that announced it."""
    N = "U.S. International Trade in Goods and Services"
    def run_day(self, day, dates, store, fred=None, hour=14):
        now = dt.datetime(2027, 1, day, hour, tzinfo=U)
        bea = {self.N: {"release_dates": [f"{d}T13:30:00+00:00" for d in dates]}} if dates else None
        e = c.resolve("trade", "2026-11", now, fred, bea, store.get("trade:2026-11")); c.remember_conflict(store, e, now)
        return e["release_date"], e["guard_at"][:10], c.evaluation_gate(e, now, "2027-01-02T00:00:00Z")[0]
    def test_earlier_date_stays_closed_without_the_source(self):
        store = {}
        self.assertEqual(self.run_day(4, ["2027-01-05", "2027-02-04"], store), ("2027-01-05", "2027-01-05", True))
        self.assertFalse(self.run_day(5, ["2027-01-05", "2027-02-04"], store)[2])
        for dates, fred in ((None, None), ([], "2027-01-07"), (["2027-02-04"], None), (["2027-01-05", "2027-02-04"], "2027-01-12"), (["2027-01-07", "2027-02-04"], None)):
            self.assertEqual(self.run_day(6, dates, store, fred)[1:], ("2027-01-05", False), (dates, fred))
        self.assertEqual(len(store["trade:2026-11"]["history"]) >= 1, True)
    def test_a_passed_day_in_the_list_still_counts_without_memory(self):
        self.assertEqual(self.run_day(6, ["2027-01-05", "2027-02-04"], {}), ("2027-01-05", "2027-01-05", False))
    def test_later_date_and_a_second_change_before_the_day(self):
        store = {}; self.run_day(4, ["2027-01-12", "2027-02-04"], store)
        self.assertEqual(self.run_day(8, None, store), ("2027-01-12", "2027-01-12", True))
        self.assertEqual(self.run_day(9, ["2027-01-14", "2027-02-04"], store), ("2027-01-14", "2027-01-14", True))
        self.assertEqual(self.run_day(13, None, store), ("2027-01-14", "2027-01-14", True))
        self.assertEqual([x["agency_date"] for x in store["trade:2026-11"]["history"]], ["2027-01-12", "2027-01-14"])
        store = {}; self.run_day(4, ["2027-01-12", "2027-02-04"], store)                     # moved and put back in time
        self.assertEqual(self.run_day(5, ["2027-01-07", "2027-02-04"], store), ("2027-01-07", "2027-01-07", True))
        self.assertEqual(self.run_day(6, None, store), ("2027-01-07", "2027-01-07", True))
    def test_an_unconfirmed_later_date_does_not_reopen_the_card(self):
        self.assertEqual(self.run_day(9, None, {}, "2027-01-17"), ("2027-01-17", "2027-01-07", False))
    def test_random_calendars_never_leak(self):
        import random
        rnd = random.Random(7)
        for _ in range(300):
            truth, store, out = 7, {}, None
            for step in range(4, 60):
                now = dt.datetime(2027, 1, 1, 2, tzinfo=U) + dt.timedelta(hours=8 * step)
                if out is None and now >= dt.datetime(2027, 1, truth, 13, 30, tzinfo=U): out = truth
                fresh = out is None and rnd.random() < .1
                if fresh:
                    new = rnd.randint(4, 20); fresh = new > now.day + 1 and c.business_day(dt.date(2027, 1, new)); truth = new if fresh else truth
                dates = [f"2027-01-{truth:02d}", "2027-02-04"] if fresh or rnd.random() < .5 else None
                fred = rnd.choice([None, "2027-01-07", f"2027-01-{rnd.randint(1, 31):02d}"])
                bea = {self.N: {"release_dates": [f"{d}T13:30:00+00:00" for d in dates]}} if dates else None
                e = c.resolve("trade", "2026-11", now, fred, bea, store.get("trade:2026-11")); c.remember_conflict(store, e, now)
                if out: self.assertGreaterEqual(now, c.parse_time(e["guard_at"]))

class ScoreboardDoorTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1] / "data" / "forecast_archive"
    def test_the_closed_list_matches_an_independent_review(self):
        import forecast_archive, json
        doc = json.loads((self.ROOT / "reviewed.json").read_text())
        self.assertEqual(doc["snapshots"], forecast_archive.review_legacy(self.ROOT))
        self.assertEqual((doc["count"], doc["eligible"]), (len(doc["snapshots"]), len(doc["snapshots"]) - 12))
        self.assertLessEqual({s for *_, s in forecast_archive.audit(self.ROOT)}, {"SCORABLE", "EXCLUDED", "CALENDAR_PENDING"})
    def test_excluded_and_ineligible_snapshots_never_come_out(self):
        import forecast_archive, json, tempfile
        real = forecast_archive.scorable(Path(__file__).resolve().parents[1] / "data" / "forecast_archive")
        names = {n for n, _ in real}; self.assertNotIn("2026-12-04/nfp-2026-11.json", names); self.assertIn("2026-12-03/nfp-2026-11.json", names)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / "2027-01-07").mkdir(); card = {"id": "nfp", "reference_period": "2026-12", "guard_at": "2027-01-08T13:30:00Z"}
            for name, ok in (("a", True), ("b", False)): (root / "2027-01-07" / f"{name}.json").write_text(json.dumps({"issued_at": "2027-01-07T00:00:00Z", "event_id": "nfp:2026-12", "release_at": "2027-01-08T13:30:00Z", "card": card, "evaluation": {"eligible": ok, "calendar_confirmed": True}}))
            base = json.loads((root / "2027-01-07" / "a.json").read_text())
            for name, change in (("doubt", {"evaluation": {"eligible": True, "calendar_confirmed": False}}), ("late", {"issued_at": "2027-01-08T14:00:00Z"}), ("other", {"event_id": "cpi:2026-12"})): (root / "2027-01-07" / f"{name}.json").write_text(json.dumps({**base, **change}))
            (root / "2027-01-07" / "old.json").write_text(json.dumps({"issued_at": "2026-12-25T12:00:00Z", "release_at": "2026-12-04T13:30:00Z"}))
            with self.assertRaises(FileNotFoundError): forecast_archive.scorable(root)
            (root / "reviewed.json").write_text(json.dumps({"snapshots": [{"file": "2027-01-07/gone.json", "sha256": "x", "eligible": True}]}))
            self.assertEqual([n for n, _ in forecast_archive.scorable(root)], ["2027-01-07/a.json"])
            self.assertEqual({n[11:-5]: s for n, _, s in forecast_archive.audit(root)}, {"a": "SCORABLE", "b": "EXCLUDED", "doubt": "CALENDAR_PENDING", "late": "EXCLUDED", "other": "UNREVIEWED", "old": "UNREVIEWED", "gone": "FILE_MISSING"})
            (root / "reviewed.json").write_text(json.dumps({"snapshots": [{"file": "2027-01-07/old.json", "sha256": "x", "eligible": True}]}))
            self.assertIn("FILE_CHANGED", [s for *_, s in forecast_archive.audit(root)])

    def test_a_new_review_only_adds_and_never_approves_a_change(self):
        import forecast_archive as fa, json, tempfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / "2026-12-03").mkdir(); (root / "2026-12-28").mkdir()
            old = {"issued_at": "2026-12-03T10:00:00Z", "card": {"id": "nfp", "reference_period": "2026-11", "forecast": {"point": 50}}}
            path = root / "2026-12-03" / "nfp-2026-11.json"; path.write_text(json.dumps(old)); lost = root / "2026-12-03" / "cpi-2026-11.json"
            lost.write_text(json.dumps(dict(old, card={"id": "cpi", "reference_period": "2026-11"})))
            save = lambda: (root / "reviewed.json").write_text(json.dumps({"snapshots": fa.extend_review(root)[0]}))
            save(); first = json.loads((root / "reviewed.json").read_text())["snapshots"]
            old["card"]["forecast"]["point"] = 999; path.write_text(json.dumps(old)); lost.unlink()
            (root / "2026-12-28" / "nfp-2026-12.json").write_text(json.dumps({"issued_at": "2026-12-28T10:00:00Z", "card": {"id": "nfp", "reference_period": "2026-12"}}))
            self.assertEqual([x["file"] for x in fa.extend_review(root)[1]], ["2026-12-28/nfp-2026-12.json"])
            save(); self.assertEqual(json.loads((root / "reviewed.json").read_text())["snapshots"][:2], first)
            self.assertEqual({n: s for n, _, s in fa.audit(root)}, {"2026-12-03/nfp-2026-11.json": "FILE_CHANGED", "2026-12-03/cpi-2026-11.json": "FILE_MISSING", "2026-12-28/nfp-2026-12.json": "SCORABLE"})

class CardClockTests(unittest.TestCase):
    def test_one_release_does_not_shorten_the_others(self):
        until = dt.datetime(2027, 1, 9, tzinfo=U); f = {"point": 1}
        cards = [dict(c.resolve("nfp", "2026-12", NOW), forecast=f, consensus={"release_at": "2027-01-08T13:30:00Z"}), dict(c.resolve("cpi", "2026-12", NOW), forecast=f), {"forecast": None}]
        m.set_card_clocks(cards, until)
        self.assertEqual([x["forecast_valid_until"] for x in cards], ["2027-01-08T13:30:00Z", "2027-01-09T00:00:00Z", None])

class ConsensusClockTests(unittest.TestCase):
    NOW = dt.datetime(2027, 1, 7, 12, tzinfo=U)
    def check(self, release_at, now=None, fred=None):
        entry = {"nfp": {"value": 60, "reference_period": "2026-12", "unit": "thousand_jobs", "source": "x", "captured_at": "2027-01-05T12:00:00Z", "release_at": release_at}}
        return m.verified_consensus(entry, "nfp", "2026-12", "thousand_jobs", now or self.NOW, c.resolve("nfp", "2026-12", NOW, fred))
    def test_official_hour_rules(self):
        self.assertEqual(self.check("2027-01-08T13:30:00Z")["value"], 60)
        late = self.check("2027-01-08T15:00:00Z")
        self.assertEqual((late["release_at"], late["source_release_at"]), ("2027-01-08T13:30:00Z", "2027-01-08T15:00:00Z"))
        self.assertIsNone(self.check("2027-01-08T15:00:00Z", dt.datetime(2027, 1, 8, 14, tzinfo=U)))
        self.assertIsNone(self.check("2027-01-11T13:30:00Z"))                      # another day: blocked
        self.assertIsNone(self.check("2027-01-08T13:30:00Z", fred="2027-01-06"))   # it may already be out
        entry = {"nfp": {"value": 60, "reference_period": "2028-06", "unit": "thousand_jobs", "source": "x", "captured_at": "2027-01-05T12:00:00Z", "release_at": "2027-01-08T13:30:00Z"}}
        self.assertFalse(m.verified_consensus(entry, "nfp", "2028-06", "thousand_jobs", self.NOW, c.resolve("nfp", "2028-06", NOW))["calendar_verified"])

if __name__ == "__main__": unittest.main()
