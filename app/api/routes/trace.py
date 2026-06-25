"""GET /trace/{task_id} — retrieve the agent execution trace for a task."""

import logging

from fastapi import APIRouter, HTTPException, Request

from app.api.schemas import TraceResponse

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get(
    "/trace/{task_id}",
    response_model=TraceResponse,
    summary="Retrieve agent execution trace",
    description=(
        "Returns the full chronological trace of agent actions for a completed "
        "research task. Useful for debugging, auditing, and replay."
    ),
)
def get_trace(task_id: str, request: Request) -> TraceResponse:
    """
    Load and return the JSONL trace for the specified task_id.

    Args:
        task_id: UUID of the research task.
        request: FastAPI request (used to access runner from app state).

    Returns:
        TraceResponse with the full event list.

    Raises:
        HTTPException 404: If no trace file exists for the given task_id.
        HTTPException 400: If task_id is empty or obviously invalid.
    """
    if not task_id or not task_id.strip():
        raise HTTPException(status_code=400, detail="task_id must not be empty.")

    runner = request.app.state.runner

    try:
        trace = runner.get_trace(task_id)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=f"No trace found for task_id: {task_id}",
        )
    except Exception as exc:
        logger.error("Failed to load trace for task_id=%s: %s", task_id, exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load trace: {exc}",
        ) from exc

    return TraceResponse(
        task_id=task_id,
        event_count=len(trace),
        trace=trace,
    )
