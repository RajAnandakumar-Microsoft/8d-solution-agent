"""
Configuration management for the 8D Solution Agent.

Loads environment variables and provides typed configuration objects.
"""

import logging
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger(__name__)


@dataclass
class AzureConfig:
    """Azure AI Foundry configuration."""

    project_endpoint: str
    agent_id: str
    subscription_id: str
    location: str

    def validate(self) -> None:
        """Validate that required configuration is present."""
        if not self.project_endpoint:
            logger.warning("Missing required config: AZURE_AIPROJECT_ENDPOINT — agent will not connect")
        if not self.agent_id:
            logger.warning("Missing required config: AZURE_AGENT_ID — agent will not connect")


@dataclass
class SearchConfig:
    """Azure AI Search (RAG) configuration."""

    endpoint: str
    index_name: str
    api_key: str
    openai_endpoint: str
    embedding_deployment: str


@dataclass
class AgentConfig:
    """Agent behavior configuration."""

    max_tokens: int = 1500
    temperature: float = 0.3


@dataclass
class APIConfig:
    """FastAPI server configuration."""

    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list[str] = field(default_factory=lambda: ["https://localhost:3000"])
    api_key: str = ""


@dataclass
class AdminConfig:
    """Admin API configuration (prompt library editing)."""

    enable_admin_api: bool = False
    prompt_admin_token: str = ""


@dataclass
class AppConfig:
    """Root application configuration."""

    azure: AzureConfig
    search: SearchConfig
    agent: AgentConfig
    api: APIConfig
    admin: AdminConfig


def load_config() -> AppConfig:
    """
    Load configuration from environment variables.

    Looks for .env file in the current directory or parent directories.
    Returns typed AppConfig object.

    Raises:
        SystemExit: If required configuration is missing.
    """
    dotenv_path = Path.cwd() / ".env"
    if not dotenv_path.exists():
        dotenv_path = Path.cwd().parent / ".env"

    if dotenv_path.exists():
        load_dotenv(dotenv_path)
        logger.info("Loaded environment from %s", dotenv_path)
    else:
        logger.info("No .env file found, using system environment variables")

    azure_config = AzureConfig(
        project_endpoint=os.getenv("AZURE_AIPROJECT_ENDPOINT", ""),
        agent_id=os.getenv("AZURE_AGENT_ID", ""),
        subscription_id=os.getenv("AZURE_SUBSCRIPTION_ID", ""),
        location=os.getenv("AZURE_LOCATION", "eastus2"),
    )
    azure_config.validate()

    search_config = SearchConfig(
        endpoint=os.getenv("AZURE_SEARCH_ENDPOINT", ""),
        index_name=os.getenv("AZURE_SEARCH_INDEX", "eightd-index"),
        api_key=os.getenv("AZURE_SEARCH_API_KEY", ""),
        openai_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT", ""),
        embedding_deployment=os.getenv(
            "AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-ada-002"
        ),
    )

    agent_config = AgentConfig(
        max_tokens=int(os.getenv("AGENT_MAX_TOKENS", "1500")),
        temperature=float(os.getenv("AGENT_TEMPERATURE", "0.3")),
    )

    cors_raw = os.getenv("API_CORS_ORIGINS", "https://localhost:3000")
    api_config = APIConfig(
        host=os.getenv("API_HOST", "0.0.0.0"),
        port=int(os.getenv("API_PORT", "8000")),
        cors_origins=[o.strip() for o in cors_raw.split(",")],
        api_key=os.getenv("API_KEY", ""),
    )

    enable_admin_api = os.getenv("ENABLE_ADMIN_API", "false").strip().lower() in {
        "1", "true", "yes", "on",
    }
    admin_config = AdminConfig(
        enable_admin_api=enable_admin_api,
        prompt_admin_token=os.getenv("PROMPT_ADMIN_TOKEN", ""),
    )
    if enable_admin_api and not admin_config.prompt_admin_token:
        # Refuse to start admin API without a token — see rubber-duck blocking issue 1.
        logger.error(
            "ENABLE_ADMIN_API=true but PROMPT_ADMIN_TOKEN is unset. "
            "Set a non-empty token or disable the admin API."
        )
        sys.exit(1)

    config = AppConfig(
        azure=azure_config,
        search=search_config,
        agent=agent_config,
        api=api_config,
        admin=admin_config,
    )
    logger.info("Configuration loaded successfully")
    return config
