"""Pydantic models representing the structured output of the research pipeline."""

from datetime import datetime

from pydantic import BaseModel, Field


class SourceReference(BaseModel):
    """A single cited source from the research pipeline."""

    index: int = Field(description="Citation number used in the report body [N].")
    title: str = Field(description="Page or article title.")
    url: str = Field(description="Source URL.")
    reliability_score: float = Field(
        default=0.0, ge=0.0, le=1.0, description="Domain reliability score."
    )
    relevance_score: float = Field(
        default=0.0, ge=0.0, le=1.0, description="Topic relevance score."
    )
    combined_score: float = Field(
        default=0.0, ge=0.0, le=1.0, description="Weighted combined score."
    )


class ReportMetadata(BaseModel):
    """Statistical summary of a generated report."""

    word_count: int = Field(description="Number of words in the report body.")
    source_count: int = Field(description="Number of cited sources.")
    section_count: int = Field(description="Number of ## sections in the report.")
    generated_at: str = Field(
        default_factory=lambda: datetime.utcnow().isoformat(),
        description="ISO 8601 timestamp of report generation.",
    )


class ResearchReport(BaseModel):
    """Complete structured output of a finished research pipeline run."""

    task_id: str = Field(description="UUID of this research task.")
    topic: str = Field(description="The research topic that was investigated.")
    status: str = Field(description="Pipeline completion status.")
    report_markdown: str = Field(description="Full report in Markdown format.")
    metadata: ReportMetadata = Field(description="Report statistics.")
    key_insights: list[str] = Field(
        default_factory=list, description="Top insights extracted by the AnalystAgent."
    )
    contradictions: list[str] = Field(
        default_factory=list,
        description="Contradicting claims identified across sources.",
    )
    sources: list[SourceReference] = Field(
        default_factory=list, description="Scored and cited source references."
    )
    latency_ms: float = Field(
        default=0.0, description="Total pipeline wall-clock time in milliseconds."
    )
