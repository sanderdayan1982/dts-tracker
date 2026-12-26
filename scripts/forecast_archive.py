"""The only door to the forward archive for any scoreboard.

``reviewed.json`` is the closed list of the forecasts written before the archive carried its own verdict:
each one with its fingerprint and the release instant it was checked against. An old forecast that is not on
the list, or whose file has changed, is never scored. Newer ones carry their verdict, which is checked again here.
"""
from __future__ import annotations
import datetime as dt, hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_calendar
from institutional_core import iso, parse_time

# Release days before the 2027 schedule. Checked twice: agency calendars, and the first forecast of the
# following period in this same archive, which only appears once the figure is out.
PUBLISHED = {f"{key}:{period}": day for period, days in {
    "2026-10": {"nfp unemployment": "2026-11-06", "cpi core_cpi": "2026-11-10", "retail production": "2026-11-17", "housing": "2026-11-18", "pce core_pce": "2026-11-25", "trade": "2026-12-08"},
    "2026-11": {"nfp unemployment": "2026-12-04", "cpi core_cpi": "2026-12-10", "retail production": "2026-12-16", "housing": "2026-12-17", "pce core_pce": "2026-12-23"}}.items()
    for keys, day in days.items() for key in keys.split()}

def _files(root):
    return [(p.relative_to(root).as_posix(), p.read_bytes()) for p in sorted(Path(root).glob("*/*.json"))]

def review_legacy(root):
    """Closed list for the snapshots without a verdict. Run by hand, never by the refresh."""
    out = []
    for name, raw in _files(root):
        snapshot = json.loads(raw)
        if "evaluation" in snapshot: continue
        key, period = snapshot["card"]["id"], snapshot["card"]["reference_period"]; event = f"{key}:{period}"
        day = dt.date.fromisoformat(PUBLISHED[event]) if event in PUBLISHED else release_calendar.scheduled_date(key, period)
        at = release_calendar.release_instant(key, day) if day else None
        ok = at is not None and parse_time(snapshot["issued_at"]) < at
        out.append({"file": name, "event_id": event, "issued_at": snapshot["issued_at"], "verified_release_at": at and iso(at), "sha256": hashlib.sha256(raw).hexdigest(),
                    "eligible": ok, "reason": "ISSUED_BEFORE_RELEASE" if ok else "AFTER_RELEASE" if at else "NO_RELEASE_DATE"})
    return out

def extend_review(root):
    """The approved entries stay exactly as they are; only files that are not on the list are reviewed and added.
    A file changed after its approval keeps the old fingerprint, so it stays FILE_CHANGED until someone edits its entry on purpose."""
    listing = Path(root) / "reviewed.json"
    kept = json.loads(listing.read_text())["snapshots"] if listing.exists() else []
    known = {x["file"] for x in kept}; added = [x for x in review_legacy(root) if x["file"] not in known]
    return sorted(kept + added, key=lambda x: x["file"]), added

def audit(root):
    """[(relative path, snapshot, status)] for every forecast, listed ones that are gone included."""
    root = Path(root); listing = root / "reviewed.json"
    if not listing.exists(): raise FileNotFoundError("reviewed.json is required before scoring")
    reviewed = {x["file"]: x for x in json.loads(listing.read_text())["snapshots"]}; out = []
    for name, raw in _files(root):
        snapshot, known = json.loads(raw), reviewed.pop(name, None)
        if known: status = "FILE_CHANGED" if hashlib.sha256(raw).hexdigest() != known["sha256"] else "SCORABLE" if known["eligible"] else "EXCLUDED"
        else: status = _own_verdict(snapshot)
        out.append((name, snapshot, status))
    return out + [(name, None, "FILE_MISSING") for name in reviewed]

def _own_verdict(snapshot):
    verdict, card = snapshot.get("evaluation"), snapshot.get("card") or {}
    if not isinstance(verdict, dict): return "UNREVIEWED"
    if verdict.get("eligible") is not True: return "EXCLUDED"
    issued, limits = parse_time(snapshot.get("issued_at")), [parse_time(snapshot.get("release_at")), parse_time(card.get("guard_at"))]
    if issued is None or None in limits or snapshot.get("event_id") != f"{card.get('id')}:{card.get('reference_period')}": return "UNREVIEWED"
    if issued >= min(limits): return "EXCLUDED"
    return "SCORABLE" if verdict.get("calendar_confirmed") is True else "CALENDAR_PENDING"

def scorable(root):
    """[(relative path, snapshot)] for the main evaluation: issued in time and with a confirmed calendar."""
    return [(name, snapshot) for name, snapshot, status in audit(root) if status == "SCORABLE"]

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1] / "data" / "forecast_archive"
    if "--review" in sys.argv:
        rows, added = extend_review(root)
        for x in added: print("ADDED", x["file"], x["issued_at"], x["verified_release_at"], x["reason"])
        (root / "reviewed.json").write_text(json.dumps({"schema": "forecast-archive-reviewed-1.0", "checked": dt.date.today().isoformat(), "count": len(rows), "eligible": sum(x["eligible"] for x in rows),
            "rule": "Closed list. A forecast written before the archive carried its own verdict is scored only if it is here, unchanged and eligible.", "snapshots": rows}, indent=1) + "\n")
    from collections import Counter
    print(dict(Counter(status for *_, status in audit(root))))
