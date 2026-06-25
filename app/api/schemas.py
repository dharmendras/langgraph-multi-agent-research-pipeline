"""Pydantic request and response schemas for the REST API."""

from pydantic import BaseModel, Field, field_validator


class ResearchRequest(BaseModel):
    """Incoming request body for the POST /research endpoint."""

    topic: str = Field(
        min_length=5,
        max_length=200,
        description="The research topic to investigate (5–200 characters).",
        examples=["AI agents in enterprise software 2025"],
    )

    @field_validator("topic")
    @classmethod
    def topic_not_blank(cls, v: str) -> str:
        """Reject topics that are pure whitespace even if they pass length check."""
        if not v.strip():
            raise ValueError("Topic must not be blank or whitespace-only.")
        return v.strip()


class SourceItem(BaseModel):
    """A single source reference in the research response."""

    index: int
    title: str
    url: str
    reliability_score: float
    relevance_score: float
    combined_score: float


class ReportMetadataSchema(BaseModel):
    """Metadata about the generated report."""

    word_count: int
    source_count: int
    section_count: int
    generated_at: str


class ResearchResponse(BaseModel):
    """Response body for POST /research — contains the full research result."""

    task_id: str = Field(description="UUID identifying this research task.")
    topic: str = Field(description="The topic that was researched.")
    status: str = Field(description="'completed' | 'failed'.")
    report: str = Field(description="Full research report in Markdown format.")
    report_metadata: ReportMetadataSchema = Field(
        description="Statistics about the generated report."
    )
    insights: list[str] = Field(
        default_factory=list,
        description="Key insights extracted by the AnalystAgent.",
    )
    contradictions: list[str] = Field(
        default_factory=list,
        description="Contradicting claims found across sources.",
    )
    sources: list[SourceItem] = Field(
        default_factory=list,
        description="Scored and cited sources used in the report.",
    )
    agent_trace: list[dict] = Field(
        default_factory=list,
        description="Full agent action trace for observability.",
    )
    errors: list[dict] = Field(
        default_factory=list,
        description="Any errors encountered during pipeline execution.",
    )
    latency_ms: float = Field(description="Total pipeline wall-clock time in ms.")


class TraceEvent(BaseModel):
    """A single agent trace event."""

    timestamp: str
    task_id: str = ""
    agent: str
    action: str
    input: str | None = None
    output: str | None = None
    latency_ms: float = 0.0


class TraceResponse(BaseModel):
    """Response body for GET /trace/{task_id}."""

    task_id: str
    event_count: int
    trace: list[dict]


class StatusResponse(BaseModel):
    """Response body for GET /status/{task_id}."""

    task_id: str
    status: str
    current_agent: str
    last_action: str | None = None
    event_count: int = 0
