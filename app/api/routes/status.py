"""GET /status/{task_id} — lightweight status check for a research task."""

import logging

from fastapi import APIRouter, HTTPException, Request

from app.api.schemas import StatusResponse

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get(
    "/status/{task_id}",
    response_model=StatusResponse,
    summary="Get research task status",
    description=(
        "Returns the current status of a research task derived from the last "
        "event in its trace file. Use this for lightweight polling."
    ),
)
def get_status(task_id: str, request: Request) -> StatusResponse:
    """
    Derive task status from the last trace event.

    Args:
        task_id: UUID of the research task.
        request: FastAPI request (used to access runner from app state).

    Returns:
        StatusResponse with status, current_agent, and last_action.

    Raises:
        HTTPException 404: If no trace file exists for the given task_id.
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
        logger.error("Status check failed for task_id=%s: %s", task_id, exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load status: {exc}",
        ) from exc

    if not trace:
        return StatusResponse(
            task_id=task_id,
            status="unknown",
            current_agent="unknown",
            last_action=None,
            event_count=0,
        )

    last_event = trace[-1]
    current_agent = last_event.get("agent", "unknown")

    # Infer overall status from the last action seen
    last_action = last_event.get("action", "")
    if last_action == "writer_complete":
        status = "completed"
    elif "failed" in last_action or "error" in last_action.lower():
        status = "failed"
    else:
        status = "running"

    return StatusResponse(
        task_id=task_id,
        status=status,
        current_agent=current_agent,
        last_action=last_action,
        event_count=len(trace),
    )
