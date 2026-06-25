"""ResearcherAgent — searches the web and extracts key sentences per source."""

import time

from app.agents.base_agent import BaseAgent
from app.llm.groq_client import GroqLLMClient
from app.state.research_state import ResearchState
from app.tools.search_tool import SearchTool
from app.tools.text_extractor import TextExtractor


class ResearcherAgent(BaseAgent):
    """
    First agent in the pipeline.

    Responsibilities:
      1. Query DuckDuckGo for the research topic.
      2. Extract key sentences from each result snippet.
      3. Populate raw_search_results and extracted_findings in state.
      4. Hand off to AnalystAgent by setting current_agent = 'analyst'.

    This agent owns: raw_search_results, extracted_findings.
    It never modifies analyst or writer output fields.
    """

    def __init__(self, llm_client: GroqLLMClient) -> None:
        """Initialise with shared LLM client and instantiate stateless tools."""
        super().__init__("ResearcherAgent", llm_client)
        self._search = SearchTool()
        self._extractor = TextExtractor()

    def run(self, state: ResearchState) -> ResearchState:
        """
        Execute web search and key-sentence extraction for the research topic.

        Args:
            state: Pipeline state with 'topic' and 'task_id' populated.

        Returns:
            State updated with raw_search_results, extracted_findings,
            current_agent set to 'analyst', and trace events appended.
        """
        topic = state.get("topic", "")
        max_results = 5

        # ── Step 1: announce start ────────────────────────────────────────────
        state = self._log_action(
            state,
            action="researcher_started",
            input_summary=f"topic={topic!r}",
        )

        # ── Step 2: web search ────────────────────────────────────────────────
        search_start = time.perf_counter()
        try:
            raw_results = self._search.search(topic, max_results=max_results)
        except Exception as exc:
            state = self._handle_error(state, exc, action="search")
            raw_results = []

        search_ms = self._elapsed_ms(search_start)
        state["raw_search_results"] = raw_results

        state = self._log_action(
            state,
            action="search_complete",
            input_summary=f"query={topic!r}",
            output_summary=f"{len(raw_results)} results found",
            latency_ms=search_ms,
        )

        if not raw_results:
            self.logger.warning(
                "ResearcherAgent: no search results for topic=%r — proceeding with empty findings",
                topic,
            )

        # ── Step 3: extract key sentences per result ──────────────────────────
        extract_start = time.perf_counter()
        extracted_findings = []

        for result in raw_results:
            snippet = result.get("snippet", "")
            title = result.get("title", "")
            url = result.get("url", "")

            combined_text = f"{title}. {snippet}"
            try:
                sentences = self._extractor.extract_key_sentences(
                    combined_text, max_sentences=5
                )
            except Exception as exc:
                state = self._handle_error(state, exc, action="extract_sentences")
                sentences = []

            if sentences:
                extracted_findings.append(
                    {
                        "url": url,
                        "title": title,
                        "sentences": sentences,
                        "source_index": len(extracted_findings) + 1,
                    }
                )

        extract_ms = self._elapsed_ms(extract_start)
        state["extracted_findings"] = extracted_findings

        state = self._log_action(
            state,
            action="extraction_complete",
            input_summary=f"{len(raw_results)} results",
            output_summary=(
                f"{len(extracted_findings)} findings extracted from {len(raw_results)} sources"
            ),
            latency_ms=extract_ms,
        )

        # ── Step 4: hand off ──────────────────────────────────────────────────
        state["current_agent"] = "analyst"
        state = self._log_action(
            state,
            action="researcher_complete",
            output_summary=(
                f"extracted {len(extracted_findings)} findings — handing off to analyst"
            ),
        )

        return state
