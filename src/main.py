"""
main.py — CLI entry point and orchestrator for the daily research digest.

Usage:
    python -m src.main              # Full run: fetch, summarize, send notification
    python -m src.main --dry-run    # Print to console, no notification
    python -m src.main --no-notify  # Save locally, no notification
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from src.fetcher import fetch_papers, Paper
from src.summarizer import summarize_batch
from src.dedup import filter_unseen, mark_seen
from src.deliver import DigestEntry, deliver


# Category display order (Cross-Cutting last as the bonus)
CATEGORY_ORDER = [
    "Biomedical Signal Processing",
    "ML in Biomedicine",
    "Biomedical Sensor Fusion",
    "Sensor Hardware & Technology",
    "Cross-Cutting",
]

# Short labels for display
CATEGORY_LABELS = {
    "Biomedical Signal Processing": "🧠 Signal Processing",
    "ML in Biomedicine": "🤖 ML in Biomedicine",
    "Biomedical Sensor Fusion": "🔀 Sensor Fusion",
    "Sensor Hardware & Technology": "🔧 Sensor Hardware",
    "Cross-Cutting": "🌐 Cross-Cutting",
}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Daily DSP/ML/Medicine research paper digest",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the digest to console without sending notifications or saving",
    )
    parser.add_argument(
        "--no-notify",
        action="store_true",
        help="Save the digest locally but don't send push notification",
    )
    return parser


def _select_top_papers(
    categorized: dict[str, list[Paper]],
) -> list[tuple[str, Paper]]:
    """
    Select the best unseen paper from each category.
    Returns list of (category_name, Paper) tuples.
    Ensures no paper is selected twice across categories.
    """
    # Get all candidate paper IDs across all categories
    all_ids: set[str] = set()
    for papers in categorized.values():
        for p in papers:
            all_ids.add(p.paper_id)

    # Filter unseen globally
    unseen_ids = set(filter_unseen(list(all_ids)))

    selected: list[tuple[str, Paper]] = []
    used_ids: set[str] = set()

    for cat_name in CATEGORY_ORDER:
        papers = categorized.get(cat_name, [])
        for paper in papers:
            if paper.paper_id in unseen_ids and paper.paper_id not in used_ids:
                selected.append((cat_name, paper))
                used_ids.add(paper.paper_id)
                break  # Take the top-scoring unseen paper for this category

    return selected


def _print_digest(entries: list[DigestEntry]) -> None:
    """Pretty-print the digest to the console."""
    print("\n" + "=" * 60)
    print("📚  DAILY RESEARCH DIGEST")
    print("=" * 60)
    for i, entry in enumerate(entries, 1):
        print(f"\n{'─' * 60}")
        print(f"  [{entry.category}]")
        print(f"  {i}. {entry.title}")
        print(f"     Authors: {entry.authors}")
        print(f"     Score: {entry.score}")
        print(f"     {entry.summary}")
        print(f"     🔗 {entry.url}")
    print(f"\n{'─' * 60}\n")


def run(dry_run: bool = False, no_notify: bool = False) -> None:
    """Main orchestration logic."""
    # Load environment variables
    env_path = Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(dotenv_path=env_path)

    pubmed_email = os.environ.get("PUBMED_EMAIL", "research-scraper@example.com")

    # Step 1: Fetch and score papers by category
    print("\n🔬 Step 1: Fetching and scoring papers by category...")
    categorized = fetch_papers(pubmed_email)

    # Step 2: Select best unseen paper per category
    print("\n🔍 Step 2: Selecting top paper per category...")
    selections = _select_top_papers(categorized)

    if not selections:
        print("❌ No new papers today across any category.")
        sys.exit(0)

    print(f"  Selected {len(selections)} papers:")
    for cat, paper in selections:
        label = CATEGORY_LABELS.get(cat, cat)
        print(f"    {label}: {paper.title[:60]}... (score: {paper.score:.3f})")

    # Step 3: Generate summaries
    top_papers = [paper for _, paper in selections]
    print(f"\n🤖 Step 3: Generating summaries for {len(top_papers)} papers...")
    abstracts = [p.abstract for p in top_papers]
    summaries = summarize_batch(abstracts)

    # Step 4: Build digest entries with category labels
    entries = [
        DigestEntry(
            title=paper.title,
            authors=", ".join(paper.authors),
            summary=summary,
            url=paper.url,
            category=CATEGORY_LABELS.get(cat, cat),
            score=f"{paper.score:.2f}",
        )
        for (cat, paper), summary in zip(selections, summaries)
    ]

    # Step 5: Deliver
    if dry_run:
        print("\n🏃 Dry run mode — printing to console only")
        _print_digest(entries)
    else:
        print(f"\n📬 Step 4: Delivering digest...")
        deliver(entries, send=not no_notify)

    # Step 6: Mark papers as seen (skip in dry-run)
    if not dry_run:
        mark_seen([p.paper_id for p in top_papers])
        print("📝 Marked papers as seen")

    print("\n🎉 Done!")


def main():
    parser = _build_parser()
    args = parser.parse_args()
    run(dry_run=args.dry_run, no_notify=args.no_notify)


if __name__ == "__main__":
    main()

