"""Source reliability and topic relevance scoring — pure Python, no LLM calls."""

import re
from urllib.parse import urlparse


class Scorer:
    """
    Stateless scorer that evaluates findings on two dimensions:
      - reliability: based on the domain of the source URL
      - relevance:   based on keyword overlap with the research topic

    Combined score = (reliability × 0.4) + (relevance × 0.6)
    """

    # Domain suffixes that carry higher credibility weight
    _HIGH_RELIABILITY_TLDS = {".gov", ".edu", ".ac.uk", ".ac.in"}
    _MEDIUM_RELIABILITY_TLDS = {".org", ".int"}
    _HIGH_RELIABILITY_DOMAINS = {
        "reuters.com",
        "apnews.com",
        "bbc.com",
        "ft.com",
        "wsj.com",
        "nature.com",
        "science.org",
        "ieee.org",
        "arxiv.org",
        "gartner.com",
        "mckinsey.com",
        "hbr.org",
        "who.int",
        "un.org",
    }

    def score(self, finding: dict, topic: str) -> dict:
        """
        Score a single finding dict against the research topic.

        Args:
            finding: Dict with at least 'url', 'title', and 'sentences' keys.
            topic:   The original research topic string.

        Returns:
            {
                "reliability": float in [0.0, 1.0],
                "relevance":   float in [0.0, 1.0],
                "combined":    float in [0.0, 1.0],
            }
        """
        reliability = self._score_reliability(finding.get("url", ""))
        relevance = self._score_relevance(finding, topic)
        combined = round((reliability * 0.4) + (relevance * 0.6), 4)

        return {
            "reliability": round(reliability, 4),
            "relevance": round(relevance, 4),
            "combined": combined,
        }

    def _score_reliability(self, url: str) -> float:
        """Assign a reliability score based on the source URL's domain."""
        if not url:
            return 0.3

        try:
            parsed = urlparse(url)
            hostname = parsed.hostname or ""
        except Exception:
            return 0.3

        # Strip leading www.
        domain = hostname.lower().lstrip("www.")

        # Check exact high-reliability domain matches
        for trusted in self._HIGH_RELIABILITY_DOMAINS:
            if domain == trusted or domain.endswith("." + trusted):
                return 0.95

        # Check TLD-based scoring
        for tld in self._HIGH_RELIABILITY_TLDS:
            if domain.endswith(tld):
                return 0.85

        for tld in self._MEDIUM_RELIABILITY_TLDS:
            if domain.endswith(tld):
                return 0.70

        # Default — unknown commercial domain
        return 0.50

    def _score_relevance(self, finding: dict, topic: str) -> float:
        """Score relevance via keyword overlap between topic and finding text."""
        topic_words = set(self._tokenise(topic))
        if not topic_words:
            return 0.5

        finding_text = " ".join(
            [
                finding.get("title", ""),
                " ".join(finding.get("sentences", [])),
                finding.get("url", ""),
            ]
        )
        finding_words = set(self._tokenise(finding_text))

        if not finding_words:
            return 0.0

        intersection = topic_words & finding_words
        overlap_ratio = len(intersection) / len(topic_words)

        # Boost if topic phrase appears verbatim
        topic_lower = topic.lower()
        text_lower = finding_text.lower()
        phrase_bonus = 0.15 if topic_lower in text_lower else 0.0

        return min(overlap_ratio + phrase_bonus, 1.0)

    @staticmethod
    def _tokenise(text: str) -> list[str]:
        """Lowercase and split text into meaningful tokens, removing stopwords."""
        stopwords = {
            "the", "a", "an", "and", "or", "but", "in", "on", "at", "to",
            "for", "of", "with", "by", "from", "is", "are", "was", "were",
            "it", "its", "this", "that", "be", "been", "has", "have", "had",
        }
        tokens = re.findall(r"\b[a-z]{3,}\b", text.lower())
        return [t for t in tokens if t not in stopwords]
