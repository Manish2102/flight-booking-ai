"""API routes for chat interactions."""

from fastapi import APIRouter

from app.models.chat import ChatRequest, ChatResponse
from app.services.orchestrator import ChatOrchestrator


def create_chat_router(orchestrator: ChatOrchestrator) -> APIRouter:
    """Factory to inject the orchestrator instance."""
    router = APIRouter()

    @router.post("/chat", response_model=ChatResponse)
    async def chat_endpoint(payload: ChatRequest) -> ChatResponse:
        return await orchestrator.handle_turn(payload)

    return router




