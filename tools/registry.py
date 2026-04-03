"""Central tool registry — registers all tools with the Gated Tool Runner"""

from __future__ import annotations

from tools.runner import GatedToolRunner, Tool
from tools.discovery_tools import (
    git_crawl_handler, cloud_inventory_handler,
    k8s_inventory_handler, apm_service_map_handler,
)
from tools.analysis_tools import (
    sast_scan_handler, sbom_generate_handler,
    cve_lookup_handler, mrs_compute_handler,
    dependency_graph_handler,
)
from tools.planning_tools import (
    wave_sequence_handler, strategy_recommend_handler,
    landing_zone_check_handler,
)
from tools.refactoring_tools import (
    dockerfile_generate_handler, k8s_manifest_handler,
    cicd_pipeline_handler, policy_check_handler,
    evidence_pack_handler,
)
from tools.vcenter_tools import (
    vcenter_inventory_handler,
    guest_os_discovery_handler,
    network_topology_handler,
    vm_migration_handler,
    file_import_handler,
)


def register_all_tools(runner: GatedToolRunner) -> None:
    """Register every tool in the platform."""

    # ── Discovery ─────────────────────────────────────────────────────────
    runner.register(Tool(
        name="git_crawl",
        description="Crawl a Git repository and extract language, framework, and build-tool fingerprints.",
        parameters={"type":"object","properties":{
            "repo_url":  {"type":"string","description":"Git repository HTTPS URL"},
            "app_name":  {"type":"string","description":"Application name"},
        },"required":["repo_url","app_name"]},
        handler=git_crawl_handler,
        allowed_agents=["discovery-agent"],
    ))

    runner.register(Tool(
        name="cloud_inventory",
        description="Query cloud provider for infrastructure resource inventory and costs.",
        parameters={"type":"object","properties":{
            "subscription_id": {"type":"string","description":"Cloud subscription / account ID"},
            "provider":        {"type":"string","enum":["azure","aws","gcp","vcenter","on-prem"]},
        },"required":["subscription_id","provider"]},
        handler=cloud_inventory_handler,
        allowed_agents=["discovery-agent"],
    ))

    runner.register(Tool(
        name="k8s_inventory",
        description="Query Kubernetes API for workloads, services, and configuration.",
        parameters={"type":"object","properties":{
            "cluster_url": {"type":"string"},
        },"required":["cluster_url"]},
        handler=k8s_inventory_handler,
        allowed_agents=["discovery-agent"],
    ))

    runner.register(Tool(
        name="apm_service_map",
        description="Fetch runtime service dependency map from APM / OpenTelemetry backend.",
        parameters={"type":"object","properties":{
            "endpoint": {"type":"string"},
        },"required":["endpoint"]},
        handler=apm_service_map_handler,
        allowed_agents=["discovery-agent"],
    ))

    # ── vCenter / On-Premises Discovery ───────────────────────────────────
    runner.register(Tool(
        name="vcenter_inventory",
        description=(
            "Connect to VMware vCenter and discover all VMs, ESXi hosts, "
            "datastores, and networks. Returns a full VCenterInventory snapshot."
        ),
        parameters={"type":"object","properties":{
            "vcenter_host":       {"type":"string", "description":"vCenter FQDN or IP"},
            "vcenter_user":       {"type":"string", "description":"vCenter username (e.g. administrator@vsphere.local)"},
            "vcenter_password":   {"type":"string", "description":"vCenter password — never logged"},
            "vcenter_port":       {"type":"integer","description":"vCenter HTTPS port (default 443)"},
            "vcenter_ssl_verify": {"type":"boolean","description":"Verify SSL certificate (set false for self-signed)"},
            "vcenter_datacenter": {"type":"string", "description":"Filter to specific datacenter name (optional)"},
        },"required":["vcenter_host","vcenter_user","vcenter_password"]},
        handler=vcenter_inventory_handler,
        allowed_agents=["discovery-agent"],
    ))

    runner.register(Tool(
        name="guest_os_discovery",
        description=(
            "SSH into a VM guest OS to fingerprint: OS version, installed packages, "
            "running services, open ports, Java/.NET versions."
        ),
        parameters={"type":"object","properties":{
            "vm_name":      {"type":"string", "description":"VM display name"},
            "ip_address":   {"type":"string", "description":"Target IP address"},
            "ssh_user":     {"type":"string", "description":"SSH username"},
            "ssh_key":      {"type":"string", "description":"Path to SSH private key file"},
            "ssh_password": {"type":"string", "description":"SSH password (use key if possible)"},
            "ssh_port":     {"type":"integer","description":"SSH port (default 22)"},
            "timeout":      {"type":"integer","description":"Connection timeout in seconds (default 30)"},
        },"required":["vm_name","ip_address","ssh_user"]},
        handler=guest_os_discovery_handler,
        allowed_agents=["discovery-agent"],
    ))

    runner.register(Tool(
        name="network_topology",
        description=(
            "Query vCenter for full network topology: standard port groups, "
            "distributed virtual switches, VLANs, and NSX segments."
        ),
        parameters={"type":"object","properties":{
            "vcenter_host":       {"type":"string"},
            "vcenter_user":       {"type":"string"},
            "vcenter_password":   {"type":"string"},
            "vcenter_port":       {"type":"integer"},
            "vcenter_ssl_verify": {"type":"boolean"},
        },"required":["vcenter_host","vcenter_user","vcenter_password"]},
        handler=network_topology_handler,
        allowed_agents=["discovery-agent","planning-agent"],
    ))

    runner.register(Tool(
        name="vm_migration",
        description=(
            "Initiate or check status of a VM migration job. "
            "Supports: azure_migrate (replication + cutover), "
            "vmware_hcx (RAV migration), vmotion (intra-vCenter live migration)."
        ),
        parameters={"type":"object","properties":{
            "vm_name":           {"type":"string"},
            "migration_tool":    {"type":"string","enum":["azure_migrate","vmware_hcx","vmotion"]},
            "action":            {"type":"string","enum":["replicate","cutover","status"]},
            "subscription_id":   {"type":"string","description":"Azure subscription (azure_migrate only)"},
            "resource_group":    {"type":"string","description":"Azure resource group (azure_migrate only)"},
            "migrate_project":   {"type":"string","description":"Azure Migrate project name"},
            "target_resource_group": {"type":"string"},
            "hcx_manager_url":   {"type":"string","description":"HCX Manager URL (vmware_hcx only)"},
            "vcenter_host":      {"type":"string","description":"vCenter host (vmotion only)"},
            "vcenter_user":      {"type":"string"},
            "vcenter_password":  {"type":"string"},
            "target_host":       {"type":"string","description":"Target ESXi host FQDN (vmotion only)"},
            "target_datastore":  {"type":"string","description":"Target datastore name (vmotion optional)"},
        },"required":["vm_name","migration_tool","action"]},
        handler=vm_migration_handler,
        allowed_agents=["discovery-agent","validation-agent"],
    ))

    runner.register(Tool(
        name="file_import",
        description=(
            "Import VM inventory from an Excel (.xlsx) or CSV file. "
            "Used as a fallback when vCenter is unavailable. "
            "Expected columns: VM Name, IP Address, Guest OS, CPU Count, "
            "Memory (GB), Disk (GB), Power State, ESXi Host, Cluster, "
            "Datacenter, Datastore, Network, Team Owner, Criticality, Notes."
        ),
        parameters={"type":"object","properties":{
            "file_path":   {"type":"string","description":"Absolute path to .xlsx or .csv file"},
            "sheet_name":  {"type":"string","description":"Excel sheet name (optional; defaults to first sheet)"},
        },"required":["file_path"]},
        handler=file_import_handler,
        allowed_agents=["discovery-agent"],
    ))

    # ── Analysis ──────────────────────────────────────────────────────────
    runner.register(Tool(
        name="sast_scan",
        description="Run static application security testing on source code.",
        parameters={"type":"object","properties":{
            "app_name":   {"type":"string"},
            "source_path":{"type":"string"},
        },"required":["app_name"]},
        handler=sast_scan_handler,
        allowed_agents=["analysis-agent"],
    ))

    runner.register(Tool(
        name="sbom_generate",
        description="Generate a Software Bill of Materials (CycloneDX format).",
        parameters={"type":"object","properties":{
            "app_name":   {"type":"string"},
            "source_path":{"type":"string"},
        },"required":["app_name"]},
        handler=sbom_generate_handler,
        allowed_agents=["analysis-agent"],
    ))

    runner.register(Tool(
        name="cve_lookup",
        description="Correlate SBOM components against CVE databases (Grype + OSV).",
        parameters={"type":"object","properties":{
            "app_name":  {"type":"string"},
            "sbom_path": {"type":"string"},
        },"required":["app_name"]},
        handler=cve_lookup_handler,
        allowed_agents=["analysis-agent"],
    ))

    runner.register(Tool(
        name="mrs_compute",
        description="Compute the Migration Readiness Score (0-100) for an application.",
        parameters={"type":"object","properties":{
            "app_name":               {"type":"string"},
            "code_quality_score":     {"type":"number"},
            "security_score":         {"type":"number"},
            "dependency_clarity_score":{"type":"number"},
            "containerization_score": {"type":"number"},
            "config_extern_score":    {"type":"number"},
            "test_coverage_score":    {"type":"number"},
        },"required":["app_name"]},
        handler=mrs_compute_handler,
        allowed_agents=["analysis-agent"],
    ))

    runner.register(Tool(
        name="dependency_graph",
        description="Build the full inter-service dependency graph across the portfolio.",
        parameters={"type":"object","properties":{},"required":[]},
        handler=dependency_graph_handler,
        allowed_agents=["analysis-agent","planning-agent"],
    ))

    # ── Planning ──────────────────────────────────────────────────────────
    runner.register(Tool(
        name="wave_sequence",
        description="Compute migration wave sequencing using topological sort and risk scoring.",
        parameters={"type":"object","properties":{
            "max_wave_size": {"type":"integer","default":5},
        },"required":[]},
        handler=wave_sequence_handler,
        allowed_agents=["planning-agent"],
    ))

    runner.register(Tool(
        name="strategy_recommend",
        description="Recommend a 6R migration strategy for an application based on its MRS.",
        parameters={"type":"object","properties":{
            "app_name": {"type":"string"},
            "mrs":      {"type":"number"},
        },"required":["app_name","mrs"]},
        handler=strategy_recommend_handler,
        allowed_agents=["planning-agent"],
    ))

    runner.register(Tool(
        name="landing_zone_check",
        description="Validate the proposed migration target against landing zone compliance rules.",
        parameters={"type":"object","properties":{
            "app_name":             {"type":"string"},
            "has_network_policy":   {"type":"boolean"},
            "has_resource_limits":  {"type":"boolean"},
            "non_root_container":   {"type":"boolean"},
        },"required":["app_name"]},
        handler=landing_zone_check_handler,
        allowed_agents=["planning-agent","validation-agent"],
    ))

    # ── Refactoring ───────────────────────────────────────────────────────
    runner.register(Tool(
        name="dockerfile_generate",
        description="Generate a secure, multi-stage Dockerfile for the application.",
        parameters={"type":"object","properties":{
            "app_name":          {"type":"string"},
            "language":          {"type":"string"},
            "framework_version": {"type":"string"},
        },"required":["app_name","language"]},
        handler=dockerfile_generate_handler,
        allowed_agents=["refactoring-agent"],
    ))

    runner.register(Tool(
        name="k8s_manifest_generate",
        description="Generate Kubernetes Deployment, Service, HPA, and NetworkPolicy manifests.",
        parameters={"type":"object","properties":{
            "app_name":  {"type":"string"},
            "namespace": {"type":"string"},
            "image":     {"type":"string"},
            "port":      {"type":"integer"},
        },"required":["app_name"]},
        handler=k8s_manifest_handler,
        allowed_agents=["refactoring-agent"],
    ))

    runner.register(Tool(
        name="cicd_pipeline_update",
        description="Generate a GitHub Actions CI/CD pipeline with image scanning and ArgoCD deployment.",
        parameters={"type":"object","properties":{
            "app_name": {"type":"string"},
            "registry": {"type":"string"},
        },"required":["app_name"]},
        handler=cicd_pipeline_handler,
        allowed_agents=["refactoring-agent"],
    ))

    # ── Validation ────────────────────────────────────────────────────────
    runner.register(Tool(
        name="policy_check",
        description="Run OPA/Conftest policy checks on Kubernetes manifests and IaC.",
        parameters={"type":"object","properties":{
            "app_name": {"type":"string"},
        },"required":["app_name"]},
        handler=policy_check_handler,
        allowed_agents=["validation-agent"],
    ))

    runner.register(Tool(
        name="evidence_pack_generate",
        description="Assemble a structured test evidence pack for the application.",
        parameters={"type":"object","properties":{
            "app_name": {"type":"string"},
        },"required":["app_name"]},
        handler=evidence_pack_handler,
        allowed_agents=["validation-agent"],
    ))
