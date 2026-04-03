#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════╗
║        MIGRATION AUTOPILOT — Agentic AI Platform                ║
║        Application & Infrastructure Discovery + Modernisation   ║
╚══════════════════════════════════════════════════════════════════╝

Usage:
    python main.py                # interactive setup wizard + run
    python main.py --auto         # auto-approve all gates
    python main.py --config-only  # only run API/model setup wizard
    python main.py --demo         # run with built-in demo portfolio
"""

from __future__ import annotations

import asyncio
import os
import sys
import getpass
from pathlib import Path
from typing import Any

# ── Rich for beautiful terminal UI ────────────────────────────────────────
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm, IntPrompt
from rich.rule import Rule
from rich.table import Table
from rich.text import Text
from rich import box, print as rprint

console = Console()


# ── Banner ────────────────────────────────────────────────────────────────

BANNER = r"""
  __  __ _                 _   _               _         _
 |  \/  (_) __ _ _ __ __ _| |_(_) ___  _ __   / \  _   _| |_ ___  _ __ (_) ___  _ __ 
 | |\/| | |/ _` | '__/ _` | __| |/ _ \| '_ \ / _ \| | | | __/ _ \| '_ \| |/ _ \| '__|
 | |  | | | (_| | | | (_| | |_| | (_) | | | / ___ \ |_| | || (_) | |_) | | (_) | |   
 |_|  |_|_|\__, |_|  \__,_|\__|_|\___/|_| |_/_/   \_\__,_|\__\___/| .__/|_|\___/|_|   
            |___/                                                   |_|                  
"""


def print_banner() -> None:
    console.print(Text(BANNER, style="bold cyan"))
    console.print(Panel(
        "[bold white]Agentic AI Platform for Application & Infrastructure Modernisation[/]\n"
        "[dim]Discovery → Analysis → Planning → Refactoring → Validation → Deployment[/]",
        border_style="cyan",
    ))
    console.print()


# ── Setup Wizard ──────────────────────────────────────────────────────────

def run_setup_wizard(skip_api_key: bool = False) -> "Config":
    """Interactive wizard to collect API key, provider, and model."""
    from config import (
        Config, OPENAI_MODELS, AZURE_MODELS,
        PROVIDER_CHOICES, save_config_to_env, load_config,
    )

    # Check if a config already exists
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        existing = load_config()
        if existing.api_key or skip_api_key:
            use_existing = Confirm.ask(
                f"\n[cyan]Found existing configuration[/] "
                f"(provider=[bold]{existing.provider}[/], model=[bold]{existing.model}[/]). "
                f"Use it?",
                default=True,
            )
            if use_existing:
                console.print("[green]✓ Using saved configuration[/]\n")
                return existing

    # In offline mode, skip API key and use defaults
    if skip_api_key:
        console.print("[dim]Offline mode — skipping API key, using gpt-4o as model label.[/]\n")
        return Config(
            provider       = "openai",
            api_key        = "offline-no-key",
            model          = "gpt-4o",
            portfolio_name = "Enterprise Portfolio",
            dry_run        = True,
            offline_mode   = True,
        )

    console.print(Rule("[bold cyan]API Configuration Wizard[/]"))
    console.print()

    # ── Provider selection ─────────────────────────────────────────────
    console.print("[bold]Step 1: Choose your LLM Provider[/]\n")
    provider_table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    provider_table.add_column("Key",  style="bold yellow", width=4)
    provider_table.add_column("Provider")
    provider_table.add_column("Notes", style="dim")
    provider_table.add_row("1", "OpenAI",       "Standard OpenAI API — gpt-4o, gpt-4-turbo, etc.")
    provider_table.add_row("2", "Azure OpenAI", "Azure-hosted OpenAI — enterprise compliance")
    provider_table.add_row("3", "Other",        "Any OpenAI-compatible endpoint")
    console.print(provider_table)
    console.print()

    provider_choice = Prompt.ask(
        "  Select provider",
        choices=["1", "2", "3"],
        default="1",
    )
    provider = PROVIDER_CHOICES[provider_choice]
    console.print(f"  [green]✓[/] Provider: [bold]{provider}[/]\n")

    # ── API key ────────────────────────────────────────────────────────
    console.print("[bold]Step 2: Enter your API Key[/]")
    console.print("  [dim](Input is hidden — the key will be saved to .env)[/]\n")
    api_key = getpass.getpass("  API Key: ").strip()
    if not api_key:
        console.print("[red]⚠  No API key provided. Using placeholder 'sk-demo'.[/]")
        api_key = "sk-demo"
    console.print("  [green]✓[/] API key captured\n")

    # ── Azure-specific settings ────────────────────────────────────────
    azure_endpoint   = ""
    azure_deployment = ""
    azure_api_version = "2024-12-01-preview"

    if provider == "azure_openai":
        console.print("[bold]Step 3: Azure OpenAI Settings[/]\n")
        azure_endpoint = Prompt.ask(
            "  Azure endpoint",
            default="https://YOUR_RESOURCE.openai.azure.com/",
        ).strip()
        azure_deployment = Prompt.ask(
            "  Deployment name",
            default="gpt-4o",
        ).strip()
        azure_api_version = Prompt.ask(
            "  API version",
            default="2024-12-01-preview",
        ).strip()
        console.print()

    # ── Model selection ────────────────────────────────────────────────
    step = "3" if provider != "azure_openai" else "4"
    console.print(f"[bold]Step {step}: Choose Model[/]\n")

    model_list = AZURE_MODELS if provider == "azure_openai" else OPENAI_MODELS
    model_table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    model_table.add_column("Key",   style="bold yellow", width=4)
    model_table.add_column("Model")
    model_table.add_column("Notes", style="dim")

    model_notes = {
        "gpt-4o":         "Recommended — best reasoning + tool use",
        "gpt-4o-mini":    "Faster & cheaper — good for analysis tasks",
        "gpt-4-turbo":    "High capability, 128K context",
        "gpt-4":          "Stable — lower context window",
        "gpt-3.5-turbo":  "Fastest + cheapest — limited reasoning",
        "gpt-35-turbo":   "Azure alias for gpt-3.5-turbo",
    }
    custom_option = str(len(model_list) + 1)
    for i, m in enumerate(model_list, 1):
        model_table.add_row(str(i), m, model_notes.get(m, ""))
    model_table.add_row(custom_option, "[dim]Custom (type your own)[/]", "")
    console.print(model_table)
    console.print()

    model_choice = Prompt.ask(
        "  Select model",
        choices=[str(i) for i in range(1, len(model_list) + 2)],
        default="1",
    )
    if model_choice == custom_option:
        model = Prompt.ask("  Model name").strip()
    else:
        model = model_list[int(model_choice) - 1]
    console.print(f"  [green]✓[/] Model: [bold]{model}[/]\n")

    # ── Portfolio name ─────────────────────────────────────────────────
    next_step = int(step) + 1
    console.print(f"[bold]Step {next_step}: Portfolio Settings[/]\n")
    portfolio_name = Prompt.ask(
        "  Portfolio name",
        default="Enterprise Portfolio",
    ).strip()
    dry_run = Confirm.ask(
        "  Run in [bold]dry-run[/] mode? "
        "(simulates tool calls — no real API/K8s calls needed)",
        default=True,
    )
    console.print()

    # ── Build & save config ────────────────────────────────────────────
    cfg = Config(
        provider          = provider,
        api_key           = api_key,
        model             = model,
        azure_endpoint    = azure_endpoint,
        azure_api_version = azure_api_version,
        azure_deployment  = azure_deployment,
        portfolio_name    = portfolio_name,
        dry_run           = dry_run,
    )
    save_config_to_env(cfg)
    console.print("[green]✓ Configuration saved to .env[/]\n")
    return cfg


# ── Portfolio Input ────────────────────────────────────────────────────────

DEMO_PORTFOLIO: list[dict[str, Any]] = [
    {"name": "payments-api",     "repo_url": "https://github.com/acme/payments-api",     "criticality": "P1", "team": "payments-team"},
    {"name": "auth-service",     "repo_url": "https://github.com/acme/auth-service",     "criticality": "P1", "team": "identity-team"},
    {"name": "notification-svc", "repo_url": "https://github.com/acme/notification-svc", "criticality": "P2", "team": "comms-team"},
    {"name": "reporting-worker", "repo_url": "https://github.com/acme/reporting-worker", "criticality": "P2", "team": "data-team"},
    {"name": "admin-portal",     "repo_url": "https://github.com/acme/admin-portal",     "criticality": "P3", "team": "ops-team"},
    {"name": "legacy-erp",       "repo_url": "https://github.com/acme/legacy-erp",       "criticality": "P1", "team": "erp-team"},
]


def collect_portfolio_input(use_demo: bool = False) -> list[dict[str, Any]]:
    """Collect application portfolio from user or return demo data."""
    if use_demo:
        console.print(Panel(
            "\n".join(
                f"  [cyan]{a['name']}[/]  [{a['criticality']}]  "
                f"[dim]{a['repo_url']}[/]"
                for a in DEMO_PORTFOLIO
            ),
            title="[bold]Demo Portfolio — 6 Applications[/]",
            border_style="cyan",
        ))
        console.print()
        return DEMO_PORTFOLIO

    console.print(Rule("[bold cyan]Portfolio Input[/]"))
    console.print()
    console.print(
        "Enter your application portfolio.\n"
        "For each app supply: [cyan]name[/], [cyan]git repo URL[/], "
        "[cyan]business criticality[/] (P1/P2/P3), [cyan]team owner[/].\n"
        "Type [bold yellow]done[/] when finished, or [bold yellow]demo[/] to use built-in demo apps.\n"
    )

    apps: list[dict[str, Any]] = []
    idx = 1

    while True:
        console.print(f"[bold]App {idx}[/]")
        name = Prompt.ask("  Name (or 'done'/'demo')").strip()

        if name.lower() == "done":
            if not apps:
                console.print("[yellow]No apps entered. Using demo portfolio.[/]\n")
                return DEMO_PORTFOLIO
            break
        if name.lower() == "demo":
            console.print("[cyan]Switching to demo portfolio.[/]\n")
            return DEMO_PORTFOLIO

        repo_url    = Prompt.ask("  Git repo URL",         default=f"https://github.com/acme/{name}").strip()
        criticality = Prompt.ask("  Criticality",          choices=["P1","P2","P3"], default="P2")
        team        = Prompt.ask("  Team owner",           default="platform-team").strip()

        apps.append({
            "name":        name,
            "repo_url":    repo_url,
            "criticality": criticality,
            "team":        team,
        })
        console.print(f"  [green]✓[/] Added: {name}\n")
        idx += 1

    return apps


# ── Run options ────────────────────────────────────────────────────────────

def prompt_run_options() -> dict[str, Any]:
    """Prompt user for workflow run options."""
    console.print(Rule("[bold cyan]Run Options[/]"))
    console.print()

    auto_approve = Confirm.ask(
        "  Auto-approve all human gates? "
        "[dim](yes = fully automated, no = you review each gate)[/]",
        default=False,
    )

    wave_limit_str = Prompt.ask(
        "  Limit waves to process (0 = all waves)",
        default="0",
    ).strip()
    wave_limit = int(wave_limit_str) if wave_limit_str.isdigit() else 0

    console.print()
    return {
        "auto_approve": auto_approve,
        "wave_limit":   wave_limit if wave_limit > 0 else None,
    }


# ── Main ───────────────────────────────────────────────────────────────────

async def main(
    auto:        bool = False,
    config_only: bool = False,
    demo:        bool = False,
    offline:     bool = False,
) -> None:
    """Main async entry point."""
    print_banner()

    if offline:
        console.print(Panel(
            "[bold yellow]OFFLINE / NO-API-KEY MODE[/]\n"
            "All LLM narrative calls replaced with template responses.\n"
            "All 17 tool handlers run in dry-run simulation.\n"
            "[dim]Pass a real API key (omit --offline) for full LLM-powered analysis.[/]",
            border_style="yellow",
            title="[yellow]Demo Mode[/]",
        ))
        console.print()

    # ── 1. Setup wizard ─────────────────────────────────────────────────
    cfg = run_setup_wizard(skip_api_key=offline)

    if config_only:
        console.print("[green]Configuration complete. Exiting (--config-only).[/]")
        return

    # Apply offline mode to config
    if offline:
        cfg.offline_mode = True
        cfg.dry_run      = True
        if not cfg.api_key:
            cfg.api_key  = "offline-no-key"

    # ── 2. Portfolio input ─────────────────────────────────────────────
    apps_input = collect_portfolio_input(use_demo=demo)
    if not apps_input:
        console.print("[red]No applications to process.[/]")
        return

    # ── 3. Run options ─────────────────────────────────────────────────
    if auto:
        run_opts = {"auto_approve": True, "wave_limit": None}
    else:
        run_opts = prompt_run_options()

    # ── Confirmation ───────────────────────────────────────────────────
    console.print(Panel(
        f"[bold]Portfolio:[/]    {cfg.portfolio_name}\n"
        f"[bold]Provider:[/]     {cfg.provider}\n"
        f"[bold]Model:[/]        {cfg.model}\n"
        f"[bold]Dry-run:[/]      {'Yes (simulated tools)' if cfg.dry_run else '[bold red]No (live API calls)[/bold red]'}\n"
        f"[bold]Offline:[/]      {'[yellow]Yes (template responses, no LLM)[/yellow]' if (offline or cfg.offline_mode) else 'No (live LLM calls)'}\n"
        f"[bold]Applications:[/] {len(apps_input)}\n"
        f"[bold]Auto-approve:[/] {run_opts['auto_approve']}\n"
        f"[bold]Wave limit:[/]   {run_opts['wave_limit'] or 'all'}",
        title="[bold]Run Summary[/]",
        border_style="blue",
    ))
    console.print()

    if not run_opts["auto_approve"]:
        if not Confirm.ask("  Start the workflow?", default=True):
            console.print("[yellow]Workflow cancelled.[/]")
            return

    console.print()
    console.print(Rule("[bold green]Workflow Starting[/]"))
    console.print()

    # ── 4. Launch orchestrator ─────────────────────────────────────────
    from agents.orchestrator import MasterOrchestrator
    from reports.generator import generate_reports

    orchestrator = MasterOrchestrator(
        config       = cfg,
        auto_approve = run_opts["auto_approve"],
    )

    try:
        state = await orchestrator.run_portfolio(
            apps_input = apps_input,
            wave_limit = run_opts.get("wave_limit"),
        )

        # ── 5. Generate reports ────────────────────────────────────────
        console.print(Rule("[bold cyan]Generating Reports[/]"))
        report_paths = generate_reports(state, cfg.reports_dir)

        console.print("\n[bold green]Reports generated:[/]")
        for name, path in report_paths.items():
            console.print(f"  [cyan]{name}:[/] {path}")
        console.print()

    except KeyboardInterrupt:
        console.print("\n[yellow]Workflow interrupted by user.[/]")
        sys.exit(0)
    except Exception as exc:
        console.print(f"\n[bold red]Error:[/] {exc}")
        import traceback
        console.print_exception()
        sys.exit(1)


# ── CLI argument parsing ───────────────────────────────────────────────────

def parse_args() -> dict[str, bool]:
    args = sys.argv[1:]
    return {
        "auto":        "--auto"        in args or "-a" in args,
        "config_only": "--config-only" in args or "-c" in args,
        "demo":        "--demo"        in args or "-d" in args,
        "offline":     "--offline"     in args or "-o" in args,
    }


if __name__ == "__main__":
    flags = parse_args()
    asyncio.run(main(**flags))
