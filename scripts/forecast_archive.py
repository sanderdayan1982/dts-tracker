"""The only door to the forward archive for any scoreboard: exclusions and eligibility are applied here."""
from __future__ import annotations
import json
from pathlib import Path

def scorable(root):
    """[(relative path, snapshot)] that may be scored. Without the exclusions file nothing is returned."""
    root = Path(root); listing = root / "exclusions.json"
    if not listing.exists(): raise FileNotFoundError("exclusions.json is required before scoring")
    doc = json.loads(listing.read_text()); excluded = {x["file"] for x in doc["excluded"]}; out = []
    for path in sorted(root.glob("*/*.json")):
        name = path.relative_to(root).as_posix()
        if name in excluded: continue
        snapshot = json.loads(path.read_text()); verdict = snapshot.get("evaluation")
        # Snapshots older than the review carry no verdict: they were checked one by one, only up to that day.
        if verdict["eligible"] if verdict else snapshot["issued_at"][:10] <= doc["checked"]: out.append((name, snapshot))
    return out
