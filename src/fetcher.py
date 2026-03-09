"""
fetcher.py — Discover trending papers across 5 biomedical research categories.

Categories:
  1. Biomedical Signal Processing (EEG, ECG, EMG, biosignals)
  2. ML/DL in Biomedicine (deep learning, neural networks, clinical AI)
  3. Biomedical Sensor Fusion (multi-modal, data fusion, sensor integration)
  4. Biomedical Sensor Hardware (new sensors, chips, wearable devices, ASIC)
  5. Cross-cutting (papers that span multiple categories above)

Queries arXiv and PubMed, scores by relevance + recency + quality,
and selects the best paper from each category.
"""

from __future__ import annotations

import arxiv
from Bio import Entrez
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, field
import xml.etree.ElementTree as ET
import math
import re


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Paper:
    """Represents a single research paper."""
    paper_id: str
    title: str
    authors: list[str]
    abstract: str
    url: str
    published: datetime
    source: str  # "arxiv" or "pubmed"
    score: float = 0.0
    categories_matched: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Topic categories with keywords (searched in title + abstract)
# ---------------------------------------------------------------------------

CATEGORIES = {
    "Biomedical Signal Processing": {
        "arxiv_queries": [
            'abs:"biomedical signal processing"',
            '(abs:"EEG" OR abs:"ECG" OR abs:"EMG" OR abs:"ECoG" OR abs:"fNIRS" OR abs:"PPG") AND (abs:"signal processing" OR abs:"filtering" OR abs:"spectral analysis" OR abs:"wavelet")',
            '(abs:"biosignal" OR abs:"electrophysiology") AND (abs:"signal processing" OR abs:"feature extraction" OR abs:"artifact removal")',
        ],
        "pubmed_queries": [
            '"biomedical signal processing"[Title/Abstract]',
            '("EEG"[Title/Abstract] OR "ECG"[Title/Abstract] OR "EMG"[Title/Abstract]) AND ("signal processing"[Title/Abstract] OR "filtering"[Title/Abstract] OR "wavelet"[Title/Abstract])',
        ],
        "keywords": [
            "signal processing", "EEG", "ECG", "EMG", "ECoG", "fNIRS", "PPG",
            "biosignal", "electrophysiology", "filtering", "spectral analysis",
            "wavelet", "time-frequency", "artifact removal", "feature extraction",
            "biomedical signal",
        ],
    },
    "ML in Biomedicine": {
        "arxiv_queries": [
            '(abs:"deep learning" OR abs:"machine learning" OR abs:"neural network") AND (abs:"clinical" OR abs:"biomedical" OR abs:"medical" OR abs:"diagnosis" OR abs:"patient")',
            '(abs:"convolutional neural network" OR abs:"transformer" OR abs:"recurrent neural network") AND (abs:"medical" OR abs:"health" OR abs:"disease" OR abs:"classification")',
        ],
        "pubmed_queries": [
            '("deep learning"[Title/Abstract] OR "machine learning"[Title/Abstract]) AND ("clinical"[Title/Abstract] OR "biomedical"[Title/Abstract] OR "diagnosis"[Title/Abstract])',
            '("neural network"[Title/Abstract] OR "transformer"[Title/Abstract]) AND ("medical"[Title/Abstract] OR "health"[Title/Abstract])',
        ],
        "keywords": [
            "deep learning", "machine learning", "neural network", "convolutional",
            "transformer", "recurrent", "classification", "detection", "prediction",
            "diagnosis", "clinical", "biomedical", "medical", "patient", "disease",
            "health", "CNN", "RNN", "LSTM", "attention mechanism",
        ],
    },
    "Biomedical Sensor Fusion": {
        "arxiv_queries": [
            '(abs:"sensor fusion" OR abs:"data fusion" OR abs:"multi-modal") AND (abs:"biomedical" OR abs:"medical" OR abs:"health" OR abs:"clinical" OR abs:"wearable")',
            '(abs:"multimodal" OR abs:"multi-sensor" OR abs:"sensor integration") AND (abs:"physiological" OR abs:"biomedical" OR abs:"patient monitoring")',
        ],
        "pubmed_queries": [
            '("sensor fusion"[Title/Abstract] OR "data fusion"[Title/Abstract] OR "multi-modal"[Title/Abstract]) AND ("biomedical"[Title/Abstract] OR "clinical"[Title/Abstract] OR "wearable"[Title/Abstract])',
            '("multimodal"[Title/Abstract] OR "multi-sensor"[Title/Abstract]) AND ("physiological"[Title/Abstract] OR "patient"[Title/Abstract])',
        ],
        "keywords": [
            "sensor fusion", "data fusion", "multi-modal", "multimodal",
            "multi-sensor", "sensor integration", "information fusion",
            "hybrid", "combined", "fusion framework", "cross-modal",
            "wearable", "physiological", "patient monitoring",
        ],
    },
    "Sensor Hardware & Technology": {
        "arxiv_queries": [
            '(abs:"biomedical sensor" OR abs:"biosensor" OR abs:"wearable sensor") AND (abs:"hardware" OR abs:"chip" OR abs:"ASIC" OR abs:"FPGA" OR abs:"circuit" OR abs:"analog front-end")',
            '(abs:"implantable" OR abs:"wearable device" OR abs:"point-of-care") AND (abs:"sensor" OR abs:"electrode" OR abs:"transducer")',
            '(abs:"lab-on-chip" OR abs:"microfluidic" OR abs:"MEMS") AND (abs:"biomedical" OR abs:"medical" OR abs:"health")',
        ],
        "pubmed_queries": [
            '("biomedical sensor"[Title/Abstract] OR "biosensor"[Title/Abstract] OR "wearable sensor"[Title/Abstract]) AND ("novel"[Title/Abstract] OR "new"[Title/Abstract] OR "design"[Title/Abstract])',
            '("implantable"[Title/Abstract] OR "point-of-care"[Title/Abstract]) AND ("sensor"[Title/Abstract] OR "device"[Title/Abstract])',
        ],
        "keywords": [
            "biomedical sensor", "biosensor", "wearable sensor", "hardware",
            "chip", "ASIC", "FPGA", "circuit", "analog front-end", "AFE",
            "implantable", "electrode", "transducer", "point-of-care",
            "lab-on-chip", "microfluidic", "MEMS", "wearable device",
            "low-power", "energy harvesting", "wireless sensor",
        ],
    },
}

