"""Typed LangGraph state schema shared across all agents in the pipeline."""

from typing import TypedDict


class ResearchState(TypedDict):
    """
    Immutable-by-convention state object passed between agents in the graph.

    Each agent owns a specific subset of fields (see docs/AGENT_CONTRACTS.md).
    Agents read any field but write only their designated fields.
    """

    # ── Input ────────────────────────────────────────────────────────────────
    topic: str
    """The research topic provided by the user."""

    task_id: str
    """UUID identifying this research task; used for trace/report filenames."""

    # ── ResearcherAgent outputs ───────────────────────────────────────────────
    raw_search_results: list[dict]
    """Raw result dicts from DuckDuckGo: {title, url, snippet}."""

    extracted_findings: list[dict]
    """Cleaned key sentences per source: {url, title, sentences: list[str]}."""

    # ── AnalystAgent outputs ──────────────────────────────────────────────────
    scored_findings: list[dict]
    """Each extracted finding annotated with reliability/relevance/combined scores."""

    filtered_findings: list[dict]
    """Only findings whose combined_score >= 0.40 threshold."""

    key_insights: list[str]
    """Top 5 structured insights extracted by the AnalystAgent via LLM."""

    contradictions: list[str]
    """Conflicting claims identified across sources; empty list if none found."""

    # ── WriterAgent outputs ───────────────────────────────────────────────────
    report_markdown: str
    """Final formatted research report in Markdown."""

    report_metadata: dict
    """Summary stats: {word_count, source_count, section_count, generated_at}."""

    # ── Orchestration bookkeeping ─────────────────────────────────────────────
    current_agent: str
    """Name of the agent currently executing ('researcher' | 'analyst' | 'writer')."""

    agent_trace: list[dict]
    """Chronological log of every agent action for observability and replay."""

    errors: list[dict]
    """Errors encountered during execution: {agent, action, error, timestamp}."""

    status: str
    """Pipeline status: 'running' | 'completed' | 'failed'."""
