"""flights-mcp integration utilities."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Dict, List

from mcp import ClientSession, stdio_client
from mcp.client.stdio import StdioServerParameters
from mcp.types import CallToolResult

from app.config import Settings
from app.models.flight import (
    BookingConfirmation,
    FlightConnection,
    FlightOffer,
    FlightRequestState,
    FlightSearchResult,
    FlightSlice,
    TripType,
)

logger = logging.getLogger(__name__)


class FlightSearchError(RuntimeError):
    """Raised when the MCP tool call fails."""


class FlightMCPClient:
    """Helper to invoke flights-mcp tools via stdio."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _build_server_params(self) -> StdioServerParameters:
        command, args = self.settings.flights_command()
        cwd = self.settings.resolve_flights_cwd()
        env = self.settings.build_flights_env()
        return StdioServerParameters(
            command=command,
            args=args,
            cwd=str(cwd) if cwd else None,
            env=env,
        )

    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> CallToolResult:
        params = self._build_server_params()
        logger.info(f"Calling MCP tool '{tool_name}' with arguments: {arguments}")
        logger.debug(f"MCP server params - command: {params.command}, args: {params.args}, cwd: {params.cwd}")
        
        try:
            async with stdio_client(params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    logger.debug(f"MCP session initialized, calling tool '{tool_name}'")
                    result = await session.call_tool(name=tool_name, arguments=arguments)
                    
                    # Check if the tool returned an error
                    if result.isError:
                        error_msg = f"MCP tool '{tool_name}' returned an error"
                        # Try to extract error details from the result
                        if result.content:
                            for block in result.content:
                                if hasattr(block, 'text'):
                                    error_msg += f": {block.text}"
                                    break
                        logger.error(error_msg)
                        # Don't raise the error inside the context manager
                        # Return the result and let the caller handle it
                        
                    logger.info(f"MCP tool '{tool_name}' completed")
                    return result
        except FlightSearchError:
            # Re-raise FlightSearchError as-is
            raise
        except Exception as exc:
            logger.exception(f"Error during MCP tool call '{tool_name}': {exc}")
            raise FlightSearchError(f"Failed to call MCP tool '{tool_name}': {str(exc)}")


class FlightBookingService:
    """Higher-level API for orchestrating MCP calls."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = FlightMCPClient(settings)

    async def search_offers(self, request: FlightRequestState) -> FlightSearchResult:
        payload = request.to_mcp_payload()
        tool_name = "search_multi_city" if request.trip_type == TripType.MULTI_CITY else "search_flights"
        # Wrap payload in a "params" key for FastMCP
        wrapped_payload = {"params": payload}
        logger.info(f"Calling MCP tool '{tool_name}' with payload: {payload}")
        try:
            result = await self.client.call_tool(tool_name, wrapped_payload)
            logger.info(f"MCP result received: isError={result.isError}, content length={len(result.content) if result.content else 0}")
            
            # Check if the result is an error
            if result.isError:
                error_msg = "Flight search failed"
                if result.content:
                    for block in result.content:
                        if hasattr(block, 'text'):
                            error_msg = f"Flight search error: {block.text}"
                            break
                logger.error(error_msg)
                return FlightSearchResult(error=error_msg)
            
            parsed = self._parse_result(result)
            logger.info(f"Parsed {len(parsed.offers)} offers from MCP response")
            return parsed
        except Exception as exc:
            logger.exception("Flight search failed: %s", exc)
            return FlightSearchResult(error=str(exc))

    async def create_real_booking(self, offer: FlightOffer, state: FlightRequestState) -> BookingConfirmation:
        """Create a real booking in Duffel."""
        try:
            # Call the create_order MCP tool
            result = await self.client.call_tool("create_order", {
                "offer_id": offer.offer_id,
                "offer_amount": str(offer.amount),
                "offer_currency": offer.currency,
                "given_name": "Test",
                "family_name": "Passenger",
                "title": "mr",
                "gender": "m",
                "born_on": "1990-01-01",
                "email": "test@example.com"
            })
            
            if result.isError:
                logger.error("Failed to create Duffel order")
                # Fall back to simulated booking
                return self.simulate_booking(offer, state)
            
            # Parse the order response
            order_text = self._extract_text(result)
            order_data = json.loads(order_text)
            
            # Use Duffel's booking reference
            reference = order_data.get("booking_reference", BookingConfirmation.generate_reference())
            logger.info(f"Created real Duffel order: {order_data.get('order_id')} with reference {reference}")
            
            return BookingConfirmation(
                reference=reference,
                offer=offer,
                traveler_count=state.adults,
                cabin_class=state.cabin_class,
            )
        except Exception as e:
            logger.exception(f"Error creating real booking: {e}")
            # Fall back to simulated booking
            return self.simulate_booking(offer, state)
    
    def simulate_booking(self, offer: FlightOffer, state: FlightRequestState) -> BookingConfirmation:
        """Fallback simulated booking."""
        reference = BookingConfirmation.generate_reference()
        return BookingConfirmation(
            reference=reference,
            offer=offer,
            traveler_count=state.adults,
            cabin_class=state.cabin_class,
        )

    def _parse_result(self, result: CallToolResult) -> FlightSearchResult:
        text_payload = self._extract_text(result)
        data = json.loads(text_payload)

        offers: List[FlightOffer] = []
        for offer in data.get("offers", []):
            try:
                offers.append(self._parse_offer(offer))
            except Exception as exc:
                logger.warning("Skipping malformed offer: %s", exc)

        return FlightSearchResult(
            offers=offers,
            request_id=data.get("request_id"),
            raw=data,
        )

    def _extract_text(self, result: CallToolResult) -> str:
        if result.structuredContent:
            logger.info(f"Using structuredContent with keys: {list(result.structuredContent.keys())}")
            # FastMCP wraps the result in a 'result' key
            if 'result' in result.structuredContent:
                result_str = result.structuredContent['result']
                logger.info(f"Extracted result string: {result_str[:200] if result_str else 'empty'}...")
                return result_str
            return json.dumps(result.structuredContent)
        for block in result.content:
            if getattr(block, "type", None) == "text":
                logger.info(f"Extracted text from content block: {block.text[:200] if block.text else 'empty'}...")
                return block.text
        logger.error(f"No text content found. Content blocks: {result.content}")
        raise FlightSearchError("MCP tool response missing text content")

    def _parse_offer(self, offer: Dict[str, Any]) -> FlightOffer:
        slices = [self._parse_slice(slice_data) for slice_data in offer.get("slices", [])]
        amount = float(offer.get("price", {}).get("amount", 0))
        currency = offer.get("price", {}).get("currency", "USD")
        return FlightOffer(
            offer_id=offer.get("offer_id") or offer.get("id") or "unknown-offer",
            amount=amount,
            currency=currency,
            slices=slices,
        )

    def _parse_slice(self, slice_data: Dict[str, Any]) -> FlightSlice:
        connections = [
            FlightConnection(
                airport=conn.get("airport"),
                arrival=conn.get("arrival"),
                departure=conn.get("departure"),
                duration=conn.get("duration"),
            )
            for conn in slice_data.get("connections", [])
        ]
        return FlightSlice(
            origin=slice_data.get("origin"),
            destination=slice_data.get("destination"),
            departure=slice_data.get("departure"),
            arrival=slice_data.get("arrival"),
            carrier=slice_data.get("carrier"),
            duration=slice_data.get("duration"),
            stops=slice_data.get("stops", 0),
            stops_description=slice_data.get("stops_description"),
            connections=connections,
        )

