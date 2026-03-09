"""
summarizer.py — Generate 3-sentence summaries of paper abstracts using Gemini.
"""

from __future__ import annotations

import os
from google import genai
from google.genai import types


SUMMARY_PROMPT = """You are a research assistant specializing in signal processing, \
machine learning, and biomedical engineering. Summarize the following research paper \
abstract in exactly 3 concise sentences. In the first sentence, state the problem or \
objective. In the second, describe the key methodology or approach. In the third, \
state the main result or contribution.

ABSTRACT:
{abstract}

3-SENTENCE SUMMARY:"""


def _get_client() -> genai.Client:
    """Create a Gemini client from the environment API key."""
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is not set")
    return genai.Client(api_key=api_key)


def _extractive_fallback(abstract: str) -> str:
    """Simple fallback: return first 3 sentences of the abstract."""
    import re
    sentences = re.split(r'(?<=[.!?])\s+', abstract.strip())
    return " ".join(sentences[:3])


def summarize(abstract: str) -> str:
    """
    Generate a 3-sentence summary of a paper abstract using Gemini.
    Falls back to extractive summarization if the API call fails.
    """
    if not abstract or len(abstract.strip()) < 50:
        return abstract.strip()

    try:
        client = _get_client()
        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=SUMMARY_PROMPT.format(abstract=abstract),
            config=types.GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=300,
            ),
        )
        summary = response.text.strip()
        if summary:
            return summary
    except Exception as e:
        print(f"  [warn] Gemini API call failed, using extractive fallback: {e}")

    return _extractive_fallback(abstract)


def summarize_batch(abstracts: list[str]) -> list[str]:
    """Summarize a batch of abstracts, with progress logging."""
    import time
    summaries = []
    for i, abstract in enumerate(abstracts, 1):
        print(f"  🤖 Summarizing paper {i}/{len(abstracts)}...")
        summaries.append(summarize(abstract))
        # Delay between calls to stay within Gemini free tier rate limits
        if i < len(abstracts):
            time.sleep(4)
    return summaries
