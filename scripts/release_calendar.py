"""One official release calendar for the radar, the consensus match and the DTS bridge.

An event is a series plus its reference period (``nfp:2026-12``), never a bare date.
Order of evidence for the date of one event:
  1. The agency's own 2027 schedule (table below), keyed by reference period.
  2. A later correction from the BEA release file. FRED's "Next Release Date" has no reference
     period, so on its own it can only raise a doubt (RESCHEDULE_UNVERIFIED).
  3. For weekly claims, the DOL rule: Thursday, or the previous business day on a holiday.
  4. With no schedule for that period, a future date from BEA or FRED.
A date that has already passed is never offered as the next release. If the figure is
still missing the event is OVERDUE; if nobody has announced a date it is NOT_ANNOUNCED.
"""
from __future__ import annotations
import datetime as dt
from zoneinfo import ZoneInfo
from institutional_core import business_day, iso, parse_time

NY = ZoneInfo("America/New_York")
BEA_URL = "https://apps.bea.gov/API/signup/release_dates.json"
# Official release clock (New York). BLS, BEA, Census and DOL: 08:30. Fed G.17: 09:15.
RELEASE_TIME_ET = {"production": (9, 15)}
DEFAULT_TIME_ET = (8, 30)

def _year(first_period, dates):
    """Consecutive reference months, starting at first_period, for ISO release dates."""
    y, m = int(first_period[:4]), int(first_period[5:7]); out = {}
    for d in dates.split():
        out[f"{y:04d}-{m:02d}"] = d; m += 1
        if m > 12: y, m = y + 1, 1
    return out

# Checked on 2026-12-26. BLS dates: BLS 2027 schedule, cross-checked in two independent calendars.
# Census, BEA and Federal Reserve dates: read on each agency's own page.
_EMPLOYMENT = _year("2026-12", "2027-01-08 2027-02-05 2027-03-05 2027-04-02 2027-05-07 2027-06-04 2027-07-02 2027-08-06 2027-09-03 2027-10-08 2027-11-05 2027-12-03")
_CPI = _year("2026-12", "2027-01-13 2027-02-11 2027-03-10 2027-04-13 2027-05-12 2027-06-10 2027-07-14 2027-08-11 2027-09-14 2027-10-14 2027-11-10 2027-12-10")
_RETAIL = _year("2026-12", "2027-01-15 2027-02-17 2027-03-16 2027-04-16 2027-05-14 2027-06-16 2027-07-16 2027-08-16 2027-09-16 2027-10-15 2027-11-16 2027-12-15")
_HOUSING = _year("2026-12", "2027-01-20 2027-02-18 2027-03-17 2027-04-20 2027-05-18 2027-06-17 2027-07-20 2027-08-17 2027-09-21 2027-10-19 2027-11-17 2027-12-16")
_G17 = _year("2026-12", "2027-01-15 2027-02-17 2027-03-15 2027-04-15 2027-05-17 2027-06-16 2027-07-16 2027-08-17 2027-09-16 2027-10-18 2027-11-17 2027-12-16")
_PCE = _year("2026-12", "2027-01-28 2027-02-25 2027-03-31 2027-04-29 2027-05-27 2027-06-25 2027-07-29 2027-08-25 2027-09-30 2027-10-28 2027-11-24 2027-12-22")
_TRADE = _year("2026-11", "2027-01-07 2027-02-04 2027-03-09 2027-04-06 2027-05-05 2027-06-09 2027-07-07 2027-08-05 2027-09-08 2027-10-06 2027-11-04 2027-12-07")

SCHEDULE = {"nfp": _EMPLOYMENT, "unemployment": _EMPLOYMENT, "cpi": _CPI, "core_cpi": _CPI, "retail": _RETAIL,
            "housing": _HOUSING, "production": _G17, "pce": _PCE, "core_pce": _PCE, "trade": _TRADE}
SOURCES = {"nfp": ("BLS", "https://www.bls.gov/schedule/2027/home.htm"), "unemployment": ("BLS", "https://www.bls.gov/schedule/2027/home.htm"),
           "cpi": ("BLS", "https://www.bls.gov/schedule/2027/home.htm"), "core_cpi": ("BLS", "https://www.bls.gov/schedule/2027/home.htm"),
           "claims": ("DOL", "https://www.dol.gov/ui/data.pdf"),
           "retail": ("Census", "https://www.census.gov/economic-indicators/calendar-listview.html"),
           "housing": ("Census", "https://www.census.gov/economic-indicators/calendar-listview.html"),
           "production": ("Federal Reserve", "https://www.federalreserve.gov/releases/g17/release_dates.htm"),
           "pce": ("BEA", "https://www.bea.gov/news/schedule"), "core_pce": ("BEA", "https://www.bea.gov/news/schedule"),
           "trade": ("BEA / Census", "https://www.bea.gov/news/schedule")}
