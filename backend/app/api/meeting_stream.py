
"""
Server-Sent Events for Level 10 Meetings.

Clients subscribe once and receive periodic refresh signals.

The stream does not mutate meeting data or contain private
meeting details. Clients fetch authoritative state through
the existing authenticated REST endpoints.

This design works across multiple FastAPI workers without
requiring a process-local event broadcaster.
"""

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.api.dependencies import ReadableTeam


router = APIRouter(
    prefix="/api/teams/{team_id}/meetings",
    tags=["Meeting Real-Time"],
)

# Approximately one refresh notification per second.
REFRESH_INTERVAL_SECONDS = 1.0

# Tell the browser how long to wait before reconnecting.
RECONNECT_DELAY_MS = 1000


async def meeting_event_generator(
    request: Request,
) -> AsyncIterator[str]:
    """
    Generate an SSE stream for an authorized client.

    Browser EventSource automatically reconnects when the
    connection drops.

    We send no database objects in the stream. Instead,
    the frontend re-fetches state using its authenticated
    API client.

    Periodic invalidation also means updates are visible
    when they originate from another FastAPI worker.
    """

    # EventSource reconnect delay, in milliseconds.
    yield f"retry: {RECONNECT_DELAY_MS}\n\n"

    # Tell the frontend the connection is established.
    yield (
        "event: connected\n"
        'data: {"status":"connected"}\n\n'
    )

    try:
        while True:
            if await request.is_disconnected():
                break

            await asyncio.sleep(
                REFRESH_INTERVAL_SECONDS
            )

            if await request.is_disconnected():
                break

            # The frontend treats this as a signal to
            # refresh meeting, Scorecard, Issues, and To-Dos.
            yield (
                "event: invalidate\n"
                'data: {"resource":"team_meeting"}\n\n'
            )

    except asyncio.CancelledError:
        # Normal when the browser closes or reconnects.
        return


@router.get("/live/events")
async def stream_meeting_events(
    request: Request,
    team: ReadableTeam,
) -> StreamingResponse:
    """
    Open a real-time stream for an authorized team reader.

    Team membership and observer permissions are checked
    through the existing ReadableTeam dependency.

    This endpoint is read-only. It does not require CSRF
    because it cannot change server state.

    EventSource sends same-origin session cookies.
    """

    return StreamingResponse(
        meeting_event_generator(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Content-Encoding": "identity",
        },
    )
