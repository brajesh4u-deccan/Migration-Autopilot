"""Report generator — writes portfolio reports to the reports/ directory"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from models.schema import MigrationStatus, PortfolioState


def generate_reports(state: PortfolioState, reports_dir: str = "reports") -> dict[str, str]:
    """
    Generate JSON + text reports from portfolio state.
    Returns a dict of {report_name: file_path}.
    """
    output: dict[str, str] = {}
    rdir = Path(reports_dir)
    rdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")

    # ── Portfolio summary JSON ─────────────────────────────────────────
    summary = {
        "portfolio_name": state.portfolio_name,
        "generated_at":   datetime.utcnow().isoformat(),
        "phase":          state.phase,
        "applications":   [
            {
                "name":               a.name,
                "status":             a.status.value,
                "wave":               a.wave,
                "migration_strategy": a.migration_strategy.value if a.migration_strategy else None,
                "readiness_score":    a.readiness_score,
                "business_criticality": a.business_criticality.value,
                "tech_stack":         {
                    "languages":  a.tech_stack.languages,
                    "frameworks": a.tech_stack.frameworks,
                },
            }
            for a in state.applications.values()
        ],
        "wave_plan":      {
            "total_apps":  state.migration_plan.total_apps if state.migration_plan else 0,
            "total_waves": len(state.migration_plan.waves) if state.migration_plan else 0,
            "roadmap":     state.migration_plan.roadmap_summary if state.migration_plan else "",
        },
        "statistics": {
            "total":     len(state.applications),
            "migrated":  sum(1 for a in state.applications.values() if a.status == MigrationStatus.MIGRATED),
            "failed":    sum(1 for a in state.applications.values() if a.status == MigrationStatus.FAILED),
            "avg_mrs":   (
                sum(a.readiness_score or 0 for a in state.applications.values())
                / max(len(state.applications), 1)
            ),
        },
    }
    p = rdir / f"portfolio_summary_{ts}.json"
    p.write_text(json.dumps(summary, indent=2, default=str))
    output["portfolio_summary"] = str(p)

    # ── Per-app refactoring artifacts ─────────────────────────────────
    for app_name, rr in state.refactoring_results.items():
        app_dir = rdir / "artifacts" / app_name
        app_dir.mkdir(parents=True, exist_ok=True)
        for art in rr.artifacts:
            safe_name = art.filename.replace("/", "_")
            art_path  = app_dir / safe_name
            art_path.write_text(art.content)
        if rr.pr_description:
            (app_dir / "PR_DESCRIPTION.md").write_text(rr.pr_description)
    if state.refactoring_results:
        output["artifacts_dir"] = str(rdir / "artifacts")

    # ── Validation evidence packs ─────────────────────────────────────
    for app_name, vr in state.validation_results.items():
        evid = {
            "application":     app_name,
            "all_tests_passed":vr.all_tests_passed,
            "test_results":    [t.model_dump() for t in vr.test_results],
            "policy_checks":   [p.model_dump() for p in vr.policy_checks],
            "evidence_summary":vr.evidence_summary,
            "generated_at":    datetime.utcnow().isoformat(),
        }
        ep = rdir / f"evidence_{app_name}_{ts}.json"
        ep.write_text(json.dumps(evid, indent=2, default=str))
    if state.validation_results:
        output["evidence_packs"] = str(rdir)

    # ── Audit log ─────────────────────────────────────────────────────
    audit_path = rdir / f"audit_log_{ts}.json"
    audit_path.write_text(
        json.dumps([e.model_dump() for e in state.audit_log], indent=2, default=str)
    )
    output["audit_log"] = str(audit_path)

    return output
