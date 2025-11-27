"""FastAPI entrypoint."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api.chat import create_chat_router
from app.config import Settings, get_settings
from app.core.state import ConversationStore
from app.services.flights import FlightBookingService
from app.services.llm import LLMService
from app.services.orchestrator import ChatOrchestrator

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

settings = get_settings()
store = ConversationStore()
llm_service = LLMService(settings)
flight_service = FlightBookingService(settings)
orchestrator = ChatOrchestrator(llm_service, flight_service, store)

app = FastAPI(title="Flight Booking Assistant")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

chat_router = create_chat_router(orchestrator)
app.include_router(chat_router, prefix="/api")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATE_DIR = BASE_DIR / "templates"

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATE_DIR)


@app.get("/", response_class=HTMLResponse)
async def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/healthz")
async def healthcheck() -> dict[str, str]:
    status = "ok" if settings.azure_ready else "degraded"
    return {"status": status}




