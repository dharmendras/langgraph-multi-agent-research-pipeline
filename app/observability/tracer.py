"""Agent observability: structured trace recording and rich console output."""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.text import Text

from app.config import get_settings

logger = logging.getLogger(__name__)
console = Console()

# Color map per agent for rich terminal output
_AGENT_COLORS = {
    "ResearcherAgent": "cyan",
    "AnalystAgent": "yellow",
    "WriterAgent": "green",
    "Orchestrator": "magenta",
}


class AgentTracer:
    """
    Records per-task agent traces as JSONL files and prints live colored
    events to the terminal so users can watch the pipeline execute.

    Each trace line is a self-contained JSON object that can be replayed
    independently of the running application — critical for offline debugging.
    """

    def __init__(self) -> None:
        """Resolve the trace directory from settings and ensure it exists."""
        settings = get_settings()
        self.trace_dir = Path(settings.trace_dir)
        self.trace_dir.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        task_id: str,
        agent_name: str,
        action: str,
        input_summary: str | None,
        output_summary: str | None,
        latency_ms: float = 0.0,
    ) -> dict:
        """
        Append a structured trace event to the task's JSONL file.

        Args:
            task_id:        UUID of the current research task.
            agent_name:     Human-readable agent name (e.g. 'ResearcherAgent').
            action:         Short action identifier (e.g. 'search_started').
            input_summary:  Brief description of what the agent received.
            output_summary: Brief description of what the agent produced.
            latency_ms:     Wall-clock duration of this action in milliseconds.

        Returns:
            The trace event dict that was written.
        """
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "task_id": task_id,
            "agent": agent_name,
            "action": action,
            "input": input_summary,
            "output": output_summary,
            "latency_ms": round(latency_ms, 2),
        }

        trace_path = self.trace_dir / f"{task_id}.jsonl"
        try:
            with open(trace_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(event) + "\n")
        except OSError as exc:
            logger.error("Failed to write trace event: %s", exc)

        self.print_live_trace(event)
        return event

    def load_trace(self, task_id: str) -> list[dict]:
        """
        Read and parse the JSONL trace file for a given task.

        Args:
            task_id: UUID of the task whose trace to load.

        Returns:
            List of trace event dicts in chronological order.

        Raises:
            FileNotFoundError: If no trace file exists for the given task_id.
        """
        trace_path = self.trace_dir / f"{task_id}.jsonl"
        if not trace_path.exists():
            raise FileNotFoundError(f"No trace found for task_id: {task_id}")

        events = []
        with open(trace_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        events.append(json.loads(line))
                    except json.JSONDecodeError as exc:
                        logger.warning("Skipping malformed trace line: %s", exc)
        return events

    def print_live_trace(self, event: dict) -> None:
        """
        Print a single trace event to the terminal using rich color formatting.

        Example output:
            [14:23:01] [ResearcherAgent] ▶ search_started — Searching: "AI chip market"
            [14:23:03] [ResearcherAgent] ✓ search_complete — Found 5 results
        """
        try:
            ts_raw = event.get("timestamp", "")
            # Extract HH:MM:SS from ISO timestamp
            ts = ts_raw[11:19] if len(ts_raw) >= 19 else ts_raw

            agent = event.get("agent", "Unknown")
            action = event.get("action", "")
            output = event.get("output") or event.get("input") or ""
            latency = event.get("latency_ms", 0.0)

            color = _AGENT_COLORS.get(agent, "white")
            is_complete = action.endswith("_complete") or action.endswith("_done")
            symbol = "✓" if is_complete else "▶"

            latency_str = f"  ({latency:.0f}ms)" if latency > 0 else ""

            line = Text()
            line.append(f"[{ts}] ", style="dim white")
            line.append(f"[{agent}]", style=f"bold {color}")
            line.append(f" {symbol} ", style="bold white")
            line.append(action, style="white")
            if output:
                line.append(f" — {output}", style="dim white")
            if latency_str:
                line.append(latency_str, style="dim cyan")

            console.print(line)
        except Exception:
            # Observability must never crash the agent pipeline
            pass
