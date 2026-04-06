# How to Discover and Migrate On-Premises VMs (vCenter) with Migration Autopilot

This guide walks you through every step to discover VMs in your vCenter environment and migrate them to Azure using Migration Autopilot.


Here is the complete reference for all CLI flags:

Migration Autopilot — CLI Options & Arguments
All Flags
Flag	Short	What It Does
(none)		Full interactive mode — wizard prompts for API key, provider, model, portfolio, approval at every gate
--auto	-a	Auto-approve all gates — skips every human approval prompt; runs end-to-end unattended
--offline	-o	No LLM key needed — replaces all AI narrative calls with template responses; all 17 tool handlers still run (in dry-run simulation)
--demo	-d	Built-in demo portfolio — skips portfolio input; uses 6 pre-defined sample apps (payments-api, auth-service, legacy-erp, etc.)
--infra-only	-i	Infrastructure migration mode — runs only Discovery → Analysis → Planning; skips refactoring, K8s manifests, CI/CD, and validation
--config-only	-c	Save config only — runs the API/model setup wizard and writes .env, then exits without running any workflow



---

## Prerequisites

| Requirement | Details |
|---|---|
| Python | 3.10 or higher |
| Network access | Reachable path to your vCenter FQDN/IP (port 443) |
| vCenter credentials | A read-only service account is enough for discovery; write access needed for vMotion |
| SSH access | Root or sudo user on Linux VMs; OpenSSH enabled on Windows Server 2019+ VMs |
| LLM API key | OpenAI or Azure OpenAI — **only needed for planning/refactoring phases**; discovery works without it using `--offline` |
| Azure (optional) | Required only if you plan to replicate VMs to Azure via Azure Migrate |

---

## Step 1 — Install the App

```bash
# Clone the repo (if you haven't already)
git clone https://github.com/brajesh4u-deccan/Migration-Autopilot.git
cd Migration-Autopilot

# Install all dependencies
pip install -r requirements.txt
```

Key packages installed for vCenter support:
- `pyvmomi` — VMware vSphere SOAP API (vCenter inventory)
- `paramiko` — SSH client (guest OS fingerprinting)
- `openpyxl` / `pandas` — Excel/CSV file import fallback
- `azure-identity` / `httpx` — Azure Migrate REST API

---

## Step 2 — Choose Your Run Mode

| Command | When to use |
|---|---|
| `python main.py` | **Live run** — full interactive wizard, real vCenter connection |
| `python main.py --offline` | **No LLM key needed** — uses template AI responses; still runs real vCenter/SSH discovery |
| `python main.py --auto` | **Unattended** — auto-approves all human review gates |
| `python main.py --demo --offline --auto` | **Pure demo** — no vCenter, no API key; shows simulated data end-to-end |
| `python main.py --config-only` | Save credentials to `.env` only, do not run discovery |

> **Recommended for first-time vCenter discovery** (no LLM key needed):
> ```bash
> python main.py --offline --auto
> ```

---

## Step 3 — LLM Setup Wizard (skipped in `--offline` mode)

If you are **not** using `--offline`, the wizard asks for:

1. **LLM Provider** — `1` OpenAI, `2` Azure OpenAI, `3` Other
2. **API Key** — input is hidden; saved to `.env`
3. **Azure OpenAI extras** — endpoint URL, deployment name, API version (only if option 2)
4. **Model** — `gpt-4o` recommended; use `gpt-4o-mini` for lower cost

---

## Step 4 — vCenter / On-Premises Discovery Setup

After the LLM wizard, the app asks:

```
On-Premises / vCenter Discovery Setup

  1  Live vCenter connection  (pyVmomi — requires network access to vCenter)
  2  Upload Excel / CSV file  (offline — vCenter extract, RVTools export)
  3  Skip                     (use built-in dry-run simulation data)

  Choose discovery source [3]:
```

### Option 1 — Live vCenter Connection

Enter when prompted:

| Prompt | Example value |
|---|---|
| vCenter host (FQDN or IP) | `vcsa.corp.local` |
| vCenter username | `administrator@vsphere.local` |
| vCenter password | *(hidden input)* |
| vCenter port | `443` |
| Verify SSL certificate? | `No` for self-signed certs |
| Filter to datacenter name | `DC-London` or blank for all |

**Guest OS SSH** (optional — enables deep fingerprinting):

| Prompt | Example value |
|---|---|
| SSH username | `root` |
| SSH auth method | `key` or `password` |
| SSH private key path | `~/.ssh/id_rsa` |

**Azure Migrate target** (optional — required for Azure replication):

| Prompt | Example value |
|---|---|
| Azure Subscription ID | `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx` |
| Resource Group | `rg-migration` |
| Azure Migrate Project name | `corp-migration-project` |

### Option 2 — Excel / CSV File Import

Use this when vCenter is not directly reachable (e.g. behind a firewall, or you have an RVTools export).

