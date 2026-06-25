"""Unit tests for stateless tools: TextExtractor, Scorer, SearchTool."""

from unittest.mock import MagicMock, patch

import pytest

from app.tools.scorer import Scorer
from app.tools.search_tool import SearchTool
from app.tools.text_extractor import TextExtractor


# ─── TextExtractor ────────────────────────────────────────────────────────────


class TestTextExtractor:
    """Tests for the sentence extraction and text cleaning logic."""

    SAMPLE_TEXT = (
        "Artificial intelligence is transforming the global economy. "
        "Enterprise AI investment reached $150 billion in 2024, a 45% increase year-over-year. "
        "Large language models like GPT-4 and LLaMA are now deployed across Fortune 500 companies. "
        "NVIDIA reported record GPU revenue of $22.1 billion driven by AI workload demand. "
        "AI governance frameworks are being developed by regulators in the EU and United States. "
        "The semiconductor supply chain remains a critical bottleneck for AI expansion. "
        "Open-source models are narrowing the gap with proprietary systems. "
        "Researchers at Stanford published 340 AI-related papers in the first quarter alone."
    )

    def test_extract_key_sentences_returns_list(self):
        """Extractor returns a list of strings."""
        extractor = TextExtractor()
        sentences = extractor.extract_key_sentences(self.SAMPLE_TEXT)
        assert isinstance(sentences, list)

    def test_extract_key_sentences_respects_max(self):
        """Extractor returns at most max_sentences items."""
        extractor = TextExtractor()
        sentences = extractor.extract_key_sentences(self.SAMPLE_TEXT, max_sentences=5)
        assert len(sentences) <= 5

    def test_each_sentence_exceeds_minimum_length(self):
        """Every returned sentence is at least 20 characters."""
        extractor = TextExtractor()
        sentences = extractor.extract_key_sentences(self.SAMPLE_TEXT, max_sentences=5)
        for s in sentences:
            assert len(s) > 20, f"Sentence too short: {s!r}"

    def test_empty_text_returns_empty_list(self):
        """Empty input produces empty output without raising."""
        extractor = TextExtractor()
        assert extractor.extract_key_sentences("") == []
        assert extractor.extract_key_sentences("   ") == []

    def test_clean_text_strips_html(self):
        """HTML tags are removed from text."""
        extractor = TextExtractor()
        raw = "<p>Hello <b>world</b></p>"
        clean = extractor.clean_text(raw)
        assert "<" not in clean
        assert "Hello" in clean
        assert "world" in clean

    def test_clean_text_collapses_whitespace(self):
        """Multiple spaces and newlines are collapsed to single spaces."""
        extractor = TextExtractor()
        raw = "too    many   spaces\n\nand newlines"
        clean = extractor.clean_text(raw)
        assert "  " not in clean


# ─── Scorer ───────────────────────────────────────────────────────────────────


