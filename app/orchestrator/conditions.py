"""Conditional edge functions for the LangGraph state machine."""

from app.state.research_state import ResearchState


def check_researcher_output(state: ResearchState) -> str:
    """
    Decide whether the pipeline should continue to the AnalystAgent.

    The graph exits early only when the ResearcherAgent produced a hard error
    AND there are zero extracted findings to analyse. If there are partial
    findings despite errors, we continue — the AnalystAgent can still add value.

    Args:
        state: Current pipeline state after ResearcherAgent has run.

    Returns:
        "continue" — proceed to AnalystAgent.
        "failed"   — exit the graph immediately with current state.
    """
    errors = state.get("errors", [])
    findings = state.get("extracted_findings", [])

    researcher_errors = [
        e for e in errors if e.get("agent") == "ResearcherAgent"
    ]

    if researcher_errors and not findings:
        return "failed"

    return "continue"


def check_analyst_output(state: ResearchState) -> str:
    """
    Decide whether the pipeline should continue to the WriterAgent.

    The WriterAgent cannot produce a meaningful report without any filtered
    findings. If the AnalystAgent filtered everything out (all scores < 0.40),
    exit early rather than asking the WriterAgent to write from nothing.

    Args:
        state: Current pipeline state after AnalystAgent has run.

    Returns:
        "continue" — proceed to WriterAgent.
        "failed"   — exit the graph immediately with current state.
    """
    filtered = state.get("filtered_findings", [])

    if not filtered:
        return "failed"

    return "continue"
