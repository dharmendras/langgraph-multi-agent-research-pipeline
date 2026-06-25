"""WriterAgent — composes the final structured research report in Markdown."""

import time
from datetime import datetime, timezone

from app.agents.base_agent import BaseAgent
from app.llm.groq_client import GroqLLMClient
from app.state.research_state import ResearchState


class WriterAgent(BaseAgent):
    """
    Third and final agent in the pipeline.

    Responsibilities:
      1. Build a structured prompt from analyst outputs.
      2. Call the LLM to compose a professional Markdown research report.
      3. Compute report metadata (word count, source count, section count).
      4. Populate report_markdown and report_metadata in state.
      5. Set status = 'completed'.

    This agent owns: report_markdown, report_metadata, status.
    """

    _SYSTEM_PROMPT = (
        "You are a professional research report writer for an enterprise intelligence platform. "
        "Write structured, factual, well-organized reports. "
        "Use only the provided findings and insights — never fabricate information. "
        "Cite sources by their bracketed number [1], [2], etc. "
        "If the findings are insufficient for a full report, say so explicitly "
        "in the Executive Summary rather than padding with invented content. "
        "Write in clear, professional British English."
    )

    _SECTIONS = [
        "## Executive Summary",
        "## Key Findings",
        "## Analysis",
        "## Contradictions & Caveats",
        "## Sources",
    ]

    def __init__(self, llm_client: GroqLLMClient) -> None:
        """Initialise with shared LLM client."""
        super().__init__("WriterAgent", llm_client)

    def run(self, state: ResearchState) -> ResearchState:
        """
        Compose the final research report from analyst outputs.

        Args:
            state: Pipeline state with filtered_findings, key_insights,
                   and contradictions populated by AnalystAgent.

        Returns:
            State updated with report_markdown, report_metadata,
            status set to 'completed', and trace events appended.
        """
        topic = state.get("topic", "")
        filtered_findings = state.get("filtered_findings", [])
        key_insights = state.get("key_insights", [])
        contradictions = state.get("contradictions", [])

        state = self._log_action(
            state,
            action="writer_started",
            input_summary=(
                f"topic={topic!r}, "
                f"{len(filtered_findings)} findings, "
                f"{len(key_insights)} insights"
            ),
        )

        # ── Step 1: build the report via LLM ─────────────────────────────────
        compose_start = time.perf_counter()
        report_markdown = self._compose_report(
            topic, filtered_findings, key_insights, contradictions, state
        )
        compose_ms = self._elapsed_ms(compose_start)

        state["report_markdown"] = report_markdown

        # ── Step 2: compute metadata ──────────────────────────────────────────
        metadata = self._compute_metadata(report_markdown, filtered_findings)
        state["report_metadata"] = metadata

        state = self._log_action(
            state,
            action="report_composed",
            input_summary=f"{len(filtered_findings)} sources",
            output_summary=(
                f"report generated: {metadata['word_count']} words, "
                f"{metadata['source_count']} sources, "
                f"{metadata['section_count']} sections"
            ),
            latency_ms=compose_ms,
        )

        # ── Step 3: finalise ──────────────────────────────────────────────────
        state["status"] = "completed"
        state = self._log_action(
            state,
            action="writer_complete",
            output_summary=(
                f"pipeline complete — {metadata['word_count']} words, "
                f"{metadata['source_count']} sources"
            ),
        )

        return state

    def _compose_report(
        self,
        topic: str,
        findings: list[dict],
        insights: list[str],
        contradictions: list[str],
        state: ResearchState,
    ) -> str:
        """Build the LLM prompt and invoke the model to produce the report."""
        insights_block = "\n".join(
            f"{i}. {insight}" for i, insight in enumerate(insights, 1)
        )

        findings_block = "\n\n".join(
            f"[{f.get('source_index', i)}] {f.get('title', 'Source')}\n"
            f"URL: {f.get('url', 'N/A')}\n"
            + " ".join(f.get("sentences", []))
            for i, f in enumerate(findings, 1)
        )

        if contradictions:
            contradictions_block = "\n".join(
                f"- {c}" for c in contradictions
            )
        else:
            contradictions_block = "None identified across the retrieved sources."

        user_prompt = f"""Write a professional research report on: {topic}

Key Insights:
{insights_block}

Supporting Findings:
{findings_block}

Contradictions to Note:
{contradictions_block}

Format the report with exactly these sections:
## Executive Summary
## Key Findings
## Analysis
## Contradictions & Caveats
## Sources

In the Sources section, list each source as:
[N] Title — URL
"""

        try:
            return self.llm.generate_structured(
                system_prompt=self._SYSTEM_PROMPT,
                user_prompt=user_prompt,
                output_format="A structured Markdown research report with the five specified sections.",
            )
        except Exception as exc:
            state = self._handle_error(state, exc, action="compose_report")
            return self._fallback_report(topic, insights, findings)

    @staticmethod
    def _fallback_report(
        topic: str, insights: list[str], findings: list[dict]
    ) -> str:
        """Generate a minimal report from state data when the LLM call fails."""
        lines = [
            f"# Research Report: {topic}",
            "",
            "## Executive Summary",
            "LLM report generation failed. This is a minimal fallback report compiled directly from extracted findings.",
            "",
            "## Key Findings",
        ]
        for i, insight in enumerate(insights, 1):
            lines.append(f"{i}. {insight}")
        lines.append("")
        lines.append("## Sources")
        for f in findings:
            lines.append(f"- {f.get('title', 'Unknown')} — {f.get('url', '')}")
        return "\n".join(lines)

    @staticmethod
    def _compute_metadata(report: str, findings: list[dict]) -> dict:
        """Compute summary statistics for the generated report."""
        words = report.split()
        sections = [line for line in report.splitlines() if line.startswith("## ")]
        return {
            "word_count": len(words),
            "source_count": len(findings),
            "section_count": len(sections),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
