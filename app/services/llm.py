"""Azure OpenAI helper utilities."""

from __future__ import annotations

import json
import logging
from functools import partial
from typing import List

from fastapi.concurrency import run_in_threadpool
from openai import AzureOpenAI

from app.config import Settings
from app.models.chat import ChatMessage, MessageRole
from app.models.flight import FlightIntent, FlightRequestState, TripType

logger = logging.getLogger(__name__)


INTENT_SYSTEM_PROMPT = """You are an intent extraction service for a flight booking bot.
Extract flight details from the user's natural language message. Use the provided known context to fill gaps when needed.

IMPORTANT: Extract ALL flight details mentioned in the user's message, even if they were not in the known context.

Respond with strict JSON containing:
{
  "intent": "flight_booking" | "general" | "status",
  "trip_type": "one_way" | "round_trip" | "multi_city" | null,
  "origin": "IATA code (3 letters)" | null,
  "destination": "IATA code (3 letters)" | null,
  "departure_date": "YYYY-MM-DD" | null,
  "return_date": "YYYY-MM-DD" | null,
  "cabin_class": "economy|premium_economy|business|first" | null,
  "adults": integer | null,
  "max_connections": integer | null,
  "segments": [{"origin": "...", "destination": "...", "departure_date": "YYYY-MM-DD"}],
  "ready_to_book": boolean,
  "reset_context": boolean
}

CRITICAL RULES:
- For one_way trips: use origin, destination, departure_date. Keep segments as an EMPTY array [].
- For round_trip trips: use origin, destination, departure_date, return_date. Keep segments as an EMPTY array [].
- For multi_city trips ONLY: populate the segments array with 2 or more legs. Leave origin/destination/departure_date null.
- Set ready_to_book=true when the user explicitly says "book", "reserve", "confirm", "yes book it", "go ahead", or similar confirmation phrases.

Examples of extraction:
- "Book a flight from SFO to LAX" -> origin: "SFO", destination: "LAX", segments: [], ready_to_book: false
- "Yes, book it" or "please book the first option" -> ready_to_book: true
- "one-way flight" -> trip_type: "one_way", segments: []
- "December 25, 2025" -> departure_date: "2025-12-25"
- "1 adult" -> adults: 1
- "economy class" or "economy" -> cabin_class: "economy"

Return null for any value you cannot infer with high confidence. Do not include prose.
"""

RESPONSE_SYSTEM_PROMPT = """You are Flight Booker AI, a friendly and concise travel assistant.
- Keep responses under 6 sentences.
- Reference concrete flight details when provided.
- If context_instructions mention an error, apologize briefly and guide the user.
- If a booking is confirmed, reiterate the booking reference and next steps.
"""


class LLMService:
    """Thin wrapper around Azure OpenAI calls."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client: AzureOpenAI | None = None
        if settings.azure_ready:
            self.client = AzureOpenAI(
                api_key=settings.azure_openai_api_key,
                api_version=settings.azure_openai_api_version,
                azure_endpoint=settings.azure_openai_endpoint,
            )
        else:
            logger.warning("Azure OpenAI is not fully configured; falling back to rule-based prompts.")

    async def analyze_intent(self, request_state: FlightRequestState, user_message: str) -> FlightIntent:
        """Call Azure OpenAI (or fallback) to parse user intent."""
        if not self.client:
            logger.warning("Azure OpenAI client not initialized, using fallback intent extraction")
            return self._fallback_intent(request_state, user_message)

        messages = [
            {"role": "system", "content": INTENT_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "known_context": request_state.summarize(),
                        "message": user_message,
                    }
                ),
            },
        ]

        logger.info(f"Analyzing intent for message: {user_message}")
        logger.debug(f"Sending to LLM - Known context: {request_state.summarize()}")

        try:
            response = await run_in_threadpool(
                partial(
                    self.client.chat.completions.create,
                    model=self.settings.azure_openai_deployment,
                    temperature=0,
                    max_tokens=300,  # Limit tokens for faster intent extraction
                    response_format={"type": "json_object"},
                    messages=messages,
                )
            )
            content = response.choices[0].message.content
            if not content:
                raise ValueError("Empty intent response")
            
            logger.info(f"LLM intent response: {content}")
            data = json.loads(content)
            intent = FlightIntent.model_validate(data)
            logger.info(f"Parsed intent - origin: {intent.origin}, destination: {intent.destination}, departure_date: {intent.departure_date}")
            return intent
        except Exception as exc:
            logger.exception("Failed to analyze intent via Azure OpenAI: %s", exc)
            return self._fallback_intent(request_state, user_message)

    async def craft_response(
        self,
        conversation: List[ChatMessage],
        instructions: str | None = None,
    ) -> str:
        """Use Azure OpenAI (or fallback) to craft a reply."""
        if not self.client:
            return instructions or "Thanks! How else may I help with your travel plans?"

        trimmed_history = conversation[-10:]  # Reduced from 20 to 10 for faster response
        system_content = RESPONSE_SYSTEM_PROMPT
        if instructions:
            system_content += f"\nContext instructions:\n{instructions}"

        payload = [{"role": "system", "content": system_content}]
        payload.extend(msg.to_openai() for msg in trimmed_history)

        try:
            response = await run_in_threadpool(
                partial(
                    self.client.chat.completions.create,
                    model=self.settings.azure_openai_deployment,
                    temperature=0.2,
                    max_tokens=200,  # Limit response length for faster generation
                    messages=payload,
                )
            )
            content = response.choices[0].message.content
            if not content:
                raise ValueError("Empty completion")
            return content.strip()
        except Exception as exc:
            logger.exception("Failed to craft response via Azure OpenAI: %s", exc)
            return instructions or "I'm having trouble reaching my language model right now, please try again."

    def _fallback_intent(self, state: FlightRequestState, user_message: str) -> FlightIntent:
        """Rule-based extraction when Azure isn't available."""
        text = user_message.lower()
        intent = "flight_booking" if "flight" in text or "book" in text else "general"
        trip_type = state.trip_type
        if "round trip" in text or "return" in text:
            trip_type = TripType.ROUND_TRIP
        elif "multi-city" in text or "multi city" in text:
            trip_type = TripType.MULTI_CITY
        ready = "book" in text or "reserve" in text
        return FlightIntent(intent=intent, trip_type=trip_type, ready_to_book=ready)

