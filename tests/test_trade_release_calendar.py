import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_macro_radar as m

ROOT = Path(__file__).resolve().parents[1]
NOW = dt.datetime(2026, 12, 22, 12, tzinfo=dt.timezone.utc)
BEA_URL = "https://apps.bea.gov/API/signup/release_dates.json"
TRADE_RELEASE = "U.S. International Trade in Goods and Services"
FRED_NOT_AVAILABLE = """
Trade Balance: Goods and Services, Balance of Payments Basis (BOPGSTB)
Oct 2026: -120,267 | Millions of Dollars
Updated: Dec 8, 2026 7:53 AM CST
Next Release Date: Not Available
"""
BEA_CALENDAR = {
    TRADE_RELEASE: {
        "release_dates": [
            "2026-12-08T13:30:00+00:00",
            "2027-01-07T13:30:00+00:00",
            "2027-02-04T13:30:00+00:00",
        ]
    },
    "file_last_updated": "2026-12-10T11:53:17.821027",
}


def trade_observations():
    cached = json.loads((ROOT / "data/sources/BOPGSTB.json").read_text())
    return cached["observations"]


def trade_csv(observations):
    lines = ["observation_date,BOPGSTB"]
    lines.extend(f"{row['date']},{row['value']}" for row in observations)
    return "\n".join(lines) + "\n"


class TradeReleaseCalendarTests(unittest.TestCase):
    def setUp(self):
        self.observations = trade_observations()
        self.csv = trade_csv(self.observations)
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        (self.data / "sources").mkdir()
        self.cache_path = self.data / "sources" / "BOPGSTB.json"
        self.cache_path.write_text(json.dumps({
            "series_id": "BOPGSTB",
            "status": "OK",
            "retrieved_at": "2026-12-08T13:00:00Z",
            "observations": self.observations,
            "next_release_date": "2026-12-08",
        }))
        self.data_patch = patch.object(m, "DATA", self.data)
        self.data_patch.start()

    def tearDown(self):
        self.data_patch.stop()
        self.tmp.cleanup()

    def load_trade(self, pages):
        def fake_request(url):
            if url not in pages:
                raise AssertionError(f"unexpected official URL: {url}")
            body = pages[url]
            if isinstance(body, Exception):
                raise body
            return body
        with patch.object(m, "request_text", side_effect=fake_request):
            return m.load_series(m.SERIES["trade"], NOW)

    def test_fred_not_available_uses_bea_calendar_and_trade_is_not_stale(self):
        source = self.load_trade({
            "https://fred.stlouisfed.org/graph/fredgraph.csv?id=BOPGSTB&cosd=2010-01-01": self.csv,
            "https://fred.stlouisfed.org/series/BOPGSTB": FRED_NOT_AVAILABLE,
            BEA_URL: json.dumps(BEA_CALENDAR),
        })
        self.assertEqual(source["next_release_date"], "2027-01-07")
        self.assertEqual(source.get("calendar_status"), "BEA_RELEASE_CALENDAR")
        self.assertEqual(source.get("calendar_source"), BEA_URL)
        self.assertTrue(m.release_pending(source, NOW))
        card = m.make_card("trade", m.SERIES["trade"], source, NOW, {})
        self.assertNotEqual(card["status"], "STALE")
        self.assertEqual(card["status"], "RESEARCH_ESTIMATE")
        self.assertIsNotNone(card["forecast"])
        self.assertEqual(card["release_date"], "2027-01-07")
        self.assertIn("RELEASE_PENDING", card["flags"])
        self.assertEqual(card["observed_period"], "2026-10-01")
        self.assertEqual((NOW.date() - dt.date(2026, 10, 1)).days, 82)

    def test_expired_carried_forward_release_is_not_verified_upcoming(self):
        source = self.load_trade({
            "https://fred.stlouisfed.org/graph/fredgraph.csv?id=BOPGSTB&cosd=2010-01-01": self.csv,
            "https://fred.stlouisfed.org/series/BOPGSTB": FRED_NOT_AVAILABLE,
            BEA_URL: RuntimeError("BEA calendar unavailable"),
        })
        self.assertNotEqual(source.get("next_release_date"), "2026-12-08")
        self.assertNotEqual(source.get("calendar_status"), "CARRIED_FORWARD")
        expired = {
            "status": "OK",
            "retrieved_at": "2026-12-22T04:13:14Z",
            "observations": self.observations,
            "next_release_date": "2026-12-08",
            "calendar_status": "CARRIED_FORWARD",
        }
        self.assertFalse(m.release_pending(expired, NOW))
        card = m.make_card("trade", m.SERIES["trade"], expired, NOW, {})
        self.assertEqual(card["status"], "STALE")
        self.assertIsNone(card["forecast"])

    def test_future_carried_forward_release_is_still_pending(self):
        future = {
            "status": "OK",
            "retrieved_at": "2026-12-22T04:13:14Z",
            "observations": self.observations,
            "next_release_date": "2027-01-07",
            "calendar_status": "CARRIED_FORWARD",
        }
        self.assertTrue(m.release_pending(future, NOW))


if __name__ == "__main__":
    unittest.main()