BEA_RELEASE = {"trade": "U.S. International Trade in Goods and Services", "pce": "Personal Income and Outlays", "core_pce": "Personal Income and Outlays"}
# Two consecutive monthly releases are never this close. Being near is necessary, not sufficient.
SAME_EVENT_DAYS = 20
SAME_EVENT_DAYS_WEEKLY = 3

def next_period(period):
    y, m = int(period[:4]), int(period[5:7])
    return f"{y + (m == 12):04d}-{m % 12 + 1:02d}"

def claims_release(week_ending):
    """Thursday after the Saturday that closes the week; the previous business day on a federal holiday."""
    day = dt.date.fromisoformat(week_ending) + dt.timedelta(days=5)
    while not business_day(day): day -= dt.timedelta(days=1)
    return day

def scheduled_date(card_id, period):
    if not period: return None
    if card_id == "claims": return claims_release(period)
    raw = SCHEDULE.get(card_id, {}).get(period)
    return dt.date.fromisoformat(raw) if raw else None

def release_instant(card_id, day):
    h, m = RELEASE_TIME_ET.get(card_id, DEFAULT_TIME_ET)
    return dt.datetime(day.year, day.month, day.day, h, m, tzinfo=NY).astimezone(dt.timezone.utc)

def bea_dates(card_id, document):
    """New York dates of one BEA release. An unknown layout gives an empty list, never a guess."""
    entry = (document or {}).get(BEA_RELEASE.get(card_id, "")) if isinstance(document, dict) else None
    raw = entry.get("release_dates") if isinstance(entry, dict) else entry
    out = set()
    for text in raw if isinstance(raw, list) else []:
        at = parse_time(text)
        if at: out.add(at.astimezone(NY).date())
    return sorted(out)

def agency_date(card_id, period, listed):
    """Date of this event in the agency's own list, past days included; None if the list does not settle it.

    Only two answers count: the scheduled date is listed, or it is gone, one single near date took its
    place and the next event is still listed on its own day.
    """
    table = scheduled_date(card_id, period)
    if not table or table in listed: return table if listed else None
    following = scheduled_date(card_id, next_period(period)) if card_id != "claims" else None
    near = [d for d in listed if abs((d - table).days) <= SAME_EVENT_DAYS and (not following or d < following)]
    return near[0] if following in listed and len(near) == 1 else None

