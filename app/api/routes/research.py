"""POST /research — kick off a new research pipeline run."""

import logging

from fastapi import APIRouter, HTTPException, Request

from app.api.schemas import (
    ReportMetadataSchema,
    ResearchRequest,
    ResearchResponse,
    SourceItem,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post(
    "/research",
    response_model=ResearchResponse,
    summary="Run a multi-agent research pipeline",
    description=(
        "Accepts a research topic, executes the Researcher → Analyst → Writer "
        "pipeline, and returns the full structured research report."
    ),
)
def run_research(request: Request, body: ResearchRequest) -> ResearchResponse:
    """
    Execute the full three-agent research pipeline for the provided topic.

    The endpoint is synchronous — it blocks until the pipeline completes.
    For long-running topics, consider adding a background task queue (see
    docs/PRODUCTION_NOTES.md for the Redis async pattern).

    Args:
        request: FastAPI request object (used to access app state).
        body:    Validated research request containing the topic.

    Returns:
        ResearchResponse with report, insights, sources, and trace.

    Raises:
        HTTPException 500: If the orchestrator encounters an unrecoverable error.
    """
    runner = request.app.state.runner

    try:
        result = runner.run(body.topic)
    except Exception as exc:
        logger.error("Orchestrator failed for topic=%r: %s", body.topic, exc)
        raise HTTPException(
            status_code=500,
            detail=f"Research pipeline failed: {exc}",
        ) from exc

    # Build source items from filtered findings
    sources = [
        SourceItem(
            index=f.get("source_index", i + 1),
            title=f.get("title", "Unknown"),
            url=f.get("url", ""),
            reliability_score=f.get("reliability", 0.0),
            relevance_score=f.get("relevance", 0.0),
            combined_score=f.get("combined", 0.0),
        )
        for i, f in enumerate(result.get("filtered_findings", []))
    ]

    raw_meta = result.get("report_metadata", {})
    metadata = ReportMetadataSchema(
        word_count=raw_meta.get("word_count", 0),
        source_count=raw_meta.get("source_count", 0),
        section_count=raw_meta.get("section_count", 0),
        generated_at=raw_meta.get("generated_at", ""),
    )

    return ResearchResponse(
        task_id=result["task_id"],
        topic=result.get("topic", body.topic),
        status=result.get("status", "failed"),
        report=result.get("report_markdown", ""),
        report_metadata=metadata,
        insights=result.get("key_insights", []),
        contradictions=result.get("contradictions", []),
        sources=sources,
        agent_trace=result.get("agent_trace", []),
        errors=result.get("errors", []),
        latency_ms=result.get("latency_ms", 0.0),
    )
