"""Conversation state helpers."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List
from uuid import uuid4

from app.models.chat import ChatMessage, MessageRole
from app.models.flight import FlightOffer, FlightRequestState


@dataclass
class ConversationState:
    """In-memory snapshot of a chat session."""

    session_id: str
    messages: List[ChatMessage] = field(default_factory=list)
    flight_request: FlightRequestState = field(default_factory=FlightRequestState)
    offers: List[FlightOffer] = field(default_factory=list)
    booking_reference: str | None = None
    updated_at: datetime = field(default_factory=datetime.utcnow)

    def append_message(self, role: MessageRole, content: str) -> None:
        self.messages.append(ChatMessage(role=role, content=content))
        # Keep history manageable
        if len(self.messages) > 30:
            self.messages = self.messages[-30:]
        self.updated_at = datetime.utcnow()

    def reset_booking(self) -> None:
        self.flight_request.reset()
        self.offers = []
        self.booking_reference = None


class ConversationStore:
    """Lightweight async-safe session store."""

    def __init__(self) -> None:
        self._sessions: Dict[str, ConversationState] = {}
        self._lock = asyncio.Lock()

    async def get_or_create(self, session_id: str | None = None) -> ConversationState:
        async with self._lock:
            if not session_id or session_id not in self._sessions:
                session_id = session_id or str(uuid4())
                self._sessions[session_id] = ConversationState(session_id=session_id)
            return self._sessions[session_id]

    async def update(self, state: ConversationState) -> None:
        async with self._lock:
            self._sessions[state.session_id] = state