**Accepted formats:** `.xlsx` (Excel) or `.csv`

**Required columns** (column names are case-insensitive):

| Column | Description |
|---|---|
| `VM Name` | Virtual machine name |
| `IP Address` | Primary IP address |
| `Guest OS` | Operating system (e.g. `Red Hat Enterprise Linux 8`) |
| `CPU Count` | Number of vCPUs |
| `Memory (GB)` | RAM in GB |
| `Disk (GB)` | Total disk in GB |
| `Power State` | `poweredOn` / `poweredOff` / `suspended` |
| `ESXi Host` | Host the VM is running on |
| `Cluster` | vSphere cluster name |
| `Datacenter` | Datacenter name |
| `Datastore` | Datastore name |
| `Network` | Network/port group name |
| `Team Owner` | Owning team |
| `Criticality` | `P1` / `P2` / `P3` |
| `Annotation / Notes` | Free-text notes |

> **Tip:** RVTools exports (vInfo tab) work directly with minor column renaming.
> VMware Live Recovery exports are also compatible.

```bash
  Path to inventory file: /Users/you/exports/vcenter-inventory.xlsx
  ✓ Import file set: /Users/you/exports/vcenter-inventory.xlsx
```

### Option 3 — Skip (Demo / Dry-Run)

Uses built-in simulated data with 6 realistic VMs. Useful for testing the workflow without any infrastructure access.

---

## Step 5 — Discovery Executes

The Discovery Agent runs these tools in sequence:

| Tool | What It Does |
|---|---|
| `vcenter_inventory` | Connects to vCenter via pyVmomi and enumerates all VMs, ESXi hosts, datastores, and networks per datacenter |
| `file_import` | Reads your Excel/CSV when live vCenter is not used |
| `network_topology` | Scans port groups, DVS VLANs, and NSX segments; captures gateway/subnet per network |
| `guest_os_discovery` | SSH into each powered-on VM with an IP — detects OS, installed packages (rpm/dpkg), Java/.NET versions, running services, open ports |

**What gets captured per VM:**

| Data Point | Source |
|---|---|
| OS name and version | vCenter guest info + SSH |
| CPU, RAM, disk sizes | vCenter |
| IP addresses | vCenter + SSH |
| Installed packages | SSH (`rpm -qa` / `dpkg -l`) |
| Running services | SSH (`systemctl list-units`) |
| Open TCP ports | SSH (`ss -tlnp`) |
| Java version | SSH (`java -version`) |
| .NET runtime | SSH (`dotnet --list-runtimes`) |
| Network topology | vCenter DVS/NSX scan |
| ESXi host / cluster | vCenter |
| Power state | vCenter |

Terminal output during discovery:

```
─── PHASE 1: DISCOVERY ──────────────────────────────────────────
  → Connecting to vCenter: vcsa.corp.local ...
  ✓ vcenter_inventory  — 42 VMs discovered across 3 datacenters
  → Running network_topology scan ...
  ✓ network_topology   — 8 networks mapped (2 NSX segments)
  → SSH fingerprinting powered-on VMs ...
  ✓ guest_os_discovery — 38 / 42 VMs fingerprinted (4 skipped — no IP)
  ✓ 42 VMs discovered

⏸  HUMAN APPROVAL REQUIRED — DISCOVERY REVIEW
  <summary panel with all VMs, OS distribution, network map>
  Approve? (yes/no):
```

Type `yes` to continue to Analysis, or `no` to stop.

---

## Step 6 — Analysis, Planning, and Refactoring

After you approve discovery, the platform automatically proceeds through:

| Phase | What Happens |
|---|---|
| **Analysis** | Each VM scores on Migration Readiness Score (MRS 0–100); complexity flags raised for legacy OS, unsupported Java, missing Dockerfile |
| **Planning** | VMs grouped into migration waves (Wave 1 = quick wins, Wave 2 = medium, Wave 3 = complex); cost estimates generated |
| **Refactoring** | Dockerfile and Kubernetes manifests generated per application |
| **Validation** | Plans and artifacts validated before final report |

---

## Step 7 — VM Migration

Migration is triggered from the `vm_migration` tool, which supports three methods:

### Method A — Azure Migrate (Azure Site Recovery)

Replicates VMs to Azure using the ASR REST API.

**Requirements:**
- Azure Migrate appliance deployed and VMs pre-discovered
- Recovery Services vault with a replication fabric and protection container created
- `azure-identity` configured (run `az login` or set `AZURE_CLIENT_ID` / `AZURE_CLIENT_SECRET`)

**Environment variables needed:**

```bash
export AZURE_MIGRATE_SUBSCRIPTION=<subscription-id>
export AZURE_MIGRATE_RESOURCE_GROUP=rg-migration
export AZURE_MIGRATE_PROJECT=corp-migration-project
```

**Actions available:**

