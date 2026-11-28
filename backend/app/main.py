
from fastapi import FastAPI

from app.api.auth import router as auth_router
from app.api.teams import router as teams_router
from app.api.csrf import router as csrf_router

from app.api.scores import router as scores_router
from app.api.scorecard_read import (
    router as scorecard_read_router,
)
from app.api.score_issues import (
    router as score_issues_router,
)

from app.api.issues import router as issues_router
from app.api.todos import router as todos_router
from app.api.rocks import router as rocks_router
from app.api.team_context import (
    router as team_context_router,
)

# Level 10 Meeting lifecycle
from app.api.meetings import router as meetings_router

# Level 10 Meeting real-time stream
from app.api.meeting_stream import (
    router as meeting_stream_router,
)


app = FastAPI(
    title="Assessment API",
    description="Team management and Level 10 meetings",
    version="0.3.0",
)


@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "service": "team-os-api",
    }


# Authentication and access
app.include_router(auth_router)
app.include_router(csrf_router)
app.include_router(teams_router)


# Team Page
app.include_router(team_context_router)
app.include_router(scorecard_read_router)
app.include_router(scores_router)
app.include_router(score_issues_router)
app.include_router(issues_router)
app.include_router(todos_router)
app.include_router(rocks_router)


# Level 10 Meeting lifecycle
app.include_router(meetings_router)

# Level 10 Meeting real-time stream
app.include_router(meeting_stream_router)
