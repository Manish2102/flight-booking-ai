"""Flight-specific models shared across services."""

from __future__ import annotations

import random
import string
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal

from pydantic import BaseModel, Field


class TripType(str, Enum):
    """Supported itinerary types."""

    ONE_WAY = "one_way"
    ROUND_TRIP = "round_trip"
    MULTI_CITY = "multi_city"


class FlightSegment(BaseModel):
    """Single leg for a multi-city itinerary."""

    origin: str | None = None
    destination: str | None = None
    departure_date: str | None = None


class FlightIntent(BaseModel):
    """Structured representation of what the traveler asked for."""

    intent: Literal["general", "flight_booking", "status"] = "general"
    trip_type: TripType | None = None
    origin: str | None = None
    destination: str | None = None
    departure_date: str | None = None
    return_date: str | None = None
    cabin_class: str | None = None
    adults: int | None = None
    segments: List[FlightSegment] = Field(default_factory=list)
    max_connections: int | None = None
    ready_to_book: bool = False
    reset_context: bool = False


class FlightRequestState(BaseModel):
    """Aggregated traveler preferences collected over the chat."""

    trip_type: TripType = TripType.ONE_WAY
    origin: str | None = None
    destination: str | None = None
    departure_date: str | None = None
    return_date: str | None = None
    segments: List[FlightSegment] = Field(default_factory=list)
    adults: int = 1
    cabin_class: str = "economy"
    max_connections: int | None = None
    ready_to_book: bool = False
    status: Literal["idle", "collecting", "searching", "booked"] = "idle"

    def reset(self) -> None:
        """Clear all collected fields."""
        self.origin = None
        self.destination = None
        self.departure_date = None
        self.return_date = None
        self.segments = []
        self.adults = 1
        self.cabin_class = "economy"
        self.max_connections = None
        self.ready_to_book = False
        self.status = "idle"

    def apply_intent(self, intent: FlightIntent) -> None:
        """Merge new fields from the latest intent extraction."""
        if intent.reset_context:
            self.reset()
        if intent.trip_type:
            self.trip_type = intent.trip_type
        if intent.origin:
            self.origin = intent.origin.upper()
        if intent.destination:
            self.destination = intent.destination.upper()
        if intent.departure_date:
            self.departure_date = intent.departure_date
        if intent.return_date:
            self.return_date = intent.return_date
        if intent.cabin_class:
            self.cabin_class = intent.cabin_class.lower()
        if intent.adults:
            self.adults = max(1, intent.adults)
        if intent.max_connections is not None:
            self.max_connections = max(intent.max_connections, 0)
        # Only apply segments if trip_type is explicitly MULTI_CITY
        if intent.segments and len(intent.segments) >= 2:
            self.trip_type = TripType.MULTI_CITY
            self.segments = intent.segments
        self.ready_to_book = self.ready_to_book or intent.ready_to_book

    def missing_fields(self) -> List[str]:
        """Return any required data that is still missing."""
        required = ["origin", "destination", "departure_date"]
        if self.trip_type == TripType.ROUND_TRIP:
            required.append("return_date")
        if self.trip_type == TripType.MULTI_CITY:
            return [] if len(self.segments) >= 2 else ["segments"]

        missing = [field for field in required if getattr(self, field) in (None, "")]
        return missing

    def to_mcp_payload(self) -> Dict[str, Any]:
        """Transform into the schema expected by flights-mcp."""
        base = {
            "type": self.trip_type.value,
            "origin": self.origin,
            "destination": self.destination,
            "departure_date": self.departure_date,
            "return_date": self.return_date,
            "cabin_class": self.cabin_class,
            "adults": self.adults,
            "max_connections": self.max_connections,
        }
        if self.trip_type == TripType.MULTI_CITY:
            segments_payload = [
                {
                    "origin": seg.origin,
                    "destination": seg.destination,
                    "departure_date": seg.departure_date,
                }
                for seg in self.segments
            ]
            return {
                "type": "multi_city",
                "segments": segments_payload,
                "cabin_class": self.cabin_class,
                "adults": self.adults,
                **({"max_connections": self.max_connections} if self.max_connections is not None else {}),
            }
        return {key: value for key, value in base.items() if value is not None}

    def summarize(self) -> str:
        """Readable summary for prompts/logging."""
        if self.trip_type == TripType.MULTI_CITY and self.segments:
            legs = " -> ".join(
                f"{seg.origin or '???'}→{seg.destination or '???'} on {seg.departure_date or '?'}"
                for seg in self.segments
            )
            return f"{self.adults} adult(s), {self.cabin_class} cabin, multi-city: {legs}"

        return (
            f"{self.adults} adult(s) {self.cabin_class} cabin from {self.origin or '?'} "
            f"to {self.destination or '?'} departing {self.departure_date or '?'}"
            + (f", return {self.return_date}" if self.trip_type == TripType.ROUND_TRIP else "")
        )


@dataclass
class FlightConnection:
    """Intermediate layover information."""

    airport: str | None
    arrival: str | None
    departure: str | None
    duration: str | None


@dataclass
class FlightSlice:
    """Slice-level details for UI presentation."""

    origin: str
    destination: str
    departure: str
    arrival: str
    carrier: str | None
    duration: str | None
    stops: int
    stops_description: str | None
    connections: list[FlightConnection] = field(default_factory=list)


@dataclass
class FlightOffer:
    """Parsed offer data returned from flights-mcp."""

    offer_id: str
    amount: float
    currency: str
    slices: list[FlightSlice]

    def price_label(self) -> str:
        return f"{self.currency} {self.amount:,.2f}"


@dataclass
class FlightSearchResult:
    """Wrapper for flight search responses."""

    offers: list[FlightOffer] = field(default_factory=list)
    request_id: str | None = None
    raw: Dict[str, Any] | None = None
    error: str | None = None

    @property
    def best_offer(self) -> FlightOffer | None:
        if not self.offers:
            return None
        return min(self.offers, key=lambda offer: offer.amount)

    def top_offers(self, limit: int = 3) -> list[FlightOffer]:
        return sorted(self.offers, key=lambda offer: offer.amount)[:limit]


@dataclass
class BookingConfirmation:
    """Represents a simulated booking."""

    reference: str
    offer: FlightOffer
    traveler_count: int
    cabin_class: str

    @staticmethod
    def generate_reference(prefix: str = "BK") -> str:
        suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
        return f"{prefix}-{suffix}"

