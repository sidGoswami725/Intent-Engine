"""
api/routes/intent.py

GET /intent/latest — returns recent intent extractions for frontend polling.
GET /intent/stream — SSE endpoint for real-time intent push.
"""

import asyncio
import json
import time

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from api.services.intent_store import get_latest, get_most_recent

router = APIRouter()


@router.get(
    "/intent/latest",
    summary="Poll for recent intent extractions",
    description=(
        "Returns intent extractions newer than since_id. "
        "The frontend polls this endpoint to discover new context signals."
    ),
)
def latest_intents(
    since_id: int = Query(default=0, ge=0, description="Return intents with id > since_id"),
) -> dict:
    intents = get_latest(since_id)
    return {
        "intents": intents,
        "count": len(intents),
    }


@router.get(
    "/intent/stream",
    summary="SSE stream of new intent extractions",
    description="Server-Sent Events stream that pushes new intents in real time.",
)
async def intent_stream(
    since_id: int = Query(default=0, ge=0),
):
    async def event_generator():
        last_id = since_id
        while True:
            new = get_latest(last_id)
            for entry in new:
                data = json.dumps(entry)
                yield f"id: {entry['id']}\nevent: intent\ndata: {data}\n\n"
                last_id = entry["id"]
            await asyncio.sleep(2)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