| Action | What It Does |
|---|---|
| `replicate` | Starts initial replication of the VM disk to Azure |
| `cutover` | Performs final cutover (shuts down source VM, promotes replica) |
| `status` | Checks current replication progress (0–100%) |

### Method B — VMware HCX

Live migration with network extension using the HCX REST API.

**Requirements:**
- VMware HCX deployed and paired between on-prem and Azure VMware Solution (AVS)
- HCX Manager URL and API token

**Environment variables needed:**

```bash
export HCX_MANAGER_URL=https://hcx.corp.local
export HCX_TOKEN=<your-hcx-api-token>
```

**Actions available:** `replicate`, `cutover`, `status`

### Method C — vMotion (intra-vCenter)

Live-migrates VMs between ESXi hosts within the same vCenter — zero downtime.

**Requirements:**
- Source and target hosts in the same vCenter
- Shared datastore or storage vMotion target

**No extra env vars needed** — uses the same vCenter credentials from Step 4.

---

## Step 8 — Review Outputs

All results are saved to the `reports/` directory:

| File | Contents |
|---|---|
| `portfolio_summary_<timestamp>.json` | Full VM inventory with MRS scores, wave assignments, cost estimates |
| `evidence_<vm-name>_<timestamp>.json` | Per-VM raw discovery data (OS, packages, services, ports) |
| `audit_log_<timestamp>.json` | Every tool call with timestamps, inputs, outputs |
| `artifacts/<vm-name>/Dockerfile` | Generated Dockerfile for containerisation |
| `artifacts/<vm-name>/<vm-name>-manifests.yaml` | Kubernetes deployment manifests |
| `artifacts/<vm-name>/PR_DESCRIPTION.md` | Pull request description for the migration change |

---

## Environment Variables Reference

All credentials can be set as environment variables (or saved to `.env`):

```bash
# vCenter
export VCENTER_HOST=vcsa.corp.local
export VCENTER_USER=administrator@vsphere.local
export VCENTER_PASSWORD=<password>
export VCENTER_PORT=443
export VCENTER_SSL_VERIFY=false          # set false for self-signed certs
export VCENTER_DATACENTER=DC-London      # optional — blank = all datacenters
export VCENTER_IMPORT_FILE=/path/to/vms.xlsx  # use instead of live vCenter

# Guest SSH
export GUEST_SSH_USER=root
export GUEST_SSH_KEY=~/.ssh/id_rsa
export GUEST_SSH_PASSWORD=<password>     # alternative to key
export GUEST_SSH_TIMEOUT=30

# Azure Migrate
export AZURE_MIGRATE_SUBSCRIPTION=<subscription-id>
export AZURE_MIGRATE_RESOURCE_GROUP=rg-migration
export AZURE_MIGRATE_PROJECT=corp-migration-project

# HCX
export HCX_MANAGER_URL=https://hcx.corp.local
export HCX_TOKEN=<api-token>

# LLM (not needed with --offline)
export OPENAI_API_KEY=sk-...
```

---

## Quick-Start Cheat Sheet

```bash
# 1. Install
pip install -r requirements.txt

# 2a. Try the demo (no vCenter, no API key)
python main.py --demo --offline --auto

# 2b. Discover real vCenter, no LLM key needed
python main.py --offline --auto
#     → choose option 1 at the vCenter prompt, enter credentials

# 2c. Full live run with LLM planning
python main.py --auto
#     → enter OpenAI key → choose option 1 for vCenter

# 2d. File import from RVTools export
python main.py --offline --auto
#     → choose option 2 at the vCenter prompt, provide path to .xlsx

# 3. Check results
ls reports/
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `SSL: CERTIFICATE_VERIFY_FAILED` | Set `Verify SSL certificate? No` at the wizard prompt, or set `VCENTER_SSL_VERIFY=false` |
| `Authentication failed` | Confirm the service account has at least read-only access on the vCenter root |
| SSH fingerprinting skipped for a VM | VM has no IP, SSH port 22 closed, or VM powered off — listed as `skipped` in evidence, not a fatal error |
| Windows VM SSH fails | Requires OpenSSH feature enabled on Windows Server 2019+ (`Add-WindowsCapability -Name OpenSSH.Server~~~~0.0.1.0 -Online`) |
| `ModuleNotFoundError: pyVmomi` | Run `pip install -r requirements.txt` |
| Azure Migrate `401 Unauthorized` | Run `az login` or configure `AZURE_CLIENT_ID` + `AZURE_CLIENT_SECRET` + `AZURE_TENANT_ID` |
Kubernetes workloads & images	k8s_inventory
Runtime service dependencies (RPS, latency)	apm_service_map
Monthly infrastructure cost	cloud_inventory

After discovery, the workflow continues automatically through Analysis → Planning → Refactoring → Validation, each with its own approval gate — but you can stop at discovery by rejecting the gate.