class TestScorer:
    """Tests for the reliability + relevance scoring logic."""

    def _make_finding(self, url: str = "https://example.com/page") -> dict:
        """Create a minimal finding dict for scoring."""
        return {
            "url": url,
            "title": "AI Enterprise Trends 2025",
            "sentences": [
                "Enterprise AI investment reached $150 billion in 2024.",
                "Large language models are reshaping automation workflows.",
                "AI governance is the top CIO priority this year.",
            ],
        }

    def test_score_returns_valid_keys(self):
        """Score result contains reliability, relevance, and combined keys."""
        scorer = Scorer()
        result = scorer.score(self._make_finding(), "enterprise AI trends")
        assert set(result.keys()) == {"reliability", "relevance", "combined"}

    def test_all_scores_between_zero_and_one(self):
        """All three scores are in [0.0, 1.0]."""
        scorer = Scorer()
        result = scorer.score(self._make_finding(), "enterprise AI trends 2025")
        assert 0.0 <= result["reliability"] <= 1.0
        assert 0.0 <= result["relevance"] <= 1.0
        assert 0.0 <= result["combined"] <= 1.0

    def test_combined_score_formula(self):
        """combined == (reliability * 0.4) + (relevance * 0.6) within float tolerance."""
        scorer = Scorer()
        result = scorer.score(self._make_finding(), "AI enterprise trends")
        expected = (result["reliability"] * 0.4) + (result["relevance"] * 0.6)
        assert abs(result["combined"] - expected) < 1e-4

    def test_gov_domain_gets_high_reliability(self):
        """Government domain URLs receive high reliability scores."""
        scorer = Scorer()
        finding = self._make_finding(url="https://nist.gov/ai-report")
        result = scorer.score(finding, "AI")
        assert result["reliability"] >= 0.80

    def test_edu_domain_gets_high_reliability(self):
        """Academic domain URLs receive high reliability scores."""
        scorer = Scorer()
        finding = self._make_finding(url="https://mit.edu/research/ai")
        result = scorer.score(finding, "AI")
        assert result["reliability"] >= 0.80

    def test_trusted_news_domain_gets_high_reliability(self):
        """Reuters.com receives a high reliability score."""
        scorer = Scorer()
        finding = self._make_finding(url="https://reuters.com/technology/ai-2025")
        result = scorer.score(finding, "AI")
        assert result["reliability"] >= 0.90

    def test_high_topic_overlap_yields_high_relevance(self):
        """Finding with many topic keywords scores high on relevance."""
        scorer = Scorer()
        finding = {
            "url": "https://example.com",
            "title": "enterprise AI investment trends analysis 2025",
            "sentences": [
                "Enterprise AI investment trends are dominating 2025 market analysis.",
                "AI enterprise spending trends show unprecedented growth this year.",
            ],
        }
        result = scorer.score(finding, "enterprise AI investment trends 2025")
        assert result["relevance"] >= 0.5

    def test_empty_url_gets_default_reliability(self):
        """Missing URL does not cause an error and gets the default score."""
        scorer = Scorer()
        finding = self._make_finding(url="")
        result = scorer.score(finding, "AI")
        assert 0.0 <= result["reliability"] <= 1.0


# ─── SearchTool ───────────────────────────────────────────────────────────────


class TestSearchTool:
    """Tests for the DuckDuckGo search wrapper."""

    def test_search_returns_list(self):
        """search() returns a list even when DDGS returns no results."""
        tool = SearchTool()
        fake_results = [
            {"title": "AI News", "href": "https://example.com", "body": "AI is growing."}
        ]
        with patch("app.tools.search_tool.SearchTool._fetch_with_retry", return_value=fake_results):
            results = tool.search("artificial intelligence", max_results=5)
        assert isinstance(results, list)

    def test_search_handles_empty_results(self):
        """search() returns empty list when DDGS returns nothing — does not raise."""
        tool = SearchTool()
        with patch("app.tools.search_tool.SearchTool._fetch_with_retry", return_value=[]):
            results = tool.search("xkjhaskdjhaksjdhaksjdh random nonsense")
        assert results == []

    def test_search_handles_exception(self):
        """search() returns empty list on exception — never raises to caller."""
        tool = SearchTool()
        with patch(
            "app.tools.search_tool.SearchTool._fetch_with_retry",
            side_effect=Exception("Connection refused"),
        ):
            results = tool.search("AI trends")
        assert results == []

    def test_search_result_normalised_keys(self):
        """Returned results always have title, url, and snippet keys."""
        tool = SearchTool()
        fake_raw = [
            {"title": "Test Title", "href": "https://test.com", "body": "Test snippet content."}
        ]
        with patch("app.tools.search_tool.SearchTool._fetch_with_retry", return_value=fake_raw):
            results = tool.search("test query")
        assert len(results) == 1
        assert "title" in results[0]
        assert "url" in results[0]
        assert "snippet" in results[0]