# Minimum publication year — skip anything older
MIN_YEAR = 2020


# ---------------------------------------------------------------------------
# Scoring functions
# ---------------------------------------------------------------------------

def _relevance_score(paper: Paper, keywords: list[str]) -> float:
    """
    Score 0–1 based on how many category keywords appear in title + abstract.
    Title matches count double.
    """
    text_lower = paper.abstract.lower()
    title_lower = paper.title.lower()
    max_possible = len(keywords) * 2  # max if all keywords in both title+abstract

    score = 0
    for kw in keywords:
        kw_lower = kw.lower()
        if kw_lower in title_lower:
            score += 2  # Title match counts double
        elif kw_lower in text_lower:
            score += 1

    return min(score / max(max_possible * 0.3, 1), 1.0)  # Normalize — hitting 30% of keywords = perfect score


def _recency_score(paper: Paper) -> float:
    """
    Score 0–1 based on how recent the paper is.
    Papers from today = 1.0, papers from 30+ days ago = ~0.1.
    Uses exponential decay.
    """
    now = datetime.now(tz=timezone.utc)
    age_days = max((now - paper.published).total_seconds() / 86400, 0)

    # Exponential decay: half-life of 14 days
    return math.exp(-0.693 * age_days / 14)


def _quality_score(paper: Paper) -> float:
    """
    Estimate quality based on available signals:
    - Abstract length (well-written papers tend to have detailed abstracts)
    - Number of authors (collaborative work often = higher quality)
    - Source bonus (both sources have peer review mechanisms)
    """
    score = 0.0

    # Abstract detail: 200-500 words is a good sign
    word_count = len(paper.abstract.split())
    if word_count >= 150:
        score += 0.4
    elif word_count >= 100:
        score += 0.3
    elif word_count >= 50:
        score += 0.2

    # Author count: collaborative work
    num_authors = len(paper.authors)
    if num_authors >= 4:
        score += 0.3
    elif num_authors >= 2:
        score += 0.2
    elif num_authors >= 1:
        score += 0.1

    # Source: both are good, slight edge to PubMed (peer-reviewed journals)
    if paper.source == "pubmed":
        score += 0.3
    else:
        score += 0.2

    return min(score, 1.0)


