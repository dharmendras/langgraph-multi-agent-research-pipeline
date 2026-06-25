"""Utilities for formatting pipeline output into structured report models."""

from app.output.report_models import ReportMetadata, ResearchReport, SourceReference


def format_result_as_report(result: dict) -> ResearchReport:
    """
    Convert the raw dict returned by OrchestratorRunner.run() into a
    typed ResearchReport Pydantic model.

    Args:
        result: Dict from OrchestratorRunner.run() containing all pipeline output.

    Returns:
        A validated ResearchReport instance ready for API serialisation.
    """
    raw_metadata = result.get("report_metadata", {})
    metadata = ReportMetadata(
        word_count=raw_metadata.get("word_count", 0),
        source_count=raw_metadata.get("source_count", 0),
        section_count=raw_metadata.get("section_count", 0),
        generated_at=raw_metadata.get("generated_at", ""),
    )

    sources = _build_source_references(result.get("filtered_findings", []))

    return ResearchReport(
        task_id=result.get("task_id", ""),
        topic=result.get("topic", ""),
        status=result.get("status", "failed"),
        report_markdown=result.get("report_markdown", ""),
        metadata=metadata,
        key_insights=result.get("key_insights", []),
        contradictions=result.get("contradictions", []),
        sources=sources,
        latency_ms=result.get("latency_ms", 0.0),
    )


def _build_source_references(findings: list[dict]) -> list[SourceReference]:
    """Convert filtered findings dicts into typed SourceReference objects."""
    refs = []
    for i, finding in enumerate(findings, 1):
        refs.append(
            SourceReference(
                index=finding.get("source_index", i),
                title=finding.get("title", "Unknown Source"),
                url=finding.get("url", ""),
                reliability_score=finding.get("reliability", 0.0),
                relevance_score=finding.get("relevance", 0.0),
                combined_score=finding.get("combined", 0.0),
            )
        )
    return refs


def render_markdown_report(report: ResearchReport) -> str:
    """
    Return the report's Markdown string, optionally with a metadata header.

    Args:
        report: A fully populated ResearchReport instance.

    Returns:
        Markdown string suitable for writing to a .md file.
    """
    header_lines = [
        f"# Research Report: {report.topic}",
        "",
        f"> **Task ID:** `{report.task_id}`  ",
        f"> **Status:** {report.status}  ",
        f"> **Sources:** {report.metadata.source_count}  ",
        f"> **Words:** {report.metadata.word_count}  ",
        f"> **Generated:** {report.metadata.generated_at}",
        "",
        "---",
        "",
    ]
    return "\n".join(header_lines) + report.report_markdown
