"""
deliver.py — Send the daily digest via ntfy.sh push notifications and save a local copy.

ntfy.sh is a free, open-source push notification service.
No API key, no signup — just install the ntfy app and subscribe to a topic.
"""

from __future__ import annotations

import os
import urllib.request
import urllib.error
from pathlib import Path
from dataclasses import dataclass
from datetime import datetime


DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Default ntfy server (can be overridden for self-hosted instances)
NTFY_SERVER = "https://ntfy.sh"


@dataclass
class DigestEntry:
    """A single paper entry in the digest."""
    title: str
    authors: str
    summary: str
    url: str
    category: str = ""
    score: str = ""


def _format_notification(entries: list[DigestEntry]) -> str:
    """Format entries into a push-notification-friendly string."""
    lines = []
    for i, entry in enumerate(entries, 1):
        if entry.category:
            lines.append(f"[{entry.category}]")
        lines.append(f"{i}. {entry.title}")
        lines.append(f"   {entry.summary}")
        lines.append(f"   {entry.url}")
        lines.append("")
    return "\n".join(lines).strip()


def _format_markdown(entries: list[DigestEntry]) -> str:
    """Format entries into a markdown file for local archival."""
    lines = [
        f"# 📚 Research Digest — {datetime.now().strftime('%B %d, %Y')}",
        "",
        "Trending papers at the intersection of DSP, ML, and medicine.",
        "",
    ]
    for i, entry in enumerate(entries, 1):
        cat_label = f" [{entry.category}]" if entry.category else ""
        lines.append(f"## {i}. {entry.title}{cat_label}")
        lines.append(f"**Authors:** {entry.authors}")
        lines.append("")
        lines.append(entry.summary)
        lines.append("")
        lines.append(f"🔗 [Read paper]({entry.url})")
        lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines)


def save_local(entries: list[DigestEntry]) -> Path:
    """Save digest as a local markdown file."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / "latest_digest.md"
    path.write_text(_format_markdown(entries), encoding="utf-8")
    return path


def send_notification(entries: list[DigestEntry]) -> None:
    """
    Send the digest via ntfy.sh push notification.

    Uses a simple HTTP POST — no SDK or API key needed.
    Anyone subscribed to the same topic in the ntfy app will receive it.
    """
    topic = os.environ.get("NTFY_TOPIC", "")
    server = os.environ.get("NTFY_SERVER", NTFY_SERVER)

    if not topic:
        raise ValueError(
            "NTFY_TOPIC is not set. Add it to your .env file. "
            "Example: NTFY_TOPIC=ram-research-digest-2026"
        )

    body = _format_notification(entries)
    url = f"{server}/{topic}"

    req = urllib.request.Request(
        url,
        data=body.encode("utf-8"),
        method="POST",
        headers={
            "Title": f"Research Digest - {datetime.now().strftime('%b %d')}",
            "Priority": "default",
            "Tags": "books,microscope",
        },
    )

    try:
        with urllib.request.urlopen(req) as response:
            if response.status == 200:
                print(f"  📱 Notification sent to topic '{topic}'")
            else:
                print(f"  [warn] ntfy returned status {response.status}")
    except urllib.error.URLError as e:
        print(f"  [error] Failed to send notification: {e}")
        raise


def deliver(entries: list[DigestEntry], *, send: bool = True) -> None:
    """
    Deliver the digest: save locally and optionally send push notification.

    Args:
        entries: List of DigestEntry objects.
        send: If False, only save locally (no notification).
    """
    path = save_local(entries)
    print(f"💾 Digest saved to {path}")

    if send:
        print("📱 Sending push notification...")
        send_notification(entries)
        print("✅ Notification delivered!")
    else:
        print("📵 Notification skipped (--no-notify mode)")