def resolve(card_id, period, now, fred_date=None, bea=None, conflict=None):
    """Identity, date, instant and state of the next release of one card.

    Date in force: the agency's list if it settles the event, else the last date that list ever gave
    (``conflict["agency_date"]``), else the yearly table. So a confirmed change outlives its source.
    Any other announced date is only a doubt (RESCHEDULE_UNVERIFIED): while the date in force is ahead it
    stays on screen, the other is ``alternative_date`` and ``guard_at`` is the earlier of the two.
    ``conflict`` is what is remembered of this event. A doubt is settled only when the source that raised
    it, or the agency's list, gives the date in force. A date the agency had confirmed and that has
    already passed closes the forecast for good (``closed_at``): a later list may still correct the day shown.
    """
    today = now.astimezone(NY).date()
    agency, url = SOURCES.get(card_id, (None, None))
    memory = conflict or {}
    try: fred = dt.date.fromisoformat(fred_date) if fred_date else None
    except ValueError: fred = None
    table, listed = scheduled_date(card_id, period), bea_dates(card_id, bea)
    spoken = agency_date(card_id, period, listed)
    known = dt.date.fromisoformat(memory["agency_date"]) if memory.get("agency_date") else None
    base = spoken or known or table
    moved = bool(table) and base != table
    closed = parse_time(memory.get("closed_at"))
    if known and known != table and known != base and now >= release_instant(card_id, known):
        closed = min(filter(None, (closed, release_instant(card_id, known))))
    announced = [(d, "BEA") for d in listed if d >= today] + ([(fred, "FRED")] if fred and fred >= today else [])
    day, status, source = base, "WEEKLY_RULE" if card_id == "claims" else "OFFICIAL_SCHEDULE", agency
    replaced = alternative = None; seen_in = None
    if moved: status, source, replaced = "RESCHEDULED", "BEA", table
    if base and not any(d == base for d, _ in announced):
        passed = now >= release_instant(card_id, base)
        near = SAME_EVENT_DAYS_WEEKLY if card_id == "claims" else SAME_EVENT_DAYS
        following = None if card_id == "claims" else scheduled_date(card_id, next_period(period))
        for other, name in announced:
            # After a change confirmed by the agency, the old date in another source is only late news.
            if moved and (passed or other == table): continue
            # From the next event's day on, a date belongs to the next event. Without that day in the table, only a near date counts.
            if following and other >= following: continue
            if abs((other - base).days) > near and not (passed and following): continue
            if passed: day, status, source, replaced = other, "RESCHEDULE_UNVERIFIED", name, base
            else: status, alternative, seen_in = "RESCHEDULE_UNVERIFIED", other, name
            break
    elif not base and announced:
        day, source = announced[0]; status = "SOURCE_DATE"
    if day is None:
        return {"event_id": f"{card_id}:{period}" if period else None, "release_date": None, "release_at": None, "guard_at": None,
                "calendar_status": "NOT_ANNOUNCED", "calendar_source": None, "calendar_url": url, "release_state": "NOT_ANNOUNCED",
                "replaced_date": None, "alternative_date": None, "alternative_source": None, "conflict": None, "agency_date": None, "closed_at": None}
    at = release_instant(card_id, day)
    # Once the date in force has passed, an unconfirmed later date changes the day shown, not the limit.
    guard = min([at] + [release_instant(card_id, d) for d in (base, alternative) if d])
    stored = memory if memory.get("state") == "OPEN" else None
    outcome = "OPEN" if alternative or status == "RESCHEDULE_UNVERIFIED" else None
    if stored and not outcome and base and now < release_instant(card_id, base) and (base == spoken or (stored["source"] == "FRED" and base == fred)):
        outcome = "SETTLED_OFFICIAL_DATE_CONFIRMED"
    elif stored:
        # Still open: the earliest instant ever announced keeps closing the forecast.
        outcome, status = "OPEN", "RESCHEDULE_UNVERIFIED"
        guard = min(guard, parse_time(stored["guard_at"]))
        if not alternative and day == base: alternative, seen_in = dt.date.fromisoformat(stored["other_dates"][0]), stored["source"]
    if closed: guard = min(guard, closed)
    state = "SCHEDULED" if now < at else "RELEASE_DAY" if day == today else "OVERDUE"
    return {"event_id": f"{card_id}:{period}", "release_date": day.isoformat(), "release_at": iso(at), "guard_at": iso(guard),
            "calendar_status": status, "calendar_source": source, "calendar_url": url, "release_state": state,
            "replaced_date": replaced and replaced.isoformat(), "alternative_date": alternative and alternative.isoformat(), "alternative_source": seen_in,
            "conflict": outcome, "agency_date": base.isoformat() if moved or (known and base) else None, "closed_at": closed and iso(closed)}

def remember_conflict(conflicts, event, now):
    """Store what must outlive its source: open doubts and dates changed by the agency. True only when something changed."""
    key, outcome = event.get("event_id"), event.get("conflict"); old = conflicts.get(key) or {}
    if not (outcome or old or event.get("agency_date")): return False
    record = dict(old)
    record["official_date"] = old.get("official_date") or event["replaced_date"] or event["release_date"]
    for name in ("agency_date", "closed_at"):
        if event.get(name): record[name] = event[name]
    if outcome == "OPEN":
        other = event["alternative_date"] or event["release_date"]
        record.update(state="OPEN", other_dates=sorted(set(old.get("other_dates", [])) | {other}) if old.get("state") == "OPEN" else [other],
                      source=event["alternative_source"] or old.get("source") or event["calendar_source"], guard_at=event["guard_at"])
    elif outcome: record.update(state=outcome, settled_at=iso(now))
    else: record.setdefault("state", "AGENCY_DATE")
    if record == old: return False
    record.setdefault("first_seen", iso(now))
    step = {k: record.get(k) for k in ("state", "agency_date", "other_dates", "guard_at", "closed_at") if record.get(k)}
    record["history"] = old.get("history", []) + [dict(step, seen=iso(now))]
    conflicts[key] = record; return True

def evaluation_gate(event, issued_at, retrieved_at):
    """(eligible, reason): may this forecast ever be scored? Only if it was surely issued before its own release."""
    guard, retrieved = parse_time(event.get("guard_at")), parse_time(retrieved_at)
    if guard is None: return False, "NO_RELEASE_DATE"
    if issued_at >= guard: return False, "AFTER_RELEASE"
    if event.get("calendar_status") not in ("OFFICIAL_SCHEDULE", "WEEKLY_RULE", "RESCHEDULED") and not event.get("alternative_date"):
        return False, "DATE_NOT_VERIFIED"
    if retrieved is None or retrieved > issued_at: return False, "SOURCE_TIME_UNKNOWN"
    return True, "ISSUED_BEFORE_RELEASE"
