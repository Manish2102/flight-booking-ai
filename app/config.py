"""Application configuration helpers."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central runtime configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        populate_by_name=True,
        extra="ignore"
    )

    azure_openai_endpoint: str | None = Field(default=None, alias="AZURE_OPENAI_ENDPOINT")
    azure_openai_api_key: str | None = Field(default=None, alias="AZURE_OPENAI_API_KEY")
    azure_openai_deployment: str | None = Field(default=None, alias="AZURE_OPENAI_DEPLOYMENT")
    azure_openai_api_version: str = Field(default="2024-08-01-preview", alias="AZURE_OPENAI_API_VERSION")

    duffel_api_key: str | None = Field(default=None, alias="DUFFEL_API_KEY_LIVE")
    max_connections: int | None = Field(default=None, alias="MAX_CONNECTIONS")
    flights_mcp_path: Path | None = Field(default=None, alias="FLIGHTS_MCP_PATH")

    python_executable: str = Field(default=sys.executable, alias="PYTHON_EXECUTABLE")
    default_cabin_class: str = Field(default="economy")

    @model_validator(mode="after")
    def _normalize_azure_endpoint(self) -> Settings:
        """Ensure the Azure endpoint is the expected base URL."""
        endpoint = self.azure_openai_endpoint
        if not endpoint:
            return self

        cleaned = endpoint.strip()
        if not cleaned:
            self.azure_openai_endpoint = None
            return self

        parsed = urlsplit(cleaned)
        if parsed.scheme and parsed.netloc:
            # Strip any extra path/query fragments that sneak in from samples.
            normalized = urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))
            self.azure_openai_endpoint = normalized.rstrip("/") + "/"
        else:
            # Leave value as-is; pydantic validation will surface errors later.
            self.azure_openai_endpoint = cleaned
        return self

    @property
    def azure_ready(self) -> bool:
        """Return True if all required Azure OpenAI fields are present."""
        return all([self.azure_openai_endpoint, self.azure_openai_api_key, self.azure_openai_deployment])

    def build_flights_env(self) -> Dict[str, str]:
        """Env vars to pass into the flights-mcp subprocess."""
        env = os.environ.copy()
        env.setdefault("DUFFEL_API_KEY_LIVE", (self.duffel_api_key or "duffel_test"))
        if self.flights_mcp_path:
            env.setdefault("FLIGHTS_MCP_PATH", str(self.flights_mcp_path))
        return env

    def flights_command(self) -> tuple[str, list[str]]:
        """Return the executable/args for launching flights-mcp."""
        return (
            self.python_executable or sys.executable,
            ["-m", "flights.server"],
        )

    def resolve_flights_cwd(self) -> Path | None:
        """Return the working directory for the flights-mcp server."""
        if self.flights_mcp_path:
            return Path(self.flights_mcp_path).resolve()
        # Default to repo clone that lives next to this project
        candidate = Path(__file__).resolve().parent.parent / "flights-mcp"
        return candidate if candidate.exists() else None


def get_settings() -> Settings:
    """FastAPI dependency helper."""
    return Settings()  # type: ignore[call-arg]

