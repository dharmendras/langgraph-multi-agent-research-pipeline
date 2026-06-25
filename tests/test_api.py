"""Tests for the FastAPI endpoint layer."""

import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app


def _make_mock_runner(status: str = "completed") -> MagicMock:
    """Return a mock OrchestratorRunner for injecting into app.state."""
    runner = MagicMock()
    runner.run.return_value = {
        "task_id": "mock-task-id-1234",
        "topic": "renewable energy trends",
        "status": status,
        "report_markdown": (
            "## Executive Summary\n"
            "Renewable energy is growing rapidly worldwide.\n\n"
            "## Key Findings\n"
            "1. Solar capacity doubled in 2024 [1].\n\n"
            "## Analysis\n"
            "Investment patterns confirm an accelerating energy transition.\n\n"
            "## Contradictions & Caveats\n"
            "None identified.\n\n"
            "## Sources\n"
            "[1] IEA Energy Report — https://iea.org/report\n"
        ),
        "report_metadata": {
            "word_count": 52,
            "source_count": 1,
            "section_count": 5,
            "generated_at": "2025-01-15T14:30:00",
        },
        "key_insights": [
            "Solar capacity doubled in 2024.",
            "Wind energy costs fell 12% year-over-year.",
            "EV adoption is driving grid modernisation.",
        ],
        "contradictions": [],
        "filtered_findings": [
            {
                "url": "https://iea.org/report",
                "title": "IEA Energy Report",
                "sentences": ["Solar capacity doubled in 2024."],
                "source_index": 1,
                "reliability": 0.95,
                "relevance": 0.82,
                "combined": 0.87,
            }
        ],
        "agent_trace": [
            {"timestamp": "2025-01-15T14:29:55", "agent": "ResearcherAgent", "action": "researcher_started"},
            {"timestamp": "2025-01-15T14:29:57", "agent": "ResearcherAgent", "action": "researcher_complete"},
            {"timestamp": "2025-01-15T14:29:57", "agent": "AnalystAgent", "action": "analyst_started"},
            {"timestamp": "2025-01-15T14:29:59", "agent": "AnalystAgent", "action": "analyst_complete"},
            {"timestamp": "2025-01-15T14:29:59", "agent": "WriterAgent", "action": "writer_started"},
            {"timestamp": "2025-01-15T14:30:00", "agent": "WriterAgent", "action": "writer_complete"},
        ],
        "errors": [],
        "latency_ms": 4850.0,
    }

    trace = runner.run.return_value["agent_trace"]
    runner.get_trace.return_value = trace
    return runner


@pytest.fixture()
def client():
    """TestClient with a mock OrchestratorRunner injected into app state."""
    mock_runner = _make_mock_runner()
    app.state.runner = mock_runner
    return TestClient(app)


# ─── Health endpoint ──────────────────────────────────────────────────────────


class TestHealthEndpoint:
    def test_health_returns_200(self, client):
        """GET /health returns 200."""
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_contains_agents_list(self, client):
        """GET /health response includes an 'agents' list."""
        response = client.get("/health")
        body = response.json()
        assert "agents" in body
        assert isinstance(body["agents"], list)
        assert len(body["agents"]) == 3

    def test_health_status_is_ok(self, client):
        """GET /health returns status == 'ok'."""
        response = client.get("/health")
        assert response.json()["status"] == "ok"


# ─── Research endpoint ────────────────────────────────────────────────────────


class TestResearchEndpoint:
    def test_research_valid_topic_returns_200(self, client):
        """POST /api/v1/research with a valid topic returns 200."""
        response = client.post(
            "/api/v1/research",
            json={"topic": "renewable energy trends"},
        )
        assert response.status_code == 200

    def test_research_response_has_required_fields(self, client):
        """Response body contains task_id, report, and insights."""
        response = client.post(
            "/api/v1/research",
            json={"topic": "renewable energy trends"},
        )
        body = response.json()
        assert "task_id" in body
        assert "report" in body
        assert "insights" in body
        assert isinstance(body["insights"], list)

    def test_research_response_task_id_non_empty(self, client):
        """task_id in response is a non-empty string."""
        response = client.post("/api/v1/research", json={"topic": "solar energy 2025"})
        assert response.json()["task_id"]

    def test_research_empty_topic_returns_422(self, client):
        """POST with empty topic string returns 422 Unprocessable Entity."""
        response = client.post("/api/v1/research", json={"topic": ""})
        assert response.status_code == 422

    def test_research_whitespace_only_topic_returns_422(self, client):
        """POST with whitespace-only topic returns 422."""
        response = client.post("/api/v1/research", json={"topic": "    "})
        assert response.status_code == 422

    def test_research_topic_too_short_returns_422(self, client):
        """POST with a 4-character topic (below 5-char minimum) returns 422."""
        response = client.post("/api/v1/research", json={"topic": "AI"})
        assert response.status_code == 422

    def test_research_returns_agent_trace(self, client):
        """Response includes agent_trace list with at least one event."""
        response = client.post("/api/v1/research", json={"topic": "renewable energy trends"})
        body = response.json()
        assert "agent_trace" in body
        assert len(body["agent_trace"]) >= 1


# ─── Trace endpoint ───────────────────────────────────────────────────────────


class TestTraceEndpoint:
    def test_trace_known_task_returns_200(self, client):
        """GET /api/v1/trace/{task_id} returns 200 for a known task_id."""
        response = client.get("/api/v1/trace/mock-task-id-1234")
        assert response.status_code == 200

    def test_trace_response_has_trace_list(self, client):
        """Trace response includes a 'trace' list."""
        response = client.get("/api/v1/trace/mock-task-id-1234")
        body = response.json()
        assert "trace" in body
        assert isinstance(body["trace"], list)

    def test_trace_unknown_task_returns_404(self, client):
        """GET /api/v1/trace with unknown task_id returns 404."""
        app.state.runner.get_trace.side_effect = FileNotFoundError("Not found")
        response = client.get("/api/v1/trace/nonexistent-task-id-xyz")
        assert response.status_code == 404
        # Reset side effect
        app.state.runner.get_trace.side_effect = None
        app.state.runner.get_trace.return_value = _make_mock_runner().run.return_value["agent_trace"]


# ─── Status endpoint ──────────────────────────────────────────────────────────


class TestStatusEndpoint:
    def test_status_known_task_returns_200(self, client):
        """GET /api/v1/status/{task_id} returns 200 for a known task_id."""
        response = client.get("/api/v1/status/mock-task-id-1234")
        assert response.status_code == 200

    def test_status_response_has_status_field(self, client):
        """Status response includes a 'status' field."""
        response = client.get("/api/v1/status/mock-task-id-1234")
        body = response.json()
        assert "status" in body

    def test_status_unknown_task_returns_404(self, client):
        """GET /api/v1/status with unknown task_id returns 404."""
        app.state.runner.get_trace.side_effect = FileNotFoundError("Not found")
        response = client.get("/api/v1/status/nonexistent-task-id-xyz")
        assert response.status_code == 404
        app.state.runner.get_trace.side_effect = None
        app.state.runner.get_trace.return_value = _make_mock_runner().run.return_value["agent_trace"]