def compute_score(paper: Paper, keywords: list[str]) -> float:
    """
    Combined paper score: weighted mix of relevance, recency, and quality.
    
    Weights:
      - Relevance: 50% (most important — does it match the topic?)
      - Recency:   30% (prefer fresh papers)
      - Quality:   20% (basic quality heuristics)
    """
    rel = _relevance_score(paper, keywords)
    rec = _recency_score(paper)
    qual = _quality_score(paper)

    return (0.50 * rel) + (0.30 * rec) + (0.20 * qual)


# ---------------------------------------------------------------------------
# arXiv fetcher
# ---------------------------------------------------------------------------

def _fetch_arxiv_for_category(queries: list[str], max_per_query: int = 20) -> list[Paper]:
    """Fetch recent papers from arXiv for a single category's queries."""
    papers: list[Paper] = []
    seen_ids: set[str] = set()
    client = arxiv.Client()

    for query in queries:
        try:
            search = arxiv.Search(
                query=query,
                max_results=max_per_query,
                sort_by=arxiv.SortCriterion.SubmittedDate,
                sort_order=arxiv.SortOrder.Descending,
            )
            for result in client.results(search):
                # Filter out pre-2020 papers
                pub_date = result.published.replace(tzinfo=timezone.utc) \
                    if result.published.tzinfo is None else result.published
                if pub_date.year < MIN_YEAR:
                    continue

                aid = result.entry_id.split("/")[-1]
                if aid in seen_ids:
                    continue
                seen_ids.add(aid)

                papers.append(Paper(
                    paper_id=f"arxiv:{aid}",
                    title=result.title.strip(),
                    authors=[a.name for a in result.authors[:5]],
                    abstract=result.summary.strip(),
                    url=result.entry_id,
                    published=pub_date,
                    source="arxiv",
                ))
        except Exception as e:
            print(f"    [warn] arXiv query failed: {e}")
            continue

    return papers


# ---------------------------------------------------------------------------
# PubMed fetcher
# ---------------------------------------------------------------------------

def _fetch_pubmed_for_category(
    email: str, queries: list[str], max_per_query: int = 20
) -> list[Paper]:
    """Fetch recent papers from PubMed for a single category's queries."""
    Entrez.email = email
    papers: list[Paper] = []
    seen_ids: set[str] = set()

    min_date = f"{MIN_YEAR}/01/01"
    max_date = datetime.now().strftime("%Y/%m/%d")

    for query in queries:
        try:
            handle = Entrez.esearch(
                db="pubmed",
                term=query,
                retmax=max_per_query,
                sort="date",
                mindate=min_date,
                maxdate=max_date,
                datetype="pdat",
            )
            record = Entrez.read(handle)
            handle.close()
            id_list = record.get("IdList", [])

            if not id_list:
                continue

            handle = Entrez.efetch(
                db="pubmed",
                id=",".join(id_list),
                rettype="xml",
                retmode="xml",
            )
            xml_data = handle.read()
            handle.close()

            papers.extend(_parse_pubmed_xml(xml_data, seen_ids))
        except Exception as e:
            print(f"    [warn] PubMed query failed: {e}")
            continue

    return papers


def _parse_pubmed_xml(xml_data: bytes | str, seen_ids: set[str]) -> list[Paper]:
    """Parse PubMed XML response into Paper objects."""
    papers: list[Paper] = []
    try:
        root = ET.fromstring(
            xml_data if isinstance(xml_data, str) else xml_data.decode("utf-8")
        )
    except ET.ParseError:
        return papers

    for article in root.findall(".//PubmedArticle"):
        pmid_el = article.find(".//PMID")
        if pmid_el is None:
            continue
        pmid = pmid_el.text
        if pmid in seen_ids:
            continue
        seen_ids.add(pmid)

        title_el = article.find(".//ArticleTitle")
        title = title_el.text if title_el is not None and title_el.text else "Untitled"

        abstract_parts = article.findall(".//AbstractText")
        abstract = " ".join((part.text or "") for part in abstract_parts).strip()
        if not abstract:
            continue  # Can't summarize without an abstract

        authors = []
        for author in article.findall(".//Author"):
            last = author.find("LastName")
            first = author.find("ForeName")
            if last is not None and last.text:
                name = last.text
                if first is not None and first.text:
                    name = f"{first.text} {last.text}"
                authors.append(name)

        pub_date = _parse_pubmed_date(article)
        if pub_date.year < MIN_YEAR:
            continue

        papers.append(Paper(
            paper_id=f"pubmed:{pmid}",
            title=title.strip(),
            authors=authors[:5],
            abstract=abstract,
            url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            published=pub_date,
            source="pubmed",
        ))

    return papers


