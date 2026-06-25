"""AnalystAgent — scores, filters, and derives structured insights from findings."""

import re
import time

from app.agents.base_agent import BaseAgent
from app.llm.groq_client import GroqLLMClient
from app.state.research_state import ResearchState
from app.tools.scorer import Scorer


class AnalystAgent(BaseAgent):
    """
    Second agent in the pipeline.

    Responsibilities:
      1. Score every extracted finding on reliability and relevance.
      2. Filter findings below the quality threshold (combined_score < 0.40).
      3. Ask the LLM to extract exactly 5 key insights.
      4. Ask the LLM to identify contradictions across sources.
      5. Hand off to WriterAgent by setting current_agent = 'writer'.

    This agent owns: scored_findings, filtered_findings, key_insights, contradictions.
    """

    SCORE_THRESHOLD = 0.40

    _INSIGHT_SYSTEM = (
        "You are a rigorous research analyst. Extract key insights from the provided "
        "findings. Be specific, factual, and concise. Do not fabricate information. "
        "If the findings are sparse, extract fewer insights rather than inventing ones."
    )

    _CONTRADICTION_SYSTEM = (
        "You are a research analyst reviewing multiple sources for consistency. "
        "Identify genuinely conflicting claims — where two sources make opposing "
        "factual statements about the same subject. Do not flag differences in emphasis."
    )

    def __init__(self, llm_client: GroqLLMClient) -> None:
        """Initialise with shared LLM client and stateless scorer."""
        super().__init__("AnalystAgent", llm_client)
        self._scorer = Scorer()

    def run(self, state: ResearchState) -> ResearchState:
        """
        Score findings, filter by quality, extract insights and contradictions.

        Args:
            state: Pipeline state with extracted_findings populated by ResearcherAgent.

        Returns:
            State updated with scored_findings, filtered_findings, key_insights,
            contradictions, current_agent set to 'writer', and trace events appended.
        """
        findings = state.get("extracted_findings", [])
        topic = state.get("topic", "")

        state = self._log_action(
            state,
            action="analyst_started",
            input_summary=f"{len(findings)} findings to evaluate for topic={topic!r}",
        )

        # ── Step 1: score all findings ────────────────────────────────────────
        score_start = time.perf_counter()
        scored = []
        for finding in findings:
            try:
                scores = self._scorer.score(finding, topic)
                scored.append({**finding, **scores})
            except Exception as exc:
                state = self._handle_error(state, exc, action="score_finding")
                scored.append({**finding, "reliability": 0.5, "relevance": 0.0, "combined": 0.2})

        score_ms = self._elapsed_ms(score_start)
        state["scored_findings"] = scored

        state = self._log_action(
            state,
            action="scoring_complete",
            input_summary=f"{len(findings)} findings",
            output_summary=f"scored {len(scored)} findings",
            latency_ms=score_ms,
        )

        # ── Step 2: filter by threshold ───────────────────────────────────────
        filtered = [f for f in scored if f.get("combined", 0) >= self.SCORE_THRESHOLD]
        state["filtered_findings"] = filtered

        state = self._log_action(
            state,
            action="filtering_complete",
            input_summary=f"threshold={self.SCORE_THRESHOLD}",
            output_summary=(
                f"{len(scored)} → {len(filtered)} findings passed threshold"
            ),
        )

        # ── Step 3: extract key insights via LLM ─────────────────────────────
        insights_start = time.perf_counter()
        key_insights = self._extract_insights(filtered, topic, state)
        insights_ms = self._elapsed_ms(insights_start)
        state["key_insights"] = key_insights

        state = self._log_action(
            state,
            action="insights_extracted",
            input_summary=f"{len(filtered)} filtered findings",
            output_summary=f"{len(key_insights)} key insights extracted",
            latency_ms=insights_ms,
        )

        # ── Step 4: identify contradictions via LLM ───────────────────────────
        contra_start = time.perf_counter()
        contradictions = self._extract_contradictions(filtered, topic, state)
        contra_ms = self._elapsed_ms(contra_start)
        state["contradictions"] = contradictions

        state = self._log_action(
            state,
            action="contradictions_identified",
            input_summary=f"{len(filtered)} filtered findings",
            output_summary=f"{len(contradictions)} contradictions found",
            latency_ms=contra_ms,
        )

        # ── Step 5: hand off ──────────────────────────────────────────────────
        state["current_agent"] = "writer"
        state = self._log_action(
            state,
            action="analyst_complete",
            output_summary=(
                f"{len(key_insights)} insights, {len(contradictions)} contradictions "
                "— handing off to writer"
            ),
        )

        return state

    def _extract_insights(
        self, findings: list[dict], topic: str, state: ResearchState
    ) -> list[str]:
        """Ask the LLM to extract exactly 5 key insights from filtered findings."""
        if not findings:
            return ["Insufficient data to extract insights for this topic."]

        findings_text = self._format_findings_for_llm(findings)
        user_prompt = (
            f"From these findings about '{topic}', extract exactly 5 key insights "
            f"as a numbered list. Be specific and factual.\n\n{findings_text}"
        )

        try:
            raw = self.llm.generate_structured(
                system_prompt=self._INSIGHT_SYSTEM,
                user_prompt=user_prompt,
                output_format="A numbered list: 1. insight one 2. insight two ...",
            )
            return self._parse_numbered_list(raw)
        except Exception as exc:
            state = self._handle_error(state, exc, action="extract_insights")
            return ["Analysis unavailable due to LLM error."]

    def _extract_contradictions(
        self, findings: list[dict], topic: str, state: ResearchState
    ) -> list[str]:
        """Ask the LLM to identify contradicting claims across sources."""
        if len(findings) < 2:
            return []

        findings_text = self._format_findings_for_llm(findings)
        user_prompt = (
            f"Review these findings about '{topic}'. "
            "Identify any contradicting claims between sources. "
            "List each contradiction in one sentence. "
            f"If none, respond exactly: NONE\n\n{findings_text}"
        )

        try:
            raw = self.llm.generate_structured(
                system_prompt=self._CONTRADICTION_SYSTEM,
                user_prompt=user_prompt,
                output_format=(
                    "A numbered list of contradictions, or the single word NONE"
                ),
            )
            if raw.strip().upper() == "NONE":
                return []
            return self._parse_numbered_list(raw)
        except Exception as exc:
            state = self._handle_error(state, exc, action="extract_contradictions")
            return []

    @staticmethod
    def _format_findings_for_llm(findings: list[dict]) -> str:
        """Render findings as a readable block for LLM prompts."""
        lines = []
        for i, f in enumerate(findings, 1):
            title = f.get("title", "Untitled")
            url = f.get("url", "")
            sentences = " ".join(f.get("sentences", []))
            score = f.get("combined", 0)
            lines.append(
                f"[{i}] {title} (score={score:.2f})\nURL: {url}\n{sentences}"
            )
        return "\n\n".join(lines)

    @staticmethod
    def _parse_numbered_list(text: str) -> list[str]:
        """
        Parse a numbered list from LLM output into a Python list.

        Handles formats like:
          1. Item one
          2. Item two
        or inline: "1. Item one 2. Item two"
        """
        # Strip markdown code fences if present
        text = re.sub(r"```[a-z]*\n?", "", text).strip()

        # Match lines starting with number + period/parenthesis
        pattern = re.compile(r"^\s*\d+[.)]\s+(.+)", re.MULTILINE)
        matches = pattern.findall(text)

        if matches:
            return [m.strip() for m in matches if m.strip()]

        # Fallback: split by newline and clean up
        lines = [
            line.strip()
            for line in text.splitlines()
            if line.strip() and not line.strip().isdigit()
        ]
        return lines[:10]  # safety cap
