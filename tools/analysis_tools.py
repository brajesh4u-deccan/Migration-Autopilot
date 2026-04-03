"""Analysis tools — SAST, SBOM, CVE lookup, dependency graph, MRS scoring"""

from __future__ import annotations

import asyncio
import random
from typing import Any

from models.schema import PortfolioState, SecurityFinding, Severity, Vulnerability


async def sast_scan_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    await asyncio.sleep(0.4)
    if dry_run:
        findings = [
            SecurityFinding(rule_id="CWE-89",  severity=Severity.HIGH,    file_path="src/db/query.java",     message="Potential SQL injection via string concatenation").model_dump(),
            SecurityFinding(rule_id="CWE-798", severity=Severity.CRITICAL, file_path="src/config/keys.java", message="Hardcoded credential detected").model_dump(),
            SecurityFinding(rule_id="CWE-79",  severity=Severity.MEDIUM,  file_path="src/api/render.java",   message="Reflected XSS in user input").model_dump(),
        ]
        return {
            "app_name":   params.get("app_name", "unknown"),
            "scanner":    "semgrep",
            "findings":   random.sample(findings, k=random.randint(0, len(findings))),
            "scan_time_s": 12.4,
        }
    raise NotImplementedError("Real SAST requires Semgrep binary; set dry_run=True")


async def sbom_generate_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    await asyncio.sleep(0.3)
    if dry_run:
        libs = [
            {"name": "log4j-core",        "version": "2.14.1",  "ecosystem": "maven",  "license": "Apache-2.0"},
            {"name": "spring-boot",        "version": "2.7.18",  "ecosystem": "maven",  "license": "Apache-2.0"},
            {"name": "lodash",             "version": "4.17.20", "ecosystem": "npm",    "license": "MIT"},
            {"name": "requests",           "version": "2.28.1",  "ecosystem": "pip",    "license": "Apache-2.0"},
            {"name": "Newtonsoft.Json",    "version": "13.0.1",  "ecosystem": "nuget",  "license": "MIT"},
            {"name": "org.postgresql:postgresql", "version": "42.3.3", "ecosystem": "maven", "license": "BSD-2"},
        ]
        return {
            "app_name":    params.get("app_name", "unknown"),
            "format":      "cyclonedx-json",
            "component_count": len(libs),
            "components":  libs,
        }
    raise NotImplementedError("Real SBOM requires Syft; set dry_run=True")


async def cve_lookup_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    await asyncio.sleep(0.3)
    if dry_run:
        vulns = [
            Vulnerability(cve_id="CVE-2021-44228", severity=Severity.CRITICAL, cvss_score=10.0, package="log4j-core:2.14.1", fix_version="2.17.1", description="Log4Shell RCE").model_dump(),
            Vulnerability(cve_id="CVE-2022-23302", severity=Severity.HIGH,     cvss_score=8.8,  package="log4j-core:2.14.1", fix_version="2.17.1", description="Log4j deserialization").model_dump(),
            Vulnerability(cve_id="CVE-2021-23337", severity=Severity.HIGH,     cvss_score=7.2,  package="lodash:4.17.20",    fix_version="4.17.21", description="Prototype pollution").model_dump(),
        ]
        count = random.randint(0, 3)
        return {
            "app_name":    params.get("app_name", "unknown"),
            "scanner":     "grype+osv",
            "vulnerabilities": vulns[:count],
            "critical_count":  sum(1 for v in vulns[:count] if v["severity"] == "CRITICAL"),
            "high_count":      sum(1 for v in vulns[:count] if v["severity"] == "HIGH"),
        }
    raise NotImplementedError("Real CVE lookup requires Grype; set dry_run=True")


async def mrs_compute_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Compute Migration Readiness Score (0–100)."""
    await asyncio.sleep(0.1)

    # Pull sub-scores from params (populated by analysis agent after prior tool calls)
    code_quality      = float(params.get("code_quality_score",       random.uniform(40, 90)))
    security_score    = float(params.get("security_score",           random.uniform(30, 85)))
    dep_clarity       = float(params.get("dependency_clarity_score", random.uniform(50, 95)))
    containerization  = float(params.get("containerization_score",   random.uniform(10, 80)))
    config_extern     = float(params.get("config_extern_score",      random.uniform(20, 90)))
    test_coverage     = float(params.get("test_coverage_score",      random.uniform(15, 75)))

    mrs = (
        code_quality     * 0.20 +
        security_score   * 0.25 +
        dep_clarity      * 0.20 +
        containerization * 0.15 +
        config_extern    * 0.10 +
        test_coverage    * 0.10
    )

    def label(s: float) -> str:
        if s >= 80: return "Ready"
        if s >= 60: return "Needs minor remediation"
        if s >= 40: return "Needs significant work"
        return "Retire/Replace candidate"

    return {
        "app_name": params.get("app_name", "unknown"),
        "mrs":      round(mrs, 1),
        "label":    label(mrs),
        "breakdown": {
            "code_quality":     round(code_quality,     1),
            "security":         round(security_score,   1),
            "dep_clarity":      round(dep_clarity,      1),
            "containerization": round(containerization, 1),
            "config_extern":    round(config_extern,    1),
            "test_coverage":    round(test_coverage,    1),
        },
    }


async def dependency_graph_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Build inter-service dependency graph from combined sources."""
    await asyncio.sleep(0.2)
    apps = list(state.applications.keys())
    edges = []
    for app in apps:
        app_obj = state.applications[app]
        for dep in app_obj.tech_stack.db_engines:
            edges.append({"source": app, "target": f"db-{dep.lower().replace(' ', '-')}", "type": "data_store"})
        for sdep in app_obj.dependencies:
            edges.append({"source": app, "target": sdep.target_name, "type": "service_call", "protocol": sdep.protocol})
    return {
        "node_count": len(apps),
        "edge_count": len(edges),
        "edges":      edges,
    }
