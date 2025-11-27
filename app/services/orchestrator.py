"""Central chat orchestration layer."""

from __future__ import annotations

import logging
from typing import List

from app.core.state import ConversationState, ConversationStore
from app.models.chat import ChatRequest, ChatResponse, FlightOfferPublic, FlightSlicePublic, MessageRole
from app.models.flight import BookingConfirmation, FlightOffer, FlightRequestState
from app.services.flights import FlightBookingService
from app.services.llm import LLMService

logger = logging.getLogger(__name__)


class ChatOrchestrator:
    """Glue code that keeps the chat, LLM, and MCP server in sync."""

    def __init__(
        self,
        llm_service: LLMService,
        flight_service: FlightBookingService,
        store: ConversationStore,
    ) -> None:
        self.llm = llm_service
        self.flight_service = flight_service
        self.store = store

    async def handle_turn(self, payload: ChatRequest) -> ChatResponse:
        state = await self.store.get_or_create(payload.session_id)
        user_text = payload.message.strip()
        if not user_text:
            reply = "Could you share a bit more detail about your trip?"
            state.append_message(MessageRole.ASSISTANT, reply)
            await self.store.update(state)
            return ChatResponse(
                session_id=state.session_id,
                reply=reply,
                status=state.flight_request.status,
            )

        state.append_message(MessageRole.USER, user_text)

        intent = await self.llm.analyze_intent(state.flight_request, user_text)
        logger.info(f"Extracted intent: {intent.model_dump()}")
        
        if intent.intent != "flight_booking" and state.flight_request.status != "booked":
            reply = await self.llm.craft_response(state.messages)
            state.append_message(MessageRole.ASSISTANT, reply)
            await self.store.update(state)
            return ChatResponse(
                session_id=state.session_id,
                reply=reply,
                status=state.flight_request.status,
            )

        state.flight_request.apply_intent(intent)
        logger.info(f"Flight request state after applying intent: {state.flight_request.model_dump()}")

        if state.flight_request.status == "booked":
            reply = await self.llm.craft_response(
                state.messages,
                instructions=f"Remind the traveler that booking {state.booking_reference} is already confirmed.",
            )
            state.append_message(MessageRole.ASSISTANT, reply)
            await self.store.update(state)
            return ChatResponse(
                session_id=state.session_id,
                reply=reply,
                booking_reference=state.booking_reference,
                status="booked",
            )

        missing = state.flight_request.missing_fields()
        logger.info(f"Missing fields: {missing}")
        
        # If user wants to book and we already have offers, book the best one
        if state.flight_request.ready_to_book and state.offers and not missing:
            logger.info(f"User ready to book with {len(state.offers)} existing offers")
            best_offer = min(state.offers, key=lambda o: o.amount)
            confirmation = await self.flight_service.create_real_booking(best_offer, state.flight_request)
            state.booking_reference = confirmation.reference
            state.flight_request.status = "booked"
            state.flight_request.ready_to_book = False
            instructions = self._booking_summary_instruction(confirmation)
            reply = await self.llm.craft_response(state.messages, instructions=instructions)
            state.append_message(MessageRole.ASSISTANT, reply)
            await self.store.update(state)
            return ChatResponse(
                session_id=state.session_id,
                reply=reply,
                booking_reference=confirmation.reference,
                offers=[self._to_public_offer(best_offer)],
                status="booked",
            )
        
        if missing:
            state.flight_request.status = "collecting"
            prompt = self._missing_info_prompt(missing, state.flight_request)
            logger.info(f"Asking user for missing fields: {prompt}")
            reply = await self.llm.craft_response(state.messages, instructions=prompt)
            state.append_message(MessageRole.ASSISTANT, reply)
            await self.store.update(state)
            return ChatResponse(
                session_id=state.session_id,
                reply=reply,
                pending_fields=missing,
                status=state.flight_request.status,
            )

        # All data present – perform search
        state.flight_request.status = "searching"
        search_result = await self.flight_service.search_offers(state.flight_request)
        if search_result.error:
            state.flight_request.status = "idle"
            reply = await self.llm.craft_response(
                state.messages,
                instructions=f"Explain the following error to the traveler and suggest next steps: {search_result.error}",
            )
            state.append_message(MessageRole.ASSISTANT, reply)
            await self.store.update(state)
            return ChatResponse(
                session_id=state.session_id,
                reply=reply,
                status="error",
            )

        state.offers = search_result.offers

        if state.flight_request.ready_to_book and search_result.best_offer:
            confirmation = await self.flight_service.create_real_booking(search_result.best_offer, state.flight_request)
            state.booking_reference = confirmation.reference
            state.flight_request.status = "booked"
            # Avoid auto-booking repeated follow-ups.
            state.flight_request.ready_to_book = False
            instructions = self._booking_summary_instruction(confirmation)
            reply = await self.llm.craft_response(state.messages, instructions=instructions)
            state.append_message(MessageRole.ASSISTANT, reply)
            await self.store.update(state)
            return ChatResponse(
                session_id=state.session_id,
                reply=reply,
                booking_reference=confirmation.reference,
                offers=[
                    self._to_public_offer(search_result.best_offer),
                ],
                status="booked",
            )

        offers = search_result.top_offers(limit=3)  # Show only top 3 for faster parsing
        instructions = self._offer_summary_instruction(offers, state.flight_request)
        reply = await self.llm.craft_response(state.messages, instructions=instructions)
        state.append_message(MessageRole.ASSISTANT, reply)
        state.flight_request.status = "idle"
        state.flight_request.ready_to_book = False
        await self.store.update(state)
        return ChatResponse(
            session_id=state.session_id,
            reply=reply,
            offers=[self._to_public_offer(offer) for offer in offers],
            status="idle",
        )

    def _missing_info_prompt(self, missing: List[str], request: FlightRequestState) -> str:
        items = ", ".join(missing)
        return (
            f"Ask the traveler for the following missing details ({items}) to finish booking."
            f" Current summary: {request.summarize()}."
        )

    def _offer_summary_instruction(self, offers: List[FlightOffer], request: FlightRequestState) -> str:
        if not offers:
            return "Explain that no offers were found and suggest adjusting the search."
        snippets = []
        for idx, offer in enumerate(offers, start=1):
            legs = "; ".join(
                f"{sl.origin}->{sl.destination} dep {sl.departure} arr {sl.arrival} "
                f"{sl.carrier or ''} {sl.stops_description or ''}"
                for sl in offer.slices
            )
            snippets.append(f"Option {idx}: {offer.price_label()} | {legs}")
        joined = "\n".join(snippets)
        return (
            f"Present these options to the traveler and invite them to pick one or make changes:\n{joined}"
        )

    def _booking_summary_instruction(self, confirmation: BookingConfirmation) -> str:
        offer = confirmation.offer
        legs = "; ".join(
            f"{sl.origin}->{sl.destination} departing {sl.departure} arriving {sl.arrival}"
            for sl in offer.slices
        )
        return (
            f"Confirm booking reference {confirmation.reference} for {confirmation.traveler_count} traveler(s) "
            f"in {confirmation.cabin_class} cabin. Price {offer.price_label()}. Legs: {legs}. "
            f"Remind them that payment is not processed yet."
        )

    def _to_public_offer(self, offer: FlightOffer) -> FlightOfferPublic:
        return FlightOfferPublic(
            offer_id=offer.offer_id,
            price=offer.price_label(),
            slices=[
                FlightSlicePublic(
                    origin=sl.origin,
                    destination=sl.destination,
                    departure=sl.departure,
                    arrival=sl.arrival,
                    carrier=sl.carrier,
                    duration=sl.duration,
                    stops_description=sl.stops_description,
                )
                for sl in offer.slices
            ],
        )

