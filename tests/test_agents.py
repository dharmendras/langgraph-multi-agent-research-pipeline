"""Unit tests for each agent in isolation using mocked dependencies."""

from unittest.mock import MagicMock, patch

import pytest

from app.agents.analyst_agent import AnalystAgent
from app.agents.researcher_agent import ResearcherAgent
from app.agents.writer_agent import WriterAgent
from app.state.research_state import ResearchState


def _make_base_state(**overrides) -> ResearchState:
    """Return a minimal valid ResearchState for testing."""
    base: ResearchState = {
        "topic": "artificial intelligence trends 2025",
        "task_id": "test-task-001",
        "raw_search_results": [],
        "extracted_findings": [],
        "scored_findings": [],
        "filtered_findings": [],
        "key_insights": [],
        "contradictions": [],
        "report_markdown": "",
        "report_metadata": {},
        "current_agent": "researcher",
        "agent_trace": [],
        "errors": [],
        "status": "running",
    }
    base.update(overrides)
    return base


def _make_mock_llm(content: str = "1. Insight one\n2. Insight two\n3. Insight three") -> MagicMock:
    """Return a GroqLLMClient mock that returns a predictable response."""
    mock_llm = MagicMock()
    mock_llm.generate.return_value = {
        "content": content,
        "model": "llama3-70b-8192",
        "tokens": 120,
        "latency_ms": 450.0,
    }
    mock_llm.generate_structured.return_value = content
    return mock_llm


# ─── ResearcherAgent ─────────────────────────────────────────────────────────


class TestResearcherAgent:
    """Tests for ResearcherAgent in isolation with mocked SearchTool."""

    def test_researcher_agent_with_mock_search(self):
        """Agent populates extracted_findings and agent_trace from mock search results."""
        fake_results = [
            {"title": "AI Trends Report", "url": "https://example.com/ai", "snippet": "Artificial intelligence is transforming enterprise software at an unprecedented rate in 2025. Large language models now underpin most automation workflows."},
            {"title": "LLM Market Analysis", "url": "https://example.org/llm", "snippet": "The large language model market grew 340% year-over-year. OpenAI, Google, and Anthropic compete for enterprise contracts worth billions of dollars."},
            {"title": "AI Chip Demand Surge", "url": "https://reuters.com/ai-chips", "snippet": "NVIDIA reports record GPU demand driven by AI workloads. Data centre build-out is accelerating with $200 billion committed through 2026."},
        ]

        mock_llm = _make_mock_llm()
        agent = ResearcherAgent(llm_client=mock_llm)

        with patch.object(agent._search, "search", return_value=fake_results):
            state = _make_base_state()
            result = agent.run(state)

        assert len(result["extracted_findings"]) == 3, "Should have 3 findings, one per source"
        assert result["current_agent"] == "analyst", "Should hand off to analyst"
        assert len(result["agent_trace"]) >= 2, "Should log at least start and complete events"
        assert result["raw_search_results"] == fake_results

    def test_researcher_handles_empty_search_results(self):
        """Agent continues without raising when search returns zero results."""
        mock_llm = _make_mock_llm()
        agent = ResearcherAgent(llm_client=mock_llm)

        with patch.object(agent._search, "search", return_value=[]):
            state = _make_base_state()
            result = agent.run(state)

        assert result["extracted_findings"] == []
        assert result["current_agent"] == "analyst"
        # Errors list may be empty — empty results is not a hard error
        assert isinstance(result["agent_trace"], list)

    def test_researcher_handles_search_exception(self):
        """Agent records error and continues when search raises an exception."""
        mock_llm = _make_mock_llm()
        agent = ResearcherAgent(llm_client=mock_llm)

        with patch.object(agent._search, "search", side_effect=RuntimeError("Network timeout")):
            state = _make_base_state()
            result = agent.run(state)

        assert len(result["errors"]) >= 1
        assert result["errors"][0]["agent"] == "ResearcherAgent"
        assert result["current_agent"] == "analyst"


# ─── AnalystAgent ─────────────────────────────────────────────────────────────


class TestAnalystAgent:
    """Tests for AnalystAgent in isolation with pre-loaded state."""

    def _make_findings(self, count: int = 5) -> list[dict]:
        """Generate fake extracted findings for analyst input."""
        return [
            {
                "url": f"https://example{i}.com/article",
                "title": f"AI Research Article {i}",
                "sentences": [
                    f"Artificial intelligence investment reached ${i * 10} billion in 2025.",
                    f"Enterprise AI adoption grew {i * 15}% year-over-year.",
                    "Large language models are reshaping how companies automate workflows.",
                ],
                "source_index": i,
            }
            for i in range(1, count + 1)
        ]

    def test_analyst_agent_scores_and_filters(self):
        """Agent produces scored_findings with correct structure."""
        mock_llm = _make_mock_llm(
            "1. AI investment is accelerating globally.\n"
            "2. Enterprise adoption grew significantly.\n"
            "3. LLMs are central to automation.\n"
            "4. Regulatory pressure is increasing.\n"
            "5. Talent shortage remains a constraint."
        )
        agent = AnalystAgent(llm_client=mock_llm)

        state = _make_base_state(extracted_findings=self._make_findings(5))
        result = agent.run(state)

        assert len(result["scored_findings"]) == 5, "All 5 findings should be scored"
        for scored in result["scored_findings"]:
            assert "reliability" in scored
            assert "relevance" in scored
            assert "combined" in scored
            assert 0.0 <= scored["combined"] <= 1.0

        assert result["current_agent"] == "writer"

    def test_analyst_agent_populates_key_insights(self):
        """Agent extracts key_insights list from LLM response."""
        mock_llm = _make_mock_llm(
            "1. Global AI spend will exceed $500B by 2026.\n"
            "2. LLMs are displacing rule-based automation.\n"
            "3. GPU supply constraints limit model training.\n"
            "4. Regulatory frameworks are emerging in the EU.\n"
            "5. Edge AI deployment is growing rapidly."
        )
        agent = AnalystAgent(llm_client=mock_llm)
        state = _make_base_state(extracted_findings=self._make_findings(3))
        result = agent.run(state)

        assert isinstance(result["key_insights"], list)
        assert len(result["key_insights"]) >= 1
        assert len(result["key_insights"]) <= 5

    def test_analyst_handles_empty_findings(self):
        """Agent completes cleanly when no findings are available."""
        mock_llm = _make_mock_llm("Insufficient data to extract insights.")
        agent = AnalystAgent(llm_client=mock_llm)
        state = _make_base_state(extracted_findings=[])
        result = agent.run(state)

        assert result["scored_findings"] == []
        assert result["filtered_findings"] == []
        assert result["current_agent"] == "writer"


