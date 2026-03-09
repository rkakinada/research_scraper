# 📚 Research Scraper

A daily digest tool that discovers trending research papers at the intersection of **digital signal processing (DSP)**, **machine learning (ML)**, and **medicine**, generates 3-sentence summaries, and sends them to your phone as push notifications via [ntfy.sh](https://ntfy.sh).

## Features

- 🔬 **Multi-source discovery** — Queries both arXiv and PubMed
- 🤖 **AI-powered summaries** — Uses Google Gemini to generate concise 3-sentence summaries
- 📱 **Free push notifications** — Sends to your phone via ntfy.sh (no account needed)
- 👥 **Easy sharing** — Anyone can subscribe to the same topic to receive the digest
- 🔄 **Deduplication** — Tracks previously sent papers so you never see the same one twice
- ⏰ **Automated scheduling** — Runs every morning at 6 AM via macOS launchd

## Quick Start

### 1. Install dependencies

```bash
cd /Users/ramkakinada/Documents/repos/research_scraper
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 2. Set up phone notifications

1. Install the **ntfy app** on your phone:
   - [iOS App Store](https://apps.apple.com/us/app/ntfy/id1625396347)
   - [Google Play Store](https://play.google.com/store/apps/details?id=io.heckel.ntfy)
2. Open the app and **subscribe** to a topic — e.g., `ram-research-digest-2026`
3. Share the topic name with anyone else who wants to receive the digest

### 3. Configure

```bash
cp .env.example .env
# Edit .env with:
#   GEMINI_API_KEY  — Get from https://aistudio.google.com/apikey
#   NTFY_TOPIC      — The same topic you subscribed to in the app
#   PUBMED_EMAIL    — Any email (required by NCBI for PubMed access)
```

### 4. Run

```bash
# Dry run — see papers in console, no notification sent
python -m src.main --dry-run

# Save digest locally but don't send notification
python -m src.main --no-notify

# Full run — fetch, summarize, and notify
python -m src.main
```

### 5. Schedule (optional)

To run automatically at 6 AM every morning:

```bash
cp com.ramkakinada.research-scraper.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.ramkakinada.research-scraper.plist
```

To unload:

```bash
launchctl unload ~/Library/LaunchAgents/com.ramkakinada.research-scraper.plist
```

## Project Structure

```
research_scraper/
├── pyproject.toml          # Project metadata & dependencies
├── .env.example            # Template for config
├── src/
│   ├── main.py             # CLI entry point & orchestrator
│   ├── fetcher.py          # Paper discovery (arXiv + PubMed)
│   ├── summarizer.py       # Gemini-powered summary generation
│   ├── dedup.py            # Track previously sent papers
│   └── deliver.py          # Push notifications via ntfy.sh
├── data/
│   └── seen_papers.json    # Auto-generated: previously sent paper IDs
└── com.ramkakinada.research-scraper.plist  # macOS launchd schedule
```
