"""Discovery tools — Git repo crawling, cloud inventory, K8s API"""

from __future__ import annotations

import asyncio
import random
from typing import Any

from models.schema import (
    Application, BusinessCriticality, InfraResource,
    PortfolioState, ServiceDependency, TechStack,
)


# ---------------------------------------------------------------------------
# Handlers (async coroutines receiving (params, state, dry_run) -> Any)
# ---------------------------------------------------------------------------

async def git_crawl_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Crawl a Git repo and extract language / framework fingerprints."""
    await asyncio.sleep(0.3)   # simulate I/O

    repo_url = params.get("repo_url", "")
    name     = params.get("app_name", repo_url.split("/")[-1].replace(".git", ""))

    if dry_run:
        stacks = [
            TechStack(languages=["Java"],      frameworks=["Spring Boot 2.7"], build_tool="Maven",  db_engines=["PostgreSQL"], messaging=["Kafka"]),
            TechStack(languages=["Python"],    frameworks=["FastAPI 0.110"],   build_tool="pip",    db_engines=["MongoDB"]),
            TechStack(languages=["TypeScript"],frameworks=["Next.js 14"],      build_tool="npm",    db_engines=["Redis"]),
            TechStack(languages=["C#"],        frameworks=[".NET Framework 4.8"], build_tool="MSBuild", db_engines=["SQL Server"]),
            TechStack(languages=["Go"],        frameworks=["Gin 1.9"],         build_tool="go mod", db_engines=["PostgreSQL"]),
            TechStack(languages=["Node.js"],   frameworks=["Express 4"],       build_tool="npm",    db_engines=["MySQL"]),
        ]
        stack = random.choice(stacks)

        deps = [
            ServiceDependency(target_name="auth-service",    protocol="HTTP",  port=8080, source="static_analysis"),
            ServiceDependency(target_name="notification-svc",protocol="AMQP",  port=5672, source="apm"),
        ] if random.random() > 0.4 else []

        return {
            "app_name":    name,
            "repo_url":    repo_url,
            "tech_stack":  stack.model_dump(),
            "dependencies": [d.model_dump() for d in deps],
            "dockerfile_exists": random.choice([True, False]),
            "ci_pipeline_exists": random.choice([True, False]),
            "loc":         random.randint(3_000, 80_000),
        }

    # --- Real mode: implement git clone + parser here ---
    raise NotImplementedError("Real git crawl not implemented; set dry_run=True")


async def cloud_inventory_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Query cloud provider API for infrastructure resources."""
    await asyncio.sleep(0.2)

    if dry_run:
        resources = [
            InfraResource(type="VirtualMachine",  provider="azure", resource_id="vm-001", region="eastus",    sku="Standard_D4s_v3", monthly_cost=280.0),
            InfraResource(type="AzureSQLDatabase", provider="azure", resource_id="sql-001",region="eastus",   sku="GP_Gen5_4",        monthly_cost=620.0),
            InfraResource(type="StorageAccount",  provider="azure", resource_id="sa-001", region="eastus",    sku="LRS",             monthly_cost=45.0),
        ]
        return {
            "subscription_id": params.get("subscription_id", "sub-demo"),
            "resources":       [r.model_dump() for r in resources],
            "total_monthly_cost_usd": sum(r.monthly_cost for r in resources),
        }

    raise NotImplementedError("Real cloud inventory requires SDK credentials; set dry_run=True")


async def k8s_inventory_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Query Kubernetes API for workloads, services, and config."""
    await asyncio.sleep(0.2)

    if dry_run:
        return {
            "cluster":     params.get("cluster_url", "k8s-demo"),
            "namespaces":  ["default", "payments", "auth", "reporting"],
            "deployments": [
                {"name": "payments-api",  "namespace": "payments", "replicas": 3, "image": "payments:1.2.0"},
                {"name": "auth-service",  "namespace": "auth",     "replicas": 2, "image": "auth:2.0.1"},
                {"name": "report-worker", "namespace": "reporting", "replicas": 1, "image": "report:0.9.4"},
            ],
            "services": 12,
            "crds":     4,
        }

    raise NotImplementedError("Real K8s query requires kubeconfig; set dry_run=True")


async def apm_service_map_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Fetch service dependency map from APM / OpenTelemetry backend."""
    await asyncio.sleep(0.2)

    if dry_run:
        return {
            "service_map": [
                {"source": "payments-api",  "target": "auth-service",    "protocol": "HTTP",  "avg_rps": 42.3, "p99_ms": 85},
                {"source": "payments-api",  "target": "db-payments",     "protocol": "JDBC",  "avg_rps": 110,  "p99_ms": 12},
                {"source": "report-worker", "target": "db-reporting",    "protocol": "JDBC",  "avg_rps": 8.1,  "p99_ms": 34},
                {"source": "auth-service",  "target": "cache-redis",     "protocol": "Redis", "avg_rps": 320,  "p99_ms": 2},
            ],
            "confidence": "high",
            "observation_window_hours": 168,
        }

    raise NotImplementedError("Real APM fetch requires OTel endpoint; set dry_run=True")
