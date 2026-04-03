"""
Migration Autopilot — Data Models
Pydantic schemas for all core entities.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class MigrationStatus(str, Enum):
    PENDING     = "pending"
    DISCOVERED  = "discovered"
    ANALYZED    = "analyzed"
    PLANNED     = "planned"
    REFACTORING = "refactoring"
    VALIDATING  = "validating"
    MIGRATED    = "migrated"
    FAILED      = "failed"
    SKIPPED     = "skipped"


class MigrationStrategy(str, Enum):
    REHOST      = "rehost"       # lift-and-shift
    REPLATFORM  = "replatform"   # minor cloud-native changes
    REFACTOR    = "refactor"     # re-architect
    REPURCHASE  = "repurchase"   # move to SaaS
    RETIRE      = "retire"       # decommission
    RETAIN      = "retain"       # keep as-is


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH     = "HIGH"
    MEDIUM   = "MEDIUM"
    LOW      = "LOW"
    INFO     = "INFO"


class BusinessCriticality(str, Enum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"


# ---------------------------------------------------------------------------
# Discovery Models
# ---------------------------------------------------------------------------

class TechStack(BaseModel):
    languages:  list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    build_tool: str | None = None
    runtime:    str | None = None
    db_engines: list[str] = Field(default_factory=list)
    messaging:  list[str] = Field(default_factory=list)


class InfraResource(BaseModel):
    id:           UUID      = Field(default_factory=uuid4)
    type:         str       # VM, K8sDeployment, AzureSQLDB, S3Bucket …
    provider:     str       # azure | aws | gcp | on-prem
    resource_id:  str
    region:       str | None = None
    sku:          str | None = None
    tags:         dict[str, str] = Field(default_factory=dict)
    monthly_cost: float = 0.0


class ServiceDependency(BaseModel):
    target_name: str
    protocol:    str   # HTTP | gRPC | AMQP | JDBC | Redis
    port:        int | None = None
    source:      str = "static_analysis"   # static_analysis | apm | network_flow
    avg_rps:     float | None = None
    p99_latency: float | None = None


class Application(BaseModel):
    id:                    UUID                 = Field(default_factory=uuid4)
    name:                  str
    repo_url:              str | None           = None
    description:           str | None           = None
    tech_stack:            TechStack            = Field(default_factory=TechStack)
    infra_resources:       list[InfraResource]  = Field(default_factory=list)
    dependencies:          list[ServiceDependency] = Field(default_factory=list)
    business_criticality:  BusinessCriticality  = BusinessCriticality.P2
    team_owner:            str | None           = None
    status:                MigrationStatus      = MigrationStatus.PENDING
    wave:                  int | None           = None
    migration_strategy:    MigrationStrategy | None = None
    readiness_score:       float | None         = None   # 0-100
    created_at:            datetime             = Field(default_factory=datetime.utcnow)
    updated_at:            datetime             = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# vCenter / On-Premises VM Discovery Models
# ---------------------------------------------------------------------------

class VMPowerState(str, Enum):
    ON          = "poweredOn"
    OFF         = "poweredOff"
    SUSPENDED   = "suspended"
    UNKNOWN     = "unknown"


class VMwareVM(BaseModel):
    """Represents a single VM discovered from vCenter."""
    vm_id:              str
    name:               str
    guest_os:           str | None = None
    guest_os_full:      str | None = None          # e.g. "Microsoft Windows Server 2019 (64-bit)"
    power_state:        VMPowerState = VMPowerState.UNKNOWN
    ip_addresses:       list[str]    = Field(default_factory=list)
    cpu_count:          int  = 0
    memory_mb:          int  = 0                   # MiB
    disk_gb:            float = 0.0                # total provisioned GB
    disks:              list[dict[str, Any]] = Field(default_factory=list)
    network_adapters:   list[dict[str, Any]] = Field(default_factory=list)
    host_name:          str | None = None          # ESXi host
    datacenter:         str | None = None
    cluster:            str | None = None
    datastore:          str | None = None
    folder:             str | None = None
    tags:               dict[str, str] = Field(default_factory=dict)
    annotation:         str | None = None
    tools_status:       str | None = None          # VMware Tools status
    source:             str = "vcenter"            # vcenter | file_import


class VMwareHost(BaseModel):
    """ESXi host details."""
    host_id:        str
    name:           str
    cpu_cores:      int   = 0
    memory_mb:      int   = 0
    vm_count:       int   = 0
    cluster:        str | None = None
    version:        str | None = None              # ESXi version


class VMwareDatastore(BaseModel):
    """vCenter datastore."""
    datastore_id:   str
    name:           str
    type:           str    = "VMFS"               # VMFS | NFS | vSAN
    capacity_gb:    float  = 0.0
    free_gb:        float  = 0.0


class VMwareNetwork(BaseModel):
    """vCenter port group or NSX segment."""
    network_id:     str
    name:           str
    vlan_id:        int | None  = None
    type:           str         = "standard"      # standard | distributed | nsx
    connected_vms:  list[str]   = Field(default_factory=list)


class VCenterInventory(BaseModel):
    """Full vCenter inventory snapshot."""
    vcenter_host:   str
    datacenter:     str | None  = None
    vms:            list[VMwareVM]        = Field(default_factory=list)
    hosts:          list[VMwareHost]      = Field(default_factory=list)
    datastores:     list[VMwareDatastore] = Field(default_factory=list)
    networks:       list[VMwareNetwork]   = Field(default_factory=list)
    collected_at:   datetime              = Field(default_factory=datetime.utcnow)
    source:         str = "vcenter"               # vcenter | file_import


class GuestOSInfo(BaseModel):
    """Guest OS discovery result from SSH / WMI interrogation."""
    vm_name:            str
    hostname:           str | None            = None
    os_name:            str | None            = None
    os_version:         str | None            = None
    kernel_version:     str | None            = None
    installed_packages: list[str]             = Field(default_factory=list)
    running_services:   list[str]             = Field(default_factory=list)
    open_ports:         list[dict[str, Any]]  = Field(default_factory=list)   # [{port, proto, service}]
    java_versions:      list[str]             = Field(default_factory=list)
    dotnet_versions:    list[str]             = Field(default_factory=list)
    discovery_method:   str = "ssh"            # ssh | wmi | vmware_tools
    collected_at:       datetime               = Field(default_factory=datetime.utcnow)


class NetworkTopologyEntry(BaseModel):
    """A single network segment/VLAN with attached VMs."""
    segment_name:   str
    vlan_id:        int | None  = None
    segment_type:   str         = "portgroup"  # portgroup | nsx_segment | vds
    gateway:        str | None  = None
    subnet:         str | None  = None
    connected_vms:  list[str]   = Field(default_factory=list)


class VMigrationJob(BaseModel):
    """Tracks a VM migration job (Azure Migrate / HCX / vMotion)."""
    job_id:         str
    vm_name:        str
    tool:           str                    # azure_migrate | vmware_hcx | vmotion
    status:         str = "pending"        # pending | replicating | cutover | completed | failed
    source_host:    str | None  = None
    target:         str | None  = None     # target resource group / cluster / host
    started_at:     datetime | None = None
    completed_at:   datetime | None = None
    error_message:  str | None  = None
    progress_pct:   float = 0.0


# ---------------------------------------------------------------------------
# Analysis Models
# ---------------------------------------------------------------------------

class Vulnerability(BaseModel):
    cve_id:      str
    severity:    Severity
    cvss_score:  float
    package:     str
    fix_version: str | None = None
    description: str | None = None


class SecurityFinding(BaseModel):
    rule_id:   str
    severity:  Severity
    file_path: str
    message:   str
    source:    str = "semgrep"   # semgrep | sonarqube | gitleaks …


class AnalysisResult(BaseModel):
    application_id:       UUID
    loc:                  int    = 0
    cyclomatic_complexity: float = 0.0
    test_coverage_pct:    float = 0.0
    vulnerabilities:      list[Vulnerability]    = Field(default_factory=list)
    security_findings:    list[SecurityFinding]  = Field(default_factory=list)
    license_issues:       list[str]              = Field(default_factory=list)
    readiness_score:      float                  = 0.0
    readiness_breakdown:  dict[str, float]       = Field(default_factory=dict)
    recommendations:      list[str]              = Field(default_factory=list)
    analysed_at:          datetime               = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Planning Models
# ---------------------------------------------------------------------------

class MigrationWave(BaseModel):
    wave_number:    int
    app_ids:        list[UUID]
    rationale:      str
    planned_start:  str | None = None   # ISO date
    planned_end:    str | None = None
    estimated_days: int         = 0


class MigrationPlan(BaseModel):
    portfolio_name:  str
    total_apps:      int
    waves:           list[MigrationWave]
    roadmap_summary: str
    created_at:      datetime = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Refactoring Models
# ---------------------------------------------------------------------------

class RefactoringArtifact(BaseModel):
    artifact_type: str     # dockerfile | k8s_manifest | helm_chart | iac | cicd_pipeline
    filename:      str
    content:       str
    language:      str | None = None


class RefactoringResult(BaseModel):
    application_id: UUID
    artifacts:      list[RefactoringArtifact] = Field(default_factory=list)
    pr_description: str | None = None
    created_at:     datetime   = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Validation Models
# ---------------------------------------------------------------------------

class TestResult(BaseModel):
    test_name:  str
    passed:     bool
    details:    str | None = None


class PolicyCheckResult(BaseModel):
    policy_id:  str
    compliant:  bool
    severity:   Severity
    message:    str


class ValidationResult(BaseModel):
    application_id:    UUID
    all_tests_passed:  bool
    test_results:      list[TestResult]       = Field(default_factory=list)
    policy_checks:     list[PolicyCheckResult] = Field(default_factory=list)
    image_scan_clean:  bool  = False
    evidence_summary:  str   = ""
    validated_at:      datetime = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Evidence / Audit
# ---------------------------------------------------------------------------

class EvidenceRecord(BaseModel):
    id:             UUID     = Field(default_factory=uuid4)
    application_id: UUID
    phase:          str
    artifact_type:  str
    content:        Any
    agent_id:       str
    created_at:     datetime = Field(default_factory=datetime.utcnow)


class AuditEntry(BaseModel):
    id:          UUID     = Field(default_factory=uuid4)
    timestamp:   datetime = Field(default_factory=datetime.utcnow)
    event_type:  str      # tool_call | phase_transition | approval | llm_call
    agent_id:    str
    workflow_id: str | None = None
    application_id: UUID | None = None
    details:     dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Overall Portfolio State
# ---------------------------------------------------------------------------

class PortfolioState(BaseModel):
    portfolio_name:    str
    applications:      dict[str, Application]    = Field(default_factory=dict)  # name → app
    analysis_results:  dict[str, AnalysisResult] = Field(default_factory=dict)
    refactoring_results: dict[str, RefactoringResult] = Field(default_factory=dict)
    validation_results: dict[str, ValidationResult]   = Field(default_factory=dict)
    migration_plan:    MigrationPlan | None      = None
    evidence_records:  list[EvidenceRecord]      = Field(default_factory=list)
    audit_log:         list[AuditEntry]          = Field(default_factory=list)
    phase:             str                       = "idle"
    created_at:        datetime                  = Field(default_factory=datetime.utcnow)
