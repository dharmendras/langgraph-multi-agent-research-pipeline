"""Integration tests for the full LangGraph pipeline."""

from unittest.mock import MagicMock, patch

import pytest

from app.orchestrator.runner import OrchestratorRunner


def _make_mock_llm_for_full_run() -> MagicMock:
    """Return an LLM mock that produces realistic responses for a full pipeline run."""
    mock_llm = MagicMock()

    insights_response = (
        "1. Python remains the dominant language for data science and ML workflows.\n"
        "2. The Python ecosystem has over 400,000 packages on PyPI as of 2025.\n"
        "3. Python 3.12 introduced significant performance improvements over 3.10.\n"
        "4. Type hints and static analysis tools are now standard in production Python.\n"
        "5. Python is the primary language for AI/ML development at 89% of organisations."
    )

    report_response = (
        "## Executive Summary\n"
        "Python continues to dominate software development, particularly in data science, "
        "machine learning, and automation. This report synthesises findings from multiple "
        "sources to provide an up-to-date picture of the Python ecosystem in 2025.\n\n"
        "## Key Findings\n"
        "1. Python is the most popular programming language globally per Stack Overflow 2025 [1].\n"
        "2. Over 400,000 packages are available on PyPI, the Python package index [2].\n"
        "3. Python 3.12 delivered 15-30% performance improvements in benchmarks [3].\n\n"
        "## Analysis\n"
        "The Python ecosystem's growth is driven by its central role in AI/ML. "
        "Enterprise adoption has accelerated with the rise of LLM tooling built in Python.\n\n"
        "## Contradictions & Caveats\n"
        "Some sources report different adoption percentages due to varying survey methodologies.\n\n"
        "## Sources\n"
        "[1] Stack Overflow Developer Survey — https://survey.stackoverflow.co/2025\n"
        "[2] PyPI Statistics — https://pypi.org/stats\n"
        "[3] Python 3.12 Release Notes — https://docs.python.org/3.12/whatsnew\n"
    )

    def side_effect(system_prompt, user_prompt, output_format=""):
        if "insight" in user_prompt.lower() or "extract" in user_prompt.lower():
            return insights_response
        if "contradiction" in user_prompt.lower():
            return "NONE"
        return report_response

    mock_llm.generate_structured.side_effect = side_effect
    mock_llm.generate.return_value = {
        "content": report_response,
        "model": "llama3-70b-8192",
        "tokens": 850,
        "latency_ms": 1200.0,
    }
    return mock_llm


def _make_fake_search_results() -> list[dict]:
    """Return realistic fake search results for Python programming language."""
    return [
        {
            "title": "Python Programming Language — Overview",
            "url": "https://python.org/about",
            "snippet": (
                "Python is an interpreted, high-level programming language created by "
                "Guido van Rossum. Python 3.12 delivers 15-30% performance improvements. "
                "The language is used by over 10 million developers worldwide as of 2025."
            ),
        },
        {
            "title": "Stack Overflow Developer Survey 2025",
            "url": "https://survey.stackoverflow.co/2025",
            "snippet": (
                "Python is the most popular programming language for the fifth consecutive year. "
                "89% of data scientists use Python as their primary tool. "
                "TypeScript and Rust are growing challengers but Python leads by a wide margin."
            ),
        },
        {
            "title": "PyPI Package Statistics",
            "url": "https://pypi.org/stats",
            "snippet": (
                "The Python Package Index (PyPI) hosts over 400,000 packages in 2025. "
                "Monthly downloads exceed 30 billion. NumPy, pandas, and requests are the "
                "top three packages by download count."
            ),
        },
    ]


class TestGraphIntegration:
    """Integration tests that exercise the full researcher → analyst → writer pipeline."""

    def test_full_graph_execution_with_mocked_search_and_llm(self, tmp_path):
        """
        Full pipeline run returns a completed report with trace and insights.

        Uses mock search results and mock LLM to avoid external API calls.
        """
        with (
            patch("app.orchestrator.graph.GroqLLMClient") as MockLLMClass,
            patch("app.tools.search_tool.SearchTool._fetch_with_retry") as mock_search,
            patch("app.config.get_settings") as mock_settings,
        ):
            mock_settings.return_value.groq_api_key = "test-key"
            mock_settings.return_value.groq_model = "llama3-70b-8192"
            mock_settings.return_value.max_search_results = 5
            mock_settings.return_value.max_agent_retries = 2
            mock_settings.return_value.trace_dir = str(tmp_path / "traces")
            mock_settings.return_value.report_dir = str(tmp_path / "reports")
            mock_settings.return_value.log_level = "INFO"

            MockLLMClass.return_value = _make_mock_llm_for_full_run()
            mock_search.return_value = _make_fake_search_results()

            runner = OrchestratorRunner()
            result = runner.run("Python programming language")

        assert result["status"] == "completed", (
            f"Expected 'completed' but got '{result['status']}'. Errors: {result.get('errors')}"
        )
        assert result["report_markdown"], "Report markdown must be non-empty"
        assert len(result["agent_trace"]) >= 6, (
            f"Expected at least 6 trace events, got {len(result['agent_trace'])}"
        )
        assert "task_id" in result
        assert result["latency_ms"] > 0

    def test_graph_handles_failed_researcher(self, tmp_path):
        """Graph terminates cleanly when ResearcherAgent's search always fails."""
        with (
            patch("app.orchestrator.graph.GroqLLMClient") as MockLLMClass,
            patch("app.tools.search_tool.SearchTool.search", side_effect=RuntimeError("DNS failure")),
            patch("app.config.get_settings") as mock_settings,
        ):
            mock_settings.return_value.groq_api_key = "test-key"
            mock_settings.return_value.groq_model = "llama3-70b-8192"
            mock_settings.return_value.max_search_results = 5
            mock_settings.return_value.max_agent_retries = 2
            mock_settings.return_value.trace_dir = str(tmp_path / "traces")
            mock_settings.return_value.report_dir = str(tmp_path / "reports")
            mock_settings.return_value.log_level = "INFO"

            MockLLMClass.return_value = _make_mock_llm_for_full_run()

            runner = OrchestratorRunner()
            result = runner.run("any topic")

        # Must not raise — graph always terminates cleanly
        assert result is not None
        assert result["status"] != "completed"
        assert len(result["errors"]) >= 1

    def test_graph_returns_task_id(self, tmp_path):
        """Every run returns a unique task_id."""
        with (
            patch("app.orchestrator.graph.GroqLLMClient") as MockLLMClass,
            patch("app.tools.search_tool.SearchTool._fetch_with_retry", return_value=[]),
            patch("app.config.get_settings") as mock_settings,
        ):
            mock_settings.return_value.groq_api_key = "test-key"
            mock_settings.return_value.groq_model = "llama3-70b-8192"
            mock_settings.return_value.max_search_results = 5
            mock_settings.return_value.max_agent_retries = 2
            mock_settings.return_value.trace_dir = str(tmp_path / "traces")
            mock_settings.return_value.report_dir = str(tmp_path / "reports")
            mock_settings.return_value.log_level = "INFO"

            MockLLMClass.return_value = _make_mock_llm_for_full_run()

            runner = OrchestratorRunner()
            result1 = runner.run("topic one")
            result2 = runner.run("topic two")

        assert result1["task_id"] != result2["task_id"]
