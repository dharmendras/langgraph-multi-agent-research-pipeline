"""OrchestratorRunner — entry point for executing the agent pipeline."""

import json
import logging
import time
from pathlib import Path
from uuid import uuid4

from app.config import get_settings
from app.observability.tracer import AgentTracer
from app.orchestrator.graph import build_graph
from app.state.research_state import ResearchState

logger = logging.getLogger(__name__)


class OrchestratorRunner:
    """
    High-level runner that initialises the LangGraph pipeline and provides
    clean run() and get_trace() methods for the API layer to consume.

    The runner is instantiated once at application startup (FastAPI lifespan)
    and reused for all requests to avoid rebuilding the graph on every call.
    """

    def __init__(self) -> None:
        """Build the compiled graph and initialise supporting components."""
        settings = get_settings()
        self._graph = build_graph()
        self._tracer = AgentTracer()
        self._report_dir = Path(settings.report_dir)
        self._report_dir.mkdir(parents=True, exist_ok=True)
        logger.info("OrchestratorRunner initialised — graph compiled, directories ready")

    def run(self, topic: str) -> dict:
        """
        Execute the full researcher → analyst → writer pipeline for a topic.

        Creates a unique task_id, invokes the graph, persists the trace and
        report to disk, and returns a comprehensive result dict.

        Args:
            topic: The research topic string provided by the user.

        Returns:
            Dict containing task_id, status, report_markdown, key_insights,
            filtered_findings, agent_trace, errors, and latency_ms.

        Raises:
            Does not raise — all failures are captured in the returned dict.
        """
        task_id = str(uuid4())
        wall_start = time.perf_counter()

        logger.info("Starting research task task_id=%s topic=%r", task_id, topic)

        initial_state: ResearchState = {
            "topic": topic,
            "task_id": task_id,
            "raw_search_results": [],
            "extracted_findings": [],
            "scored_findings": [],
            "filtered_findings": [],
            "key_insights": [],
            "contradictions": [],
            "report_markdown": "",
            "report_metadata": {},
            "current_agent": "researcher",
            "agent_trace": [],
            "errors": [],
            "status": "running",
        }

        try:
            final_state = self._graph.invoke(initial_state)
        except Exception as exc:
            logger.error("Graph invocation failed for task_id=%s: %s", task_id, exc)
            initial_state["status"] = "failed"
            initial_state["errors"].append({
                "agent": "Orchestrator",
                "action": "graph_invoke",
                "error": str(exc),
                "error_type": type(exc).__name__,
            })
            final_state = initial_state

        wall_ms = round((time.perf_counter() - wall_start) * 1000.0, 2)

        # Ensure status is set if graph exited early without setting it
        if final_state.get("status") == "running":
            final_state["status"] = "failed"

        # Persist trace and report
        self._save_trace(task_id, final_state.get("agent_trace", []))
        self._save_report(task_id, final_state.get("report_markdown", ""), topic)

        result = {
            "task_id": task_id,
            "topic": topic,
            "status": final_state.get("status", "failed"),
            "report_markdown": final_state.get("report_markdown", ""),
            "report_metadata": final_state.get("report_metadata", {}),
            "key_insights": final_state.get("key_insights", []),
            "contradictions": final_state.get("contradictions", []),
            "filtered_findings": final_state.get("filtered_findings", []),
            "agent_trace": final_state.get("agent_trace", []),
            "errors": final_state.get("errors", []),
            "latency_ms": wall_ms,
        }

        logger.info(
            "Research task complete task_id=%s status=%s latency=%.0fms",
            task_id,
            result["status"],
            wall_ms,
        )
        return result

    def get_trace(self, task_id: str) -> list[dict]:
        """
        Load the agent trace for a completed task from disk.

        Args:
            task_id: UUID of the task.

        Returns:
            List of trace event dicts.

        Raises:
            FileNotFoundError: If no trace file exists for the given task_id.
        """
        return self._tracer.load_trace(task_id)

    def _save_trace(self, task_id: str, trace: list[dict]) -> None:
        """Write the final agent_trace list to the task's JSONL trace file."""
        trace_path = Path(get_settings().trace_dir) / f"{task_id}.jsonl"
        trace_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(trace_path, "w", encoding="utf-8") as fh:
                for event in trace:
                    fh.write(json.dumps(event) + "\n")
        except OSError as exc:
            logger.error("Failed to save trace for task_id=%s: %s", task_id, exc)

    def _save_report(self, task_id: str, report: str, topic: str) -> None:
        """Write the Markdown report to the reports directory."""
        if not report:
            return
        report_path = self._report_dir / f"{task_id}.md"
        try:
            header = f"<!-- task_id: {task_id} | topic: {topic} -->\n\n"
            report_path.write_text(header + report, encoding="utf-8")
        except OSError as exc:
            logger.error("Failed to save report for task_id=%s: %s", task_id, exc)
