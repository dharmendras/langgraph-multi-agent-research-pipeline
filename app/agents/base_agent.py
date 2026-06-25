"""Abstract base class that all pipeline agents inherit from."""

import logging
import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone

from app.llm.groq_client import GroqLLMClient
from app.state.research_state import ResearchState

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """
    Contract that every agent in the orchestration pipeline must honour.

    Agents inherit _log_action and _handle_error so the observability and
    error-handling behaviour is consistent across the entire pipeline.
    All agents communicate exclusively through the shared ResearchState —
    they never call each other's methods directly.
    """

    def __init__(self, name: str, llm_client: GroqLLMClient) -> None:
        """
        Initialise the agent with an identity and an LLM client.

        Args:
            name:       Human-readable name used in traces (e.g. 'ResearcherAgent').
            llm_client: Shared GroqLLMClient instance.
        """
        self.name = name
        self.llm = llm_client
        self.logger = logging.getLogger(f"agent.{name}")

    @abstractmethod
    def run(self, state: ResearchState) -> ResearchState:
        """
        Execute the agent's logic against the current pipeline state.

        Args:
            state: The full current pipeline state (read any field, write own fields only).

        Returns:
            Updated pipeline state with this agent's output fields populated.
        """

    def _log_action(
        self,
        state: ResearchState,
        action: str,
        input_summary: str | None = None,
        output_summary: str | None = None,
        latency_ms: float = 0.0,
    ) -> ResearchState:
        """
        Append a trace event to state['agent_trace'] and log to console.

        Args:
            state:          Current pipeline state.
            action:         Short action name (e.g. 'search_started').
            input_summary:  What the agent received for this action.
            output_summary: What the agent produced in this action.
            latency_ms:     Duration of this action in milliseconds.

        Returns:
            State with the new trace event appended.
        """
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "task_id": state.get("task_id", ""),
            "agent": self.name,
            "action": action,
            "input": input_summary,
            "output": output_summary,
            "latency_ms": round(latency_ms, 2),
        }

        trace = list(state.get("agent_trace", []))
        trace.append(event)
        state["agent_trace"] = trace

        self.logger.info(
            "[%s] %s | in=%s | out=%s | %.0fms",
            self.name,
            action,
            input_summary or "-",
            output_summary or "-",
            latency_ms,
        )
        return state

    def _handle_error(
        self, state: ResearchState, error: Exception, action: str = "unknown"
    ) -> ResearchState:
        """
        Record a non-fatal error in state['errors'] without raising.

        Agents that encounter recoverable errors call this method and continue.
        The conditional edge logic in the orchestrator decides whether to abort
        the pipeline based on the contents of state['errors'].

        Args:
            state:  Current pipeline state.
            error:  The exception that was caught.
            action: The action that was running when the error occurred.

        Returns:
            State with the error appended to state['errors'].
        """
        error_record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "agent": self.name,
            "action": action,
            "error": str(error),
            "error_type": type(error).__name__,
        }

        errors = list(state.get("errors", []))
        errors.append(error_record)
        state["errors"] = errors

        self.logger.error(
            "[%s] Error in %s: %s — %s",
            self.name,
            action,
            type(error).__name__,
            error,
        )
        return state

    @staticmethod
    def _elapsed_ms(start: float) -> float:
        """Return milliseconds elapsed since `start` (from time.perf_counter())."""
        return round((time.perf_counter() - start) * 1000.0, 2)