def _parse_pubmed_date(article) -> datetime:
    """Extract publication date from a PubMed article element."""
    date_el = article.find(".//PubDate")
    if date_el is not None:
        year = date_el.find("Year")
        month = date_el.find("Month")
        day = date_el.find("Day")
        try:
            y = int(year.text) if year is not None and year.text else datetime.now().year
            m = (
                int(month.text)
                if month is not None and month.text and month.text.isdigit()
                else 1
            )
            d = int(day.text) if day is not None and day.text else 1
            return datetime(y, m, d, tzinfo=timezone.utc)
        except (ValueError, TypeError):
            pass
    return datetime.now(tz=timezone.utc)


# ---------------------------------------------------------------------------
# Cross-cutting detection
# ---------------------------------------------------------------------------

def _count_category_matches(paper: Paper) -> list[str]:
    """Return which categories a paper matches (keyword hits in title+abstract)."""
    matched = []
    text = (paper.title + " " + paper.abstract).lower()
    for cat_name, cat_config in CATEGORIES.items():
        hits = sum(1 for kw in cat_config["keywords"] if kw.lower() in text)
        if hits >= 3:  # Need at least 3 keyword hits to count
            matched.append(cat_name)
    return matched


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _normalize(text: str) -> str:
    """Lowercase and strip non-alphanumeric characters for dedup comparison."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def fetch_papers(pubmed_email: str) -> dict[str, list[Paper]]:
    """
    Fetch papers from arXiv and PubMed across all categories.
    Score and rank papers within each category.
    Also identify cross-cutting papers that span multiple categories.

    Returns:
        Dict mapping category name -> list of Papers (scored, sorted best-first).
        Includes a "Cross-Cutting" key for multi-category papers.
    """
    all_unique: dict[str, Paper] = {}  # paper_id -> Paper (global dedup)
    categorized: dict[str, list[Paper]] = {}

    for cat_name, cat_config in CATEGORIES.items():
        print(f"\n📡 Fetching: {cat_name}...")

        # Fetch from both sources
        arxiv_papers = _fetch_arxiv_for_category(cat_config["arxiv_queries"])
        pubmed_papers = _fetch_pubmed_for_category(
            pubmed_email, cat_config["pubmed_queries"]
        )

        # Merge and dedup
        cat_papers: list[Paper] = []
        for paper in arxiv_papers + pubmed_papers:
            norm = _normalize(paper.title)
            if paper.paper_id not in all_unique:
                all_unique[paper.paper_id] = paper

            # Score for this category
            paper.score = compute_score(paper, cat_config["keywords"])
            cat_papers.append(paper)

        # Sort by score (best first)
        cat_papers.sort(key=lambda p: p.score, reverse=True)
        categorized[cat_name] = cat_papers

        print(f"  Found {len(arxiv_papers)} arXiv + {len(pubmed_papers)} PubMed = {len(cat_papers)} papers")
        if cat_papers:
            print(f"  Top score: {cat_papers[0].score:.3f} — {cat_papers[0].title[:70]}...")

    # Find cross-cutting papers (appear in 2+ categories)
    print(f"\n🔀 Identifying cross-cutting papers...")
    cross_cutting: list[Paper] = []
    for paper in all_unique.values():
        matches = _count_category_matches(paper)
        if len(matches) >= 2:
            paper.categories_matched = matches
            # Score = average relevance across matched categories + bonus
            scores = []
            for cat in matches:
                scores.append(
                    compute_score(paper, CATEGORIES[cat]["keywords"])
                )
            paper.score = sum(scores) / len(scores) + 0.1 * len(matches)  # Bonus for breadth
            cross_cutting.append(paper)

    cross_cutting.sort(key=lambda p: p.score, reverse=True)
    categorized["Cross-Cutting"] = cross_cutting
    print(f"  Found {len(cross_cutting)} cross-cutting papers")

    return categorized
