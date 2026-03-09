"""
dedup.py — Track previously sent papers so each day's digest is fresh.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path


DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "seen_papers.json"
RETENTION_DAYS = 90


def _load() -> dict[str, str]:
    """Load the seen-papers log. Returns {paper_id: iso_date_string}."""
    if not DATA_FILE.exists():
        return {}
    try:
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {}


def _save(data: dict[str, str]) -> None:
    """Save the seen-papers log."""
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)


def is_seen(paper_id: str) -> bool:
    """Check whether a paper has already been sent."""
    data = _load()
    return paper_id in data


def filter_unseen(paper_ids: list[str]) -> list[str]:
    """Return only the paper IDs that have NOT been sent before."""
    data = _load()
    return [pid for pid in paper_ids if pid not in data]


def mark_seen(paper_ids: list[str]) -> None:
    """Mark a list of paper IDs as sent (today's date)."""
    data = _load()
    today = datetime.now(tz=timezone.utc).isoformat()
    for pid in paper_ids:
        data[pid] = today
    _prune(data)
    _save(data)


def _prune(data: dict[str, str]) -> None:
    """Remove entries older than RETENTION_DAYS."""
    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=RETENTION_DAYS)
    to_remove = []
    for pid, date_str in data.items():
        try:
            dt = datetime.fromisoformat(date_str)
            if dt < cutoff:
                to_remove.append(pid)
        except (ValueError, TypeError):
            to_remove.append(pid)
    for pid in to_remove:
        del data[pid]