# ─── WriterAgent ──────────────────────────────────────────────────────────────


class TestWriterAgent:
    """Tests for WriterAgent in isolation with pre-loaded analyst outputs."""

    def _make_analyst_state(self) -> ResearchState:
        """Return state as it would look after AnalystAgent completes."""
        return _make_base_state(
            extracted_findings=[
                {
                    "url": "https://reuters.com/ai-report",
                    "title": "Global AI Market 2025",
                    "sentences": [
                        "The global AI market is projected to reach $1.8 trillion by 2030.",
                        "Enterprise AI spending grew 45% in 2024 driven by LLM deployments.",
                    ],
                    "source_index": 1,
                    "reliability": 0.95,
                    "relevance": 0.82,
                    "combined": 0.87,
                },
                {
                    "url": "https://gartner.com/ai-trends",
                    "title": "Gartner AI Trends Report",
                    "sentences": [
                        "80% of enterprises will use generative AI APIs by 2026 per Gartner.",
                        "CIOs rank AI governance as their top priority for 2025.",
                    ],
                    "source_index": 2,
                    "reliability": 0.95,
                    "relevance": 0.78,
                    "combined": 0.85,
                },
            ],
            filtered_findings=[],  # will be set below
            key_insights=[
                "Global AI market projected to reach $1.8 trillion by 2030.",
                "Enterprise AI adoption grew 45% year-over-year in 2024.",
                "80% of enterprises will use generative AI APIs by 2026.",
                "AI governance is the top CIO priority for 2025.",
                "GPU supply constraints remain a limiting factor.",
            ],
            contradictions=["Source 1 cites 45% growth while Source 2 implies slower adoption."],
            current_agent="writer",
        )

    def test_writer_agent_produces_report(self):
        """WriterAgent produces a non-empty Markdown report."""
        report_text = (
            "## Executive Summary\n"
            "AI investment is accelerating globally with a projected $1.8 trillion market by 2030.\n\n"
            "## Key Findings\n"
            "1. Enterprise spending grew 45% in 2024 [1].\n"
            "2. 80% of enterprises will use generative AI by 2026 [2].\n\n"
            "## Analysis\n"
            "The convergence of LLM capabilities and enterprise demand is driving unprecedented growth.\n\n"
            "## Contradictions & Caveats\n"
            "Growth figures vary between sources.\n\n"
            "## Sources\n"
            "[1] Global AI Market 2025 — https://reuters.com/ai-report\n"
            "[2] Gartner AI Trends Report — https://gartner.com/ai-trends\n"
        )
        mock_llm = _make_mock_llm(report_text)
        agent = WriterAgent(llm_client=mock_llm)

        state = self._make_analyst_state()
        state["filtered_findings"] = state["extracted_findings"]

        result = agent.run(state)

        assert result["report_markdown"], "report_markdown must be non-empty"
        assert "## Executive Summary" in result["report_markdown"]
        assert result["status"] == "completed"
        assert result["report_metadata"]["word_count"] > 0
        assert result["report_metadata"]["source_count"] == 2

    def test_writer_sets_status_completed(self):
        """WriterAgent always sets status to 'completed' on success."""
        mock_llm = _make_mock_llm("## Executive Summary\nTest report.\n## Key Findings\nN/A\n## Analysis\nN/A\n## Contradictions & Caveats\nNone.\n## Sources\n[1] Test")
        agent = WriterAgent(llm_client=mock_llm)
        state = self._make_analyst_state()
        state["filtered_findings"] = state["extracted_findings"]

        result = agent.run(state)
        assert result["status"] == "completed"

    def test_writer_uses_fallback_on_llm_failure(self):
        """WriterAgent produces a fallback report when LLM call raises."""
        mock_llm = _make_mock_llm()
        mock_llm.generate_structured.side_effect = RuntimeError("Groq API unavailable")
        agent = WriterAgent(llm_client=mock_llm)

        state = self._make_analyst_state()
        state["filtered_findings"] = state["extracted_findings"]
        result = agent.run(state)

        assert result["report_markdown"], "Fallback report must be non-empty"
        assert len(result["errors"]) >= 1
