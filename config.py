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

    # ── vCenter / On-Premises discovery settings ──────────────────────────
    vcenter_host:      str   = ""      # vCenter FQDN or IP, e.g. vcsa.corp.local
    vcenter_user:      str   = ""      # e.g. administrator@vsphere.local
    vcenter_password:  str   = ""      # stored only in .env, never logged
    vcenter_port:      int   = 443
    vcenter_ssl_verify: bool = True    # set False to accept self-signed vCenter cert
    vcenter_datacenter: str  = ""      # leave blank to discover all datacenters
    vcenter_thumbprint: str  = ""      # SHA-1 thumbprint for certificate pinning

    # ── Guest OS discovery (SSH) ──────────────────────────────────────────
    guest_ssh_user:    str   = ""      # default SSH username for guest OS probes
    guest_ssh_key:     str   = ""      # path to private key file
    guest_ssh_password: str  = ""      # password auth (key preferred)
    guest_ssh_timeout: int   = 30      # seconds

    # ── VM migration target (Azure Migrate) ───────────────────────────────
    azure_migrate_subscription: str = ""
    azure_migrate_resource_group: str = ""
    azure_migrate_project: str = ""

    # ── File-import fallback ──────────────────────────────────────────────
    # If vCenter is unavailable the user can supply an Excel/CSV inventory file
    vcenter_import_file: str  = ""     # path to .xlsx / .csv VM inventory file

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
        # vCenter
        vcenter_host       = os.getenv("VCENTER_HOST",                 ""),
        vcenter_user       = os.getenv("VCENTER_USER",                 ""),
        vcenter_password   = os.getenv("VCENTER_PASSWORD",             ""),
        vcenter_port       = int(os.getenv("VCENTER_PORT",             "443")),
        vcenter_ssl_verify = os.getenv("VCENTER_SSL_VERIFY",           "true").lower() == "true",
        vcenter_datacenter = os.getenv("VCENTER_DATACENTER",           ""),
        vcenter_thumbprint = os.getenv("VCENTER_THUMBPRINT",           ""),
        # Guest OS SSH
        guest_ssh_user     = os.getenv("GUEST_SSH_USER",               ""),
        guest_ssh_key      = os.getenv("GUEST_SSH_KEY",                ""),
        guest_ssh_password = os.getenv("GUEST_SSH_PASSWORD",           ""),
        guest_ssh_timeout  = int(os.getenv("GUEST_SSH_TIMEOUT",        "30")),
        # Azure Migrate
        azure_migrate_subscription  = os.getenv("AZURE_MIGRATE_SUBSCRIPTION",   ""),
        azure_migrate_resource_group= os.getenv("AZURE_MIGRATE_RESOURCE_GROUP",  ""),
        azure_migrate_project       = os.getenv("AZURE_MIGRATE_PROJECT",         ""),
        # File import
        vcenter_import_file= os.getenv("VCENTER_IMPORT_FILE",          ""),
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
        # vCenter
        f"VCENTER_HOST={cfg.vcenter_host}",
        f"VCENTER_USER={cfg.vcenter_user}",
        f"VCENTER_PASSWORD={cfg.vcenter_password}",
        f"VCENTER_PORT={cfg.vcenter_port}",
        f"VCENTER_SSL_VERIFY={str(cfg.vcenter_ssl_verify).lower()}",
        f"VCENTER_DATACENTER={cfg.vcenter_datacenter}",
        f"VCENTER_THUMBPRINT={cfg.vcenter_thumbprint}",
        # Guest SSH
        f"GUEST_SSH_USER={cfg.guest_ssh_user}",
        f"GUEST_SSH_KEY={cfg.guest_ssh_key}",
        f"GUEST_SSH_TIMEOUT={cfg.guest_ssh_timeout}",
        # Azure Migrate
        f"AZURE_MIGRATE_SUBSCRIPTION={cfg.azure_migrate_subscription}",
        f"AZURE_MIGRATE_RESOURCE_GROUP={cfg.azure_migrate_resource_group}",
        f"AZURE_MIGRATE_PROJECT={cfg.azure_migrate_project}",
        # File import
        f"VCENTER_IMPORT_FILE={cfg.vcenter_import_file}",
    ]
    # Never persist SSH/vCenter passwords to .env in plain text — remind user
    _env_path.write_text("\n".join(lines) + "\n")
    # Passwords must be set in .env manually (VCENTER_PASSWORD=, GUEST_SSH_PASSWORD=)
