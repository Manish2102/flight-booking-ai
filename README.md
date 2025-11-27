# Flight Booking AI

A FastAPI-based conversational flight booking assistant powered by Azure OpenAI and Duffel API. The chatbot intelligently collects travel details, searches for real-time flight offers, and completes bookings through natural language conversation.

## Features

- 🤖 **AI-Powered Conversations** - Azure OpenAI (GPT-4.1) for natural language understanding and response generation
- ✈️ **Real Flight Data** - Live flight search via Duffel API with 100+ airlines
- 💬 **Multi-Turn Conversations** - Tracks context and prompts for missing information
- 🎨 **Modern UI** - Beautiful, responsive design with real-time updates
- 📦 **MCP Integration** - Uses Model Context Protocol for flight service communication
- 🔄 **Session Persistence** - Conversation history stored in browser localStorage
- ⚡ **Auto-Booking** - Automatically books best-priced flights when user confirms

---

## Table of Contents

- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [API Endpoints](#api-endpoints)
- [Architecture](#architecture)
- [Environment Variables](#environment-variables)
- [Data Flow](#data-flow)
- [Deployment](#deployment)
- [Troubleshooting](#troubleshooting)

---

## Prerequisites

- **Python 3.11+**
- **Azure OpenAI** resource with GPT-4/GPT-4.1 deployment
- **Duffel API key** (test or production)
- **Git** for cloning the repository

---

## Quick Start

### 1. Clone and Setup

```bash
git clone <repository-url>
cd flight-booking-ai
```

### 2. Create Virtual Environment

```bash
# Windows
python -m venv .venv
.\.venv\Scripts\activate

# Linux/Mac
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -e flights-mcp
pip install -e .
```

### 4. Configure Environment

Copy `.env.sample` to `.env` and fill in your credentials:

```bash
cp env.sample .env
```

```env
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_API_KEY=your-azure-openai-api-key
AZURE_OPENAI_DEPLOYMENT=gpt-4o-mini
AZURE_OPENAI_API_VERSION=2024-08-01-preview
DUFFEL_API_KEY_LIVE=duffel_test_your_key_here
FLIGHTS_MCP_PATH=flights-mcp
MAX_CONNECTIONS=2
```

### 5. Run the Application

```bash
uvicorn app.main:app --reload --port 8000
```

### 6. Open Browser

Navigate to `http://localhost:8000`

---

## API Endpoints

### **1. GET `/`**

**Description:** Serves the main chat interface (HTML page)

**Response:** HTML page with embedded JavaScript chat client

**Example:**
```bash
curl http://localhost:8000/
```

---

### **2. POST `/api/chat`**

**Description:** Main chat endpoint for conversation with the AI assistant

**Request Body:**
```json
{
  "session_id": "uuid-string-or-null",
  "message": "Book a flight from Delhi to New York on December 15"
}
```

**Response:**
```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "reply": "I found some great flight options from Delhi to New York...",
  "pending_fields": [],
  "offers": [
    {
      "offer_id": "off_0000B0ffI1hjPMFUlZDSJT",
      "price": "AUD 636.46",
      "slices": [
        {
          "origin": "DEL",
          "destination": "JFK",
          "departure": "2025-12-15T21:00:00",
          "arrival": "2025-12-16T07:50:00",
          "carrier": "Air India",
          "duration": "PT21H20M",
          "stops_description": "1 stop"
        }
      ]
    }
  ],
  "booking_reference": null,
  "status": "idle"
}
```

**Status Values:**
- `idle` - Ready for new input
- `collecting` - Gathering missing information
- `searching` - Searching for flights
- `booked` - Booking completed
- `error` - An error occurred

**Fields:**
- `session_id` - Unique session identifier (returned for first message if null provided)
- `reply` - AI-generated natural language response
- `pending_fields` - Array of missing fields (e.g., `["departure_date", "return_date"]`)
- `offers` - Array of flight offers (max 3 best-priced options)
- `booking_reference` - Confirmation code when booking is complete (e.g., `"BK-IBUETH"`)
- `status` - Current conversation state

**Usage Examples:**

**Example 1: Initial Flight Request**
```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": null,
    "message": "I need to fly from London to Paris"
  }'
```

**Example 2: Providing Missing Information**
```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "550e8400-e29b-41d4-a716-446655440000",
    "message": "December 20, 2025"
  }'
```

**Example 3: Confirming Booking**
```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "550e8400-e29b-41d4-a716-446655440000",
    "message": "Yes, please book the first option"
  }'
```

---

### **3. GET `/healthz`**

**Description:** Health check endpoint for monitoring

**Response:**
```json
{
  "status": "ok"
}
```

**Status Values:**
- `ok` - All services configured and running
- `degraded` - Azure OpenAI not fully configured

**Example:**
```bash
curl http://localhost:8000/healthz
```

---

### **4. GET `/static/{file_path}`**

**Description:** Serves static assets (CSS, JavaScript)

**Examples:**
- `GET /static/css/styles.css` - Main stylesheet
- `GET /static/js/chat.js` - Frontend JavaScript

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Browser (Client)                        │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  HTML/CSS/JS - Modern Chat Interface                  │  │
│  │  • Real-time message updates                          │  │
│  │  • Session persistence (localStorage)                 │  │
│  │  • Flight offer cards display                         │  │
│  └─────────────────────┬─────────────────────────────────┘  │
└────────────────────────┼────────────────────────────────────┘
                         │ HTTP POST /api/chat
                         ▼
┌─────────────────────────────────────────────────────────────┐
│                   FastAPI Backend                            │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  app/main.py - Entry Point                            │  │
│  │  app/api/chat.py - Chat Endpoint Handler             │  │
│  └─────────────────────┬─────────────────────────────────┘  │
│                        │                                     │
│  ┌─────────────────────▼─────────────────────────────────┐  │
│  │  ChatOrchestrator (app/services/orchestrator.py)      │  │
│  │  • Coordinates conversation flow                      │  │
│  │  • Manages state transitions                          │  │
│  │  • Decides when to search/book                        │  │
│  └──────┬──────────────┬──────────────┬─────────────────┘  │
│         │              │               │                     │
│    ┌────▼────┐   ┌─────▼─────┐   ┌────▼────┐               │
│    │  LLM    │   │  Flight   │   │  State  │               │
│    │ Service │   │  Service  │   │  Store  │               │
│    └────┬────┘   └─────┬─────┘   └─────────┘               │
└─────────┼──────────────┼─────────────────────────────────────┘
          │              │
          ▼              ▼
   Azure OpenAI    flights-mcp → Duffel API
```

### Component Responsibilities

**ChatOrchestrator** (`app/services/orchestrator.py`)
- Main conversation coordinator
- Handles turn-by-turn dialogue flow
- Determines when to collect info vs. search vs. book
- Manages conversation state transitions

**LLMService** (`app/services/llm.py`)
- Wraps Azure OpenAI API calls
- **Intent Extraction:** Parses user messages into structured flight data
- **Response Generation:** Creates natural, contextual replies

**FlightBookingService** (`app/services/flights.py`)
- Manages MCP client for flight operations
- Searches flights via `search_flights` tool
- Creates bookings (real or simulated)
- Parses and transforms flight offer data

**ConversationStore** (`app/core/state.py`)
- In-memory session management
- Tracks conversation history per session
- Stores flight request state and offers

**flights-mcp Server** (`flights-mcp/src/flights/`)
- MCP-compliant flight service
- Communicates with Duffel API
- Provides tools: `search_flights`, `search_multi_city`, `create_order`

---

## Environment Variables

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `AZURE_OPENAI_ENDPOINT` | Azure OpenAI resource URL (base URL only) | None | ✅ Yes |
| `AZURE_OPENAI_API_KEY` | Azure OpenAI API key | None | ✅ Yes |
| `AZURE_OPENAI_DEPLOYMENT` | Model deployment name (e.g., `gpt-4o-mini`) | None | ✅ Yes |
| `AZURE_OPENAI_API_VERSION` | Azure OpenAI API version | `2024-08-01-preview` | No |
| `DUFFEL_API_KEY_LIVE` | Duffel API key (test or production) | `duffel_test` | ✅ Yes |
| `FLIGHTS_MCP_PATH` | Path to flights-mcp directory | `flights-mcp` | No |
| `MAX_CONNECTIONS` | Maximum number of flight connections/stops | None (unlimited) | No |

### Important Notes

- **Azure Endpoint Format:** Must be base URL only (e.g., `https://your-resource.openai.azure.com/`), not the full completion endpoint
- **Duffel Test Key:** `duffel_test` allows searching but has limitations on order creation
- **Production Keys:** For real bookings visible in Duffel dashboard, use production API key

---

## Data Flow

### 1. User Message Flow

```
User: "Book a flight from Delhi to New York on Dec 15"
  ↓
Frontend (chat.js): POST /api/chat with message
  ↓
ChatOrchestrator: Receives request
  ↓
LLMService.analyze_intent(): Extracts structured data
  → Azure OpenAI returns: {origin: "DEL", destination: "JFK", date: "2025-12-15"}
  ↓
Orchestrator: Checks for missing fields
  ↓
FlightBookingService.search_offers(): Searches flights
  → MCP call to flights-mcp server
  → flights-mcp calls Duffel API
  → Returns 147 flight offers
  ↓
Orchestrator: Selects top 3 offers
  ↓
LLMService.craft_response(): Generates natural response
  ↓
Response: Returns offers + AI message to browser
```

### 2. Booking Flow

```
User: "Yes, book the first option"
  ↓
LLMService.analyze_intent(): Detects ready_to_book = true
  ↓
FlightBookingService.create_real_booking():
  ├─ Try: Create real Duffel order via MCP
  │  └─ If fails: Fall back to simulated booking
  └─ Generate booking reference
  ↓
Orchestrator: Updates state to "booked"
  ↓
Response: Returns booking reference + confirmation message
```

---

## MCP Tools

The `flights-mcp` server exposes these tools via Model Context Protocol:

### `search_flights`
- **Purpose:** Search for one-way or round-trip flights
- **Parameters:** origin, destination, departure_date, return_date, cabin_class, adults
- **Returns:** Array of flight offers with prices, carriers, times

### `search_multi_city`
- **Purpose:** Search for multi-city itineraries
- **Parameters:** segments (array of legs), cabin_class, adults
- **Returns:** Array of multi-city flight offers

### `create_order`
- **Purpose:** Create a booking in Duffel
- **Parameters:** offer_id, passenger details, payment info
- **Returns:** Order ID and booking reference

---

## Deployment

### Development

```bash
uvicorn app.main:app --reload --port 8000
```

### Production

```bash
# Single worker
uvicorn app.main:app --host 0.0.0.0 --port 8000

# Multiple workers (recommended)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

### Docker Deployment

```dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY . .
RUN pip install -e flights-mcp && pip install -e .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Environment-Specific Recommendations

**Production:**
- Use production Duffel API key
- Enable HTTPS (reverse proxy like nginx)
- Use external session store (Redis/Cosmos DB)
- Set up monitoring and logging
- Configure rate limiting

---

## Troubleshooting

### Azure OpenAI Issues

**Problem:** `I'm having trouble reaching my language model`

**Solutions:**
1. Verify endpoint format: `https://resource-name.openai.azure.com/` (no extra path)
2. Check API key is valid
3. Confirm deployment name matches your Azure resource
4. Test with:
```bash
python test_config.py
```

### Flight Search Issues

**Problem:** 422 errors or "no flights found"

**Solutions:**
1. Ensure departure date is at least 1-2 days in the future
2. Use valid IATA airport codes (3 letters, e.g., "JFK" not "New York")
3. Check Duffel API key is active
4. Verify date format is YYYY-MM-DD

### Booking Issues

**Problem:** Orders not appearing in Duffel dashboard

**Cause:** Test API keys (`duffel_test`) have limitations on order creation

**Solution:**
- Current setup uses simulated bookings for testing
- For real orders, upgrade to production Duffel API key
- Application automatically falls back to simulated bookings if real booking fails

### MCP Server Issues

**Problem:** `flights-mcp` not starting

**Solutions:**
1. Verify `flights-mcp` directory exists
2. Install dependencies: `pip install -e flights-mcp`
3. Test manually: `python -m flights.server`
4. Check `FLIGHTS_MCP_PATH` environment variable

---

## Testing

### Manual Testing

1. **Health Check:**
```bash
curl http://localhost:8000/healthz
```

2. **Simple Chat:**
```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id": null, "message": "Hello"}'
```

3. **Flight Search:**
```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": null,
    "message": "Book a flight from DEL to JFK on December 15, 2025"
  }'
```

### Configuration Testing

```bash
python test_config.py
```

Expected output:
```
✅ Azure OpenAI is configured correctly
✅ AzureOpenAI client initialized successfully
✅ API call successful: Hello! How can I assist you today?
```

---

## Project Structure

```
flight-booking-ai/
├── app/
│   ├── main.py                 # FastAPI application entry point
│   ├── config.py               # Environment configuration
│   ├── api/
│   │   └── chat.py             # Chat endpoint
│   ├── services/
│   │   ├── orchestrator.py     # Main conversation coordinator
│   │   ├── llm.py              # Azure OpenAI service
│   │   └── flights.py          # Flight search/booking service
│   ├── models/
│   │   ├── chat.py             # Chat request/response models
│   │   └── flight.py           # Flight data models
│   ├── core/
│   │   └── state.py            # Session state management
│   ├── static/
│   │   ├── css/styles.css      # Modern UI styling
│   │   └── js/chat.js          # Frontend JavaScript
│   └── templates/
│       └── index.html          # Main chat interface
├── flights-mcp/                # MCP flight service
│   └── src/flights/
│       ├── server.py           # MCP server
│       ├── api/
│       │   ├── client.py       # Duffel API client
│       │   └── endpoints.py    # API methods
│       └── services/
│           └── search.py       # MCP tools
├── .env                        # Environment variables (create from .env.sample)
├── env.sample                  # Environment template
├── pyproject.toml              # Project dependencies
├── test_config.py              # Configuration test script
└── README.md                   # This file
```

---

## Technologies Used

- **Backend:** FastAPI, Uvicorn, Python 3.11+
- **AI/ML:** Azure OpenAI (GPT-4.1), OpenAI Python SDK
- **Flight Data:** Duffel API, flights-mcp (MCP)
- **Frontend:** Vanilla JavaScript, HTML5, CSS3
- **Data Validation:** Pydantic
- **Communication:** MCP (Model Context Protocol)

---

## License

MIT License - See LICENSE file for details

---

## Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Commit your changes
4. Push to the branch
5. Create a Pull Request

---

## Support

For issues and questions:
- Check [Troubleshooting](#troubleshooting) section
- Review [Duffel API Documentation](https://duffel.com/docs/api)
- Review [Azure OpenAI Documentation](https://learn.microsoft.com/en-us/azure/ai-services/openai/)

---

**Built with ❤️ using Azure OpenAI and Duffel API**
