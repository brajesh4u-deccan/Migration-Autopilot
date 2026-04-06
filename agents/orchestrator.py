"""
Migration Autopilot — Master Orchestrator Agent + Workflow State Machine

Drives the end-to-end workflow:
  idle → discovery → analysis → planning
       → (per-wave) refactoring → validation → complete

The orchestrator coordinates all specialist agents and enforces
human-approval gates at each phase transition.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Any

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
from rich.table import Table
from rich import box

from agents.base_agent import BaseAgent
from agents.discovery_agent import DiscoveryAgent
from agents.analysis_agent import AnalysisAgent
from agents.planning_agent import PlanningAgent
from agents.refactoring_agent import RefactoringAgent
from agents.validation_agent import ValidationAgent
from config import Config
from models.schema import MigrationStatus, PortfolioState
from tools.registry import register_all_tools
from tools.runner import GatedToolRunner


console = Console()


# ---------------------------------------------------------------------------
# Approval gate (simulated human-in-the-loop)
# ---------------------------------------------------------------------------

async def request_approval(
    phase:   str,
    summary: str,
    auto_approve: bool = False,
) -> bool:
    """
    Present an approval request.  In auto_approve mode (non-interactive),
    always returns True.  Otherwise prompts the human.
    """
    console.print(Panel(
        f"[bold yellow]⏸  HUMAN APPROVAL REQUIRED — {phase.upper()}[/]\n\n"
        f"{summary}\n\n"
        + ("[dim]Auto-approving (non-interactive mode)[/]" if auto_approve
           else "[bold]Approve? (yes/no/details):[/]"),
        title="[yellow]Approval Gate[/]",
        border_style="yellow",
    ))

    if auto_approve:
        await asyncio.sleep(0.5)
        console.print("[green]✅ Auto-approved[/]\n")
        return True

    while True:
        choice = input("  Enter [yes/no]: ").strip().lower()
        if choice in ("yes", "y"):
            console.print("[green]✅ Approved by user[/]\n")
            return True
        if choice in ("no", "n"):
            console.print("[red]❌ Rejected by user[/]\n")
            return False
        console.print("[dim]Please enter yes or no[/]")


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

class MasterOrchestrator:
    """
    Drives the complete migration workflow for a portfolio.
    Instantiates all agents, registers tools, and enforces gate logic.
    """

    def __init__(self, config: Config, auto_approve: bool = False) -> None:
        self.config       = config
        self.auto_approve = auto_approve
        self.state        = PortfolioState(portfolio_name=config.portfolio_name)

        # Gated tool runner shared across all agents
        self.runner = GatedToolRunner(self.state, dry_run=config.dry_run)
        register_all_tools(self.runner)

        # Instantiate all agents
        self.discovery   = DiscoveryAgent(config, self.runner, self.state)
        self.analysis    = AnalysisAgent(config, self.runner, self.state)
        self.planning    = PlanningAgent(config, self.runner, self.state)
        self.refactoring = RefactoringAgent(config, self.runner, self.state)
        self.validation  = ValidationAgent(config, self.runner, self.state)

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def run_portfolio(
        self,
        apps_input:   list[dict[str, Any]],
        wave_limit:   int | None = None,
        infra_only:   bool = False,
        on_progress:  Callable[[str, str], None] | None = None,
    ) -> PortfolioState:
        """
        Execute the full migration workflow.

        Steps:
        1. Discovery
        2. [Gate] Architecture review
        3. Analysis
        4. [Gate] Analysis review
        5. Planning
        6. [Gate] Wave plan approval
        7. Per-wave: Refactoring → [Gate] PR Review → Validation → [Gate] Sign-off
           (steps 7+ skipped when infra_only=True)
        """
        def notify(phase: str, msg: str) -> None:
            if on_progress:
                on_progress(phase, msg)
            console.print(f"  [cyan]→[/] {msg}")

        # ── PHASE 1: DISCOVERY ─────────────────────────────────────────
        # Choose discovery path:
        #   vCenter mode  — vcenter_host set in config, or vcenter_import_file set
        #   Default mode  — git repos + cloud inventory + K8s + APM
        use_vcenter = bool(
            self.config.vcenter_host or self.config.vcenter_import_file
        )

        if use_vcenter:
            source_label = (
                f"file import: {self.config.vcenter_import_file}"
                if self.config.vcenter_import_file
                else f"vCenter: {self.config.vcenter_host}"
            )
            self._print_phase_header(
                "1", "DISCOVERY",
                f"On-premises VM discovery via {source_label}",
            )
            notify("discovery", f"Discovering on-prem VMs from {source_label}…")

            vcenter_params: dict[str, Any] = {}
            if self.config.vcenter_host:
                vcenter_params = {
                    "vcenter_host":       self.config.vcenter_host,
                    "vcenter_user":       self.config.vcenter_user,
                    "vcenter_password":   self.config.vcenter_password,
                    "vcenter_port":       self.config.vcenter_port,
                    "vcenter_ssl_verify": self.config.vcenter_ssl_verify,
                    "vcenter_datacenter": self.config.vcenter_datacenter,
                }

            ssh_params: dict[str, Any] | None = None
            if self.config.guest_ssh_user:
                ssh_params = {
                    "ssh_user":     self.config.guest_ssh_user,
                    "ssh_port":     22,
                    "timeout":      self.config.guest_ssh_timeout,
                }
                if self.config.guest_ssh_key:
                    ssh_params["ssh_key"] = self.config.guest_ssh_key
                elif self.config.guest_ssh_password:
                    ssh_params["ssh_password"] = self.config.guest_ssh_password

            with self._spinner("Discovering on-premises VMs"):
                discovered = await self.discovery.discover_vcenter_portfolio(
                    vcenter_params = vcenter_params,
                    ssh_params     = ssh_params,
                    import_file    = self.config.vcenter_import_file or None,
                )

        else:
            self._print_phase_header("1", "DISCOVERY", "Crawling repos, cloud inventory, K8s & APM")
            notify("discovery", f"Discovering {len(apps_input)} applications…")

            with self._spinner("Discovering applications"):
                discovered = await self.discovery.discover_portfolio(apps_input)

        self._print_phase_summary("Discovery", f"{len(discovered)} applications discovered")

        approved = await request_approval(
            "Discovery Review",
            self._discovery_summary(),
            self.auto_approve,
        )
        if not approved:
            console.print("[red]Workflow halted at Discovery gate.[/]")
            return self.state

        # ── PHASE 2: ANALYSIS ─────────────────────────────────────────
        self._print_phase_header("2", "ANALYSIS", "SAST, SBOM, CVE correlation, MRS scoring")
        notify("analysis", "Running security scans and computing readiness scores…")

        with self._spinner("Analysing portfolio"):
            analysis_results = await self.analysis.analyse_portfolio()

        self._print_analysis_table()

        approved = await request_approval(
            "Analysis Review",
            self._analysis_summary(),
            self.auto_approve,
        )
        if not approved:
            console.print("[red]Workflow halted at Analysis gate.[/]")
            return self.state

        # ── PHASE 3: PLANNING ─────────────────────────────────────────
        self._print_phase_header("3", "PLANNING", "Wave sequencing, 6R strategy, roadmap")
        notify("planning", "Generating migration wave plan and roadmap…")

        with self._spinner("Building migration plan"):
            plan = await self.planning.plan_portfolio()

        self._print_wave_table(plan)

        approved = await request_approval(
            "Migration Plan Approval",
            f"Wave plan generated: {len(plan.waves)} waves, {plan.total_apps} apps.\n"
            f"Roadmap: {plan.roadmap_summary[:300]}",
            self.auto_approve,
        )
        if not approved:
            console.print("[red]Workflow halted at Planning gate.[/]")
            return self.state

        # ── PHASES 4–5: REFACTORING & VALIDATION (per wave) ───────────
        # Skipped in infra_only mode — VM wave plan is the final output.
        if infra_only:
            console.print(Panel(
                f"[bold green]Infrastructure Migration Plan Complete[/]\n\n"
                f"[bold]Waves:[/]   {len(plan.waves)}\n"
                f"[bold]VMs:[/]     {plan.total_apps}\n\n"
                "[dim]Application refactoring and Kubernetes manifest generation skipped "
                "(--infra-only mode).\n"
                "To migrate VMs, use the vm_migration tool with action=replicate, then cutover.[/]",
                title="[bold cyan]VM Migration Ready[/]",
                border_style="cyan",
            ))
            self.state.phase = "complete"
            self._print_final_summary()
            return self.state

        max_wave = plan.waves[-1].wave_number if plan.waves else 1
        limit    = min(wave_limit or max_wave, max_wave)

        for wave in plan.waves:
            if wave.wave_number > limit:
                break

            wnum = wave.wave_number
            wapps = [
                n for n, a in self.state.applications.items()
                if a.wave == wnum
            ]
            if not wapps:
                continue

            # ── Refactoring
            self._print_phase_header(
                f"4.{wnum}", "REFACTORING",
                f"Wave {wnum}: {', '.join(wapps)}"
            )
            notify("refactoring", f"Generating artifacts for wave {wnum}…")

            with self._spinner(f"Refactoring wave {wnum} ({len(wapps)} apps)"):
                refact_results = await self.refactoring.refactor_wave(wnum)

            self._print_artifacts_table(wnum, refact_results)

            approved = await request_approval(
                f"PR Review — Wave {wnum}",
                f"Wave {wnum} refactoring complete: {len(refact_results)} PRs ready for review.",
                self.auto_approve,
            )
            if not approved:
                notify("refactoring", f"Wave {wnum} PR rejected — skipping validation.")
                continue

            # ── Validation
            self._print_phase_header(
                f"5.{wnum}", "VALIDATION",
                f"Wave {wnum}: policy checks + evidence packs"
            )
            notify("validation", f"Validating wave {wnum} artifacts…")

            with self._spinner(f"Validating wave {wnum}"):
                val_results = await self.validation.validate_wave(wnum)

            self._print_validation_table(wnum, val_results)

            # Mark migrated (if all pass)
            for n, vr in val_results.items():
                if vr.all_tests_passed:
                    self.state.applications[n].status = MigrationStatus.MIGRATED

            approved = await request_approval(
                f"Wave {wnum} Sign-off",
                self._wave_validation_summary(wnum, val_results),
                self.auto_approve,
            )
            if not approved:
                notify("validation", f"Wave {wnum} sign-off rejected.")

        # ── COMPLETE ─────────────────────────────────────────────────
        self.state.phase = "complete"
        self._print_final_summary()
        return self.state

    # ------------------------------------------------------------------
    # Rich display helpers
    # ------------------------------------------------------------------

    def _spinner(self, label: str):
        return Progress(
            SpinnerColumn(), TextColumn(f"[cyan]{label}…"),
            TimeElapsedColumn(), transient=True, console=console
        )

    def _print_phase_header(self, num: str, title: str, subtitle: str) -> None:
        console.print(Panel(
            f"[bold white]{title}[/]\n[dim]{subtitle}[/]",
            title=f"[bold blue]Phase {num}[/]",
            border_style="blue",
        ))

    def _print_phase_summary(self, phase: str, msg: str) -> None:
        console.print(f"  [green]✓[/] {phase}: {msg}\n")

    def _print_analysis_table(self) -> None:
        t = Table(title="Portfolio Analysis Results", box=box.ROUNDED, show_header=True)
        t.add_column("Application",   style="cyan",  no_wrap=True)
        t.add_column("MRS",           justify="right")
        t.add_column("Status",        justify="center")
        t.add_column("Criticality",   justify="center")
        t.add_column("CVEs",          justify="right", style="red")
        t.add_column("SAST Findings", justify="right", style="yellow")

        for name, result in self.state.analysis_results.items():
            app     = self.state.applications.get(name)
            mrs     = result.readiness_score
            mrs_str = f"[green]{mrs:.1f}[/]" if mrs >= 75 else (
                      f"[yellow]{mrs:.1f}[/]" if mrs >= 50 else f"[red]{mrs:.1f}[/]")
            t.add_row(
                name,
                mrs_str,
                result.recommendations[0] if result.recommendations else "—",
                app.business_criticality.value if app else "?",
                str(len(result.vulnerabilities)),
                str(len(result.security_findings)),
            )
        console.print(t)
        console.print()

    def _print_wave_table(self, plan) -> None:
        t = Table(title="Migration Wave Plan", box=box.ROUNDED)
        t.add_column("Wave", justify="center", style="bold")
        t.add_column("Applications", style="cyan")
        t.add_column("Est. Days", justify="right")
        t.add_column("Rationale")

        for w in plan.waves:
            app_names = [
                n for n, a in self.state.applications.items()
                if a.wave == w.wave_number
            ]
            t.add_row(
                str(w.wave_number),
                ", ".join(app_names),
                str(w.estimated_days),
                w.rationale[:80] + "…" if len(w.rationale) > 80 else w.rationale,
            )
        console.print(t)
        console.print()

    def _print_artifacts_table(self, wave: int, results: dict) -> None:
        t = Table(title=f"Wave {wave} — Generated Artifacts", box=box.SIMPLE)
        t.add_column("Application", style="cyan")
        t.add_column("Artifacts Generated", style="green")
        for name, r in results.items():
            t.add_row(name, ", ".join(a.artifact_type for a in r.artifacts))
        console.print(t)
        console.print()

    def _print_validation_table(self, wave: int, results: dict) -> None:
        t = Table(title=f"Wave {wave} — Validation Results", box=box.SIMPLE)
        t.add_column("Application", style="cyan")
        t.add_column("Tests",       justify="center")
        t.add_column("Policy",      justify="center")
        t.add_column("Overall",     justify="center")
        for name, vr in results.items():
            tests  = "✅" if vr.image_scan_clean else "❌"
            policy = "✅" if all(p.compliant for p in vr.policy_checks) else "⚠️"
            overall = "[green]PASS[/]" if vr.all_tests_passed else "[red]FAIL[/]"
            t.add_row(name, tests, policy, overall)
        console.print(t)
        console.print()

    def _print_final_summary(self) -> None:
        apps     = list(self.state.applications.values())
        migrated = sum(1 for a in apps if a.status == MigrationStatus.MIGRATED)
        failed   = sum(1 for a in apps if a.status == MigrationStatus.FAILED)
        total    = len(apps)
        evidence = len(self.state.evidence_records)
        audit    = len(self.state.audit_log)

        console.print(Panel(
            f"[bold green]Migration Autopilot — Run Complete[/]\n\n"
            f"  Portfolio:      {self.config.portfolio_name}\n"
            f"  Total Apps:     {total}\n"
            f"  Migrated:       [green]{migrated}[/]\n"
            f"  Failed:         [red]{failed}[/]\n"
            f"  Evidence Recs:  {evidence}\n"
            f"  Audit Entries:  {audit}\n\n"
            f"  Reports saved to: reports/",
            title="[bold green]✅ Complete[/]",
            border_style="green",
        ))

    # ------------------------------------------------------------------
    # Summary text helpers (for approval gates)
    # ------------------------------------------------------------------

    def _discovery_summary(self) -> str:
        apps = list(self.state.applications.values())
        return (
            f"Discovered {len(apps)} applications.\n"
            + "\n".join(
                f"  • {a.name} — {', '.join(a.tech_stack.languages)} "
                f"[{a.business_criticality.value}]"
                for a in apps[:10]
            )
            + (f"\n  … and {len(apps) - 10} more" if len(apps) > 10 else "")
        )

    def _analysis_summary(self) -> str:
        results = list(self.state.analysis_results.values())
        avg_mrs = sum(r.readiness_score for r in results) / max(len(results), 1)
        total_cves = sum(len(r.vulnerabilities) for r in results)
        return (
            f"Analysis complete for {len(results)} applications.\n"
            f"  Average MRS: {avg_mrs:.1f}/100\n"
            f"  Total CVEs:  {total_cves}\n"
            f"  Ready (MRS≥75): {sum(1 for r in results if r.readiness_score >= 75)} apps"
        )

    def _wave_validation_summary(self, wave: int, results: dict) -> str:
        passed = sum(1 for v in results.values() if v.all_tests_passed)
        return (
            f"Wave {wave} validation: {passed}/{len(results)} passed.\n"
            + "\n".join(
                f"  • {n}: {'✅ PASS' if v.all_tests_passed else '❌ FAIL'} — {v.evidence_summary[:80]}"
                for n, v in results.items()
            )
        )
