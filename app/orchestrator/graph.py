"""LangGraph StateGraph definition — wires agents into the pipeline."""

import logging

from langgraph.graph import END, StateGraph

from app.agents.analyst_agent import AnalystAgent
from app.agents.researcher_agent import ResearcherAgent
from app.agents.writer_agent import WriterAgent
from app.llm.groq_client import GroqLLMClient
from app.orchestrator.conditions import check_analyst_output, check_researcher_output
from app.state.research_state import ResearchState

logger = logging.getLogger(__name__)


def build_graph() -> object:
    """
    Construct and compile the three-node agent pipeline.

    Graph topology:
        researcher ──(conditional)──> analyst ──(conditional)──> writer ──> END
                  └─── failed ──> END           └─── failed ──> END

    Each node is a thin wrapper that calls the corresponding agent's run()
    method and catches any uncaught exceptions, ensuring the graph always
    terminates cleanly regardless of individual agent failures.

    Returns:
        A compiled LangGraph CompiledGraph ready for .invoke() calls.
    """
    llm_client = GroqLLMClient()

    researcher = ResearcherAgent(llm_client=llm_client)
    analyst = AnalystAgent(llm_client=llm_client)
    writer = WriterAgent(llm_client=llm_client)

    def researcher_node(state: ResearchState) -> dict:
        """LangGraph node wrapping ResearcherAgent.run()."""
        try:
            updated = researcher.run(state)
            return dict(updated)
        except Exception as exc:
            logger.error("Unhandled exception in researcher_node: %s", exc)
            errors = list(state.get("errors", []))
            errors.append({
                "agent": "ResearcherAgent",
                "action": "run",
                "error": str(exc),
                "error_type": type(exc).__name__,
            })
            return {"errors": errors, "status": "failed", "current_agent": "researcher"}

    def analyst_node(state: ResearchState) -> dict:
        """LangGraph node wrapping AnalystAgent.run()."""
        try:
            updated = analyst.run(state)
            return dict(updated)
        except Exception as exc:
            logger.error("Unhandled exception in analyst_node: %s", exc)
            errors = list(state.get("errors", []))
            errors.append({
                "agent": "AnalystAgent",
                "action": "run",
                "error": str(exc),
                "error_type": type(exc).__name__,
            })
            return {"errors": errors, "status": "failed", "current_agent": "analyst"}

    def writer_node(state: ResearchState) -> dict:
        """LangGraph node wrapping WriterAgent.run()."""
        try:
            updated = writer.run(state)
            return dict(updated)
        except Exception as exc:
            logger.error("Unhandled exception in writer_node: %s", exc)
            errors = list(state.get("errors", []))
            errors.append({
                "agent": "WriterAgent",
                "action": "run",
                "error": str(exc),
                "error_type": type(exc).__name__,
            })
            return {
                "errors": errors,
                "status": "failed",
                "current_agent": "writer",
                "report_markdown": "",
            }

    graph = StateGraph(ResearchState)

    graph.add_node("researcher", researcher_node)
    graph.add_node("analyst", analyst_node)
    graph.add_node("writer", writer_node)

    graph.set_entry_point("researcher")

    graph.add_conditional_edges(
        "researcher",
        check_researcher_output,
        {"continue": "analyst", "failed": END},
    )
    graph.add_conditional_edges(
        "analyst",
        check_analyst_output,
        {"continue": "writer", "failed": END},
    )
    graph.add_edge("writer", END)

    return graph.compile()
