"""
Migration Autopilot — Configuration Manager
Loads API credentials and model settings from environment / .env file.
Provides a runtime Config object shared across all agents.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load .env if present (local dev); do NOT override values already in env
_env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=_env_path, override=False)


# ---------------------------------------------------------------------------
# Available model presets (shown in the setup wizard)
# ---------------------------------------------------------------------------

OPENAI_MODELS = [
    "gpt-4o",
    "gpt-4o-mini",
    "gpt-4-turbo",
    "gpt-4",
    "gpt-3.5-turbo",
]

AZURE_MODELS = [
    "gpt-4o",
    "gpt-4o-mini",
    "gpt-4-turbo",
    "gpt-4",
    "gpt-35-turbo",
]

PROVIDER_CHOICES = {
    "1": "openai",
    "2": "azure_openai",
    "3": "other",
}


# ---------------------------------------------------------------------------
# Dataclass — runtime config
# ---------------------------------------------------------------------------

@dataclass
class Config:
    # LLM provider
    provider:          str   = "openai"    # openai | azure_openai
    api_key:           str   = ""
    model:             str   = "gpt-4o"

    # Azure OpenAI extras
    azure_endpoint:    str   = ""
    azure_api_version: str   = "2024-12-01-preview"
    azure_deployment:  str   = ""

    # Operational settings
    max_tokens:        int   = 4096
    temperature:       float = 0.1     # low temp for deterministic agent outputs
    max_retries:       int   = 3
    timeout_seconds:   int   = 120

    # Portfolio settings
    portfolio_name:    str   = "Enterprise Portfolio"
    max_parallel_apps: int   = 5

    # Gated tool runner (simulated)
    dry_run:           bool  = True    # when True, tools simulate outputs
    offline_mode:      bool  = False   # when True, skip LLM calls (template responses) — demo without API key

    # SSL / TLS settings (needed behind corporate MITM proxies)
    ssl_verify:        bool  = True    # set False to disable cert verification
    ssl_cert_path:     str   = ""      # path to custom CA bundle (.pem) for corporate proxy

    # Path helpers
    reports_dir:       str   = field(default_factory=lambda: str(
        Path(__file__).parent / "reports"
    ))


def load_config() -> Config:
    """Build Config from environment variables (populated after setup wizard)."""
    cfg = Config(
        provider           = os.getenv("AUTOPILOT_PROVIDER",          "openai"),
        api_key            = os.getenv("AUTOPILOT_API_KEY",            ""),
        model              = os.getenv("AUTOPILOT_MODEL",              "gpt-4o"),
        azure_endpoint     = os.getenv("AUTOPILOT_AZURE_ENDPOINT",     ""),
        azure_api_version  = os.getenv("AUTOPILOT_AZURE_API_VERSION",  "2024-12-01-preview"),
        azure_deployment   = os.getenv("AUTOPILOT_AZURE_DEPLOYMENT",   ""),
        max_tokens         = int(os.getenv("AUTOPILOT_MAX_TOKENS",     "4096")),
        temperature        = float(os.getenv("AUTOPILOT_TEMPERATURE",  "0.1")),
        max_retries        = int(os.getenv("AUTOPILOT_MAX_RETRIES",    "3")),
        portfolio_name     = os.getenv("AUTOPILOT_PORTFOLIO_NAME",     "Enterprise Portfolio"),
        dry_run            = os.getenv("AUTOPILOT_DRY_RUN",            "true").lower() == "true",
        offline_mode       = os.getenv("AUTOPILOT_OFFLINE",            "false").lower() == "true",
        ssl_verify         = os.getenv("AUTOPILOT_SSL_VERIFY",         "true").lower() == "true",
        ssl_cert_path      = os.getenv("AUTOPILOT_SSL_CERT_PATH",      ""),
    )
    return cfg


def save_config_to_env(cfg: Config) -> None:
    """Persist config values to .env for future sessions."""
    lines = [
        f"AUTOPILOT_PROVIDER={cfg.provider}",
        f"AUTOPILOT_API_KEY={cfg.api_key}",
        f"AUTOPILOT_MODEL={cfg.model}",
        f"AUTOPILOT_AZURE_ENDPOINT={cfg.azure_endpoint}",
        f"AUTOPILOT_AZURE_API_VERSION={cfg.azure_api_version}",
        f"AUTOPILOT_AZURE_DEPLOYMENT={cfg.azure_deployment}",
        f"AUTOPILOT_MAX_TOKENS={cfg.max_tokens}",
        f"AUTOPILOT_TEMPERATURE={cfg.temperature}",
        f"AUTOPILOT_MAX_RETRIES={cfg.max_retries}",
        f"AUTOPILOT_PORTFOLIO_NAME={cfg.portfolio_name}",
        f"AUTOPILOT_DRY_RUN={str(cfg.dry_run).lower()}",
        f"AUTOPILOT_SSL_VERIFY={str(cfg.ssl_verify).lower()}",
        f"AUTOPILOT_SSL_CERT_PATH={cfg.ssl_cert_path}",
    ]
    _env_path.write_text("\n".join(lines) + "\n")
