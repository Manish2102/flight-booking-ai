"""Chat-related schemas."""

from __future__ import annotations

from enum import Enum
from typing import List, Literal

from pydantic import BaseModel, Field


class MessageRole(str, Enum):
    """Roles supported by the chat frontend."""

    USER = "user"
    ASSISTANT = "assistant"


class ChatMessage(BaseModel):
    """Single chat message."""

    role: MessageRole
    content: str

    def to_openai(self) -> dict[str, str]:
        """Convert to OpenAI chat-completions payload."""
        return {"role": self.role.value, "content": self.content}


class ChatRequest(BaseModel):
    """Incoming chat payload from the UI."""

    session_id: str | None = Field(default=None)
    message: str


class FlightSlicePublic(BaseModel):
    """Slice payload returned to the UI."""

    origin: str
    destination: str
    departure: str
    arrival: str
    carrier: str | None = None
    duration: str | None = None
    stops_description: str | None = None


class FlightOfferPublic(BaseModel):
    """Offer summary returned to the UI."""

    offer_id: str
    price: str
    slices: List[FlightSlicePublic]


class ChatResponse(BaseModel):
    """API response returned to the UI."""

    session_id: str
    reply: str
    pending_fields: List[str] = Field(default_factory=list)
    offers: List[FlightOfferPublic] = Field(default_factory=list)
    booking_reference: str | None = None
    status: Literal["idle", "collecting", "searching", "booked", "error"] = "idle"




