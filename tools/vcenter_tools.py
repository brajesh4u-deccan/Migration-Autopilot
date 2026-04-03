"""
vCenter / On-Premises VM Discovery & Migration Tools
=====================================================
Provides four discovery handlers and one file-import fallback:

  1. vcenter_inventory_handler   — pyVmomi: full VM + host + datastore + network inventory
  2. guest_os_discovery_handler  — Paramiko SSH: OS fingerprint, services, open ports
  3. network_topology_handler    — pyVmomi: port groups, VLANs, NSX segments
  4. vm_migration_handler        — Azure Migrate REST API (replication + cutover)
  5. file_import_handler         — Excel / CSV fallback when vCenter is unavailable

Each handler signature: async (params, state, dry_run) -> dict
All real-mode code is guarded; if a required library is not installed the
handler raises ImportError with a clear pip-install instruction.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import random
import ssl
from datetime import datetime
from pathlib import Path
from typing import Any

from models.schema import (
    GuestOSInfo, NetworkTopologyEntry, PortfolioState,
    VCenterInventory, VMigrationJob, VMPowerState,
    VMwareDatastore, VMwareHost, VMwareNetwork, VMwareVM,
)

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _check_import(pkg: str, install: str) -> None:
    """Raise a helpful ImportError if an optional dependency is missing."""
    import importlib
    if importlib.util.find_spec(pkg) is None:
        raise ImportError(
            f"Package '{pkg}' is required for live mode. "
            f"Install it with:  pip install {install}"
        )


# ===========================================================================
# 1. vcenter_inventory_handler
# ===========================================================================

async def vcenter_inventory_handler(
    params:  dict[str, Any],
    state:   PortfolioState,
    dry_run: bool,
) -> dict[str, Any]:
    """
    Discover all VMs, ESXi hosts, datastores, and networks from vCenter.

    Params (live mode):
        vcenter_host      : str  — vCenter FQDN or IP
        vcenter_user      : str  — username (e.g. administrator@vsphere.local)
        vcenter_password  : str  — password (never logged)
        vcenter_port      : int  — default 443
        vcenter_ssl_verify: bool — False to accept self-signed certs
        vcenter_datacenter: str  — filter to specific datacenter (optional)

    Returns: serialised VCenterInventory dict
    """
    await asyncio.sleep(0.3)

    if dry_run:
        return _vcenter_inventory_dry_run(params)

    # ── Real mode ────────────────────────────────────────────────────────────
    _check_import("pyVmomi", "pyvmomi>=8.0.0.1")
    from pyVmomi import vim                      # type: ignore  # vmodl removed — unused
    from pyVmomi import connect as vmconnect     # type: ignore

    host      = params["vcenter_host"]
    user      = params["vcenter_user"]
    password  = params["vcenter_password"]
    port      = int(params.get("vcenter_port", 443))
    ssl_verify= bool(params.get("vcenter_ssl_verify", True))
    datacenter_filter = params.get("vcenter_datacenter", "")

    # Build SSL context
    ssl_ctx = ssl.create_default_context()
    if not ssl_verify:
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode    = ssl.CERT_NONE

    si = vmconnect.SmartConnect(
        host      = host,
        user      = user,
        pwd       = password,
        port      = port,
        sslContext = ssl_ctx,
    )

    try:
        content = si.RetrieveContent()
        dc_list  = content.rootFolder.childEntity

        vms:        list[VMwareVM]          = []
        hosts:      list[VMwareHost]        = []
        datastores: list[VMwareDatastore]   = []
        networks:   list[VMwareNetwork]     = []
        dc_name     = None

        for dc in dc_list:
            if not isinstance(dc, vim.Datacenter):
                continue
            if datacenter_filter and dc.name != datacenter_filter:
                continue
            dc_name = dc.name

            # ── VMs ──────────────────────────────────────────────────────
            vm_view = content.viewManager.CreateContainerView(
                dc.vmFolder, [vim.VirtualMachine], True
            )
            for vm in vm_view.view:
                cfg     = vm.config
                summary = vm.summary
                guest   = vm.guest

                ip_list: list[str] = []
                if guest and guest.net:
                    for nic in guest.net:
                        ip_list.extend(nic.ipAddress or [])

                disks: list[dict[str, Any]] = []
                if cfg:
                    for dev in cfg.hardware.device:
                        if isinstance(dev, vim.vm.device.VirtualDisk):
                            disks.append({
                                "label":        dev.deviceInfo.label if dev.deviceInfo else "",
                                "capacity_gb":  round(dev.capacityInKB / 1024 / 1024, 2),
                                "datastore":    dev.backing.fileName if hasattr(dev.backing, "fileName") else "",
                            })

                nics: list[dict[str, Any]] = []
                if cfg:
                    for dev in cfg.hardware.device:
                        if isinstance(dev, vim.vm.device.VirtualEthernetCard):
                            network_name = ""
                            if hasattr(dev.backing, "network"):
                                network_name = dev.backing.network.name if dev.backing.network else ""
                            elif hasattr(dev.backing, "port"):
                                network_name = str(dev.backing.port.portgroupKey or "")
                            nics.append({
                                "label":        dev.deviceInfo.label if dev.deviceInfo else "",
                                "mac_address":  dev.macAddress,
                                "network":      network_name,
                            })

                power_map = {
                    "poweredOn":  VMPowerState.ON,
                    "poweredOff": VMPowerState.OFF,
                    "suspended":  VMPowerState.SUSPENDED,
                }
                power = power_map.get(
                    summary.runtime.powerState if summary else "unknown",
                    VMPowerState.UNKNOWN,
                )

                cluster_name = None
                if vm.resourcePool and vm.resourcePool.parent:
                    parent = vm.resourcePool.parent
                    if isinstance(parent, vim.ClusterComputeResource):
                        cluster_name = parent.name

                vms.append(VMwareVM(
                    vm_id           = str(vm._moId),
                    name            = vm.name,
                    guest_os        = cfg.guestId       if cfg else None,
                    guest_os_full   = cfg.guestFullName if cfg else None,
                    power_state     = power,
                    ip_addresses    = ip_list,
                    cpu_count       = cfg.hardware.numCPU    if cfg else 0,
                    memory_mb       = cfg.hardware.memoryMB  if cfg else 0,
                    disk_gb         = sum(d["capacity_gb"] for d in disks),
                    disks           = disks,
                    network_adapters= nics,
                    host_name       = vm.runtime.host.name if vm.runtime.host else None,
                    datacenter      = dc_name,
                    cluster         = cluster_name,
                    datastore       = vm.datastore[0].name if vm.datastore else None,
                    annotation      = cfg.annotation    if cfg else None,
                    tools_status    = (
                        guest.toolsStatus if guest else None
                    ),
                ))
            vm_view.Destroy()

            # ── ESXi hosts ────────────────────────────────────────────────
            host_view = content.viewManager.CreateContainerView(
                dc.hostFolder, [vim.HostSystem], True
            )
            for esxi in host_view.view:
                cluster = None
                if esxi.parent and isinstance(esxi.parent, vim.ClusterComputeResource):
                    cluster = esxi.parent.name
                hosts.append(VMwareHost(
                    host_id   = str(esxi._moId),
                    name      = esxi.name,
                    cpu_cores = esxi.hardware.cpuInfo.numCpuCores if esxi.hardware else 0,
                    memory_mb = int(esxi.hardware.memorySize / 1024 / 1024) if esxi.hardware else 0,
                    vm_count  = len(esxi.vm),
                    cluster   = cluster,
                    version   = esxi.config.product.fullName if esxi.config else None,
                ))
            host_view.Destroy()

            # ── Datastores ────────────────────────────────────────────────
            ds_view = content.viewManager.CreateContainerView(
                dc.datastoreFolder, [vim.Datastore], True
            )
            for ds in ds_view.view:
                info = ds.info
                summary_ds = ds.summary
                datastores.append(VMwareDatastore(
                    datastore_id = str(ds._moId),
                    name         = ds.name,
                    type         = summary_ds.type if summary_ds else "UNKNOWN",
                    capacity_gb  = round(summary_ds.capacity / 1024**3, 2) if summary_ds else 0,
                    free_gb      = round(summary_ds.freeSpace / 1024**3, 2) if summary_ds else 0,
                ))
            ds_view.Destroy()

            # ── Networks ──────────────────────────────────────────────────
            net_view = content.viewManager.CreateContainerView(
                dc.networkFolder, [vim.Network], True
            )
            for net in net_view.view:
                vlan = None
                ntype = "standard"
                if isinstance(net, vim.dvs.DistributedVirtualPortgroup):
                    ntype = "distributed"
                    cfg_net = net.config
                    if cfg_net and hasattr(cfg_net.defaultPortConfig, "vlan"):
                        vlan_cfg = cfg_net.defaultPortConfig.vlan
                        if hasattr(vlan_cfg, "vlanId") and isinstance(vlan_cfg.vlanId, int):
                            vlan = vlan_cfg.vlanId
                connected = [vm.name for vm in (net.vm or [])]
                networks.append(VMwareNetwork(
                    network_id    = str(net._moId),
                    name          = net.name,
                    vlan_id       = vlan,
                    type          = ntype,
                    connected_vms = connected,
                ))
            net_view.Destroy()

        inventory = VCenterInventory(
            vcenter_host = host,
            datacenter   = dc_name,
            vms          = vms,
            hosts        = hosts,
            datastores   = datastores,
            networks     = networks,
            source       = "vcenter",
        )
        return inventory.model_dump(mode="json")

    finally:
        vmconnect.Disconnect(si)


def _vcenter_inventory_dry_run(params: dict[str, Any]) -> dict[str, Any]:
    """Realistic simulated vCenter inventory for demo/dry-run mode."""
    vms = [
        VMwareVM(vm_id="vm-101", name="payments-svc-01",   guest_os="rhel9_64Guest",     guest_os_full="Red Hat Enterprise Linux 9 (64-bit)", power_state=VMPowerState.ON,  ip_addresses=["10.10.1.101"], cpu_count=4,  memory_mb=8192,  disk_gb=120.0,  host_name="esxi-01.corp.local", datacenter="DC-East", cluster="Prod-Cluster", datastore="DS-SSD-01"),
        VMwareVM(vm_id="vm-102", name="auth-svc-01",        guest_os="ubuntu64Guest",     guest_os_full="Ubuntu Linux (64-bit)",                power_state=VMPowerState.ON,  ip_addresses=["10.10.1.102"], cpu_count=2,  memory_mb=4096,  disk_gb=80.0,   host_name="esxi-01.corp.local", datacenter="DC-East", cluster="Prod-Cluster", datastore="DS-SSD-01"),
        VMwareVM(vm_id="vm-103", name="erp-app-01",         guest_os="windows9Server64Guest", guest_os_full="Windows Server 2019 (64-bit)",     power_state=VMPowerState.ON,  ip_addresses=["10.10.1.103"], cpu_count=8,  memory_mb=32768, disk_gb=500.0,  host_name="esxi-02.corp.local", datacenter="DC-East", cluster="Prod-Cluster", datastore="DS-HDD-02"),
        VMwareVM(vm_id="vm-104", name="erp-db-01",          guest_os="windows9Server64Guest", guest_os_full="Windows Server 2019 (64-bit)",     power_state=VMPowerState.ON,  ip_addresses=["10.10.1.104"], cpu_count=8,  memory_mb=65536, disk_gb=2000.0, host_name="esxi-02.corp.local", datacenter="DC-East", cluster="Prod-Cluster", datastore="DS-HDD-02"),
        VMwareVM(vm_id="vm-105", name="notification-svc-01",guest_os="ubuntu64Guest",     guest_os_full="Ubuntu Linux (64-bit)",                power_state=VMPowerState.ON,  ip_addresses=["10.10.1.105"], cpu_count=2,  memory_mb=4096,  disk_gb=50.0,   host_name="esxi-03.corp.local", datacenter="DC-East", cluster="Dev-Cluster",  datastore="DS-SSD-01"),
        VMwareVM(vm_id="vm-106", name="reporting-worker-01",guest_os="rhel9_64Guest",     guest_os_full="Red Hat Enterprise Linux 9 (64-bit)", power_state=VMPowerState.OFF, ip_addresses=[],             cpu_count=4,  memory_mb=16384, disk_gb=200.0,  host_name="esxi-03.corp.local", datacenter="DC-East", cluster="Dev-Cluster",  datastore="DS-HDD-02"),
    ]
    hosts = [
        VMwareHost(host_id="host-01", name="esxi-01.corp.local", cpu_cores=32, memory_mb=131072, vm_count=2, cluster="Prod-Cluster", version="VMware ESXi 8.0 Update 2"),
        VMwareHost(host_id="host-02", name="esxi-02.corp.local", cpu_cores=32, memory_mb=131072, vm_count=2, cluster="Prod-Cluster", version="VMware ESXi 8.0 Update 2"),
        VMwareHost(host_id="host-03", name="esxi-03.corp.local", cpu_cores=16, memory_mb=65536,  vm_count=2, cluster="Dev-Cluster",  version="VMware ESXi 7.0 Update 3"),
    ]
    datastores = [
        VMwareDatastore(datastore_id="ds-01", name="DS-SSD-01",  type="VMFS", capacity_gb=10240.0, free_gb=4200.0),
        VMwareDatastore(datastore_id="ds-02", name="DS-HDD-02",  type="VMFS", capacity_gb=51200.0, free_gb=12800.0),
        VMwareDatastore(datastore_id="ds-03", name="DS-vSAN-01", type="vSAN", capacity_gb=20480.0, free_gb=8192.0),
    ]
    networks = [
        VMwareNetwork(network_id="net-01", name="PROD-VLAN-101",  vlan_id=101, type="distributed", connected_vms=["payments-svc-01","auth-svc-01"]),
        VMwareNetwork(network_id="net-02", name="PROD-VLAN-102",  vlan_id=102, type="distributed", connected_vms=["erp-app-01","erp-db-01"]),
        VMwareNetwork(network_id="net-03", name="DEV-VLAN-200",   vlan_id=200, type="standard",    connected_vms=["notification-svc-01","reporting-worker-01"]),
        VMwareNetwork(network_id="net-04", name="MGMT-VLAN-10",   vlan_id=10,  type="standard",    connected_vms=[]),
    ]
    inventory = VCenterInventory(
        vcenter_host = params.get("vcenter_host", "vcsa-demo.corp.local"),
        datacenter   = "DC-East",
        vms          = vms,
        hosts        = hosts,
        datastores   = datastores,
        networks     = networks,
        source       = "vcenter",
    )
    result = inventory.model_dump(mode="json")
    result["_dry_run"] = True
    result["vm_count"]   = len(vms)
    result["host_count"] = len(hosts)
    return result


# ===========================================================================
# 2. guest_os_discovery_handler
# ===========================================================================

async def guest_os_discovery_handler(
    params:  dict[str, Any],
    state:   PortfolioState,
    dry_run: bool,
) -> dict[str, Any]:
    """
    Interrogate a VM over SSH to fingerprint the guest OS.

    Params:
        vm_name    : str  — VM name (for labelling)
        ip_address : str  — target IP
        ssh_user   : str  — username
        ssh_key    : str  — path to private key file (preferred)
        ssh_password: str — password (if no key)
        ssh_port   : int  — default 22
        timeout    : int  — connect timeout in seconds

    Returns: serialised GuestOSInfo dict
    """
    await asyncio.sleep(0.4)

    if dry_run:
        return _guest_os_dry_run(params)

    # ── Real mode ────────────────────────────────────────────────────────────
    _check_import("paramiko", "paramiko>=3.4.0")
    import paramiko  # type: ignore

    vm_name  = params["vm_name"]
    ip       = params["ip_address"]
    user     = params["ssh_user"]
    key_path = params.get("ssh_key", "")
    password = params.get("ssh_password", "")
    port     = int(params.get("ssh_port", 22))
    timeout  = int(params.get("timeout", 30))

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    connect_kwargs: dict[str, Any] = {
        "hostname": ip,
        "port":     port,
        "username": user,
        "timeout":  timeout,
    }
    if key_path:
        connect_kwargs["key_filename"] = key_path
    elif password:
        connect_kwargs["password"] = password

    def _run(cmd: str) -> str:
        _, stdout, _ = client.exec_command(cmd, timeout=timeout)
        return stdout.read().decode("utf-8", errors="replace").strip()

    try:
        client.connect(**connect_kwargs)

        # ── Detect OS type first ──────────────────────────────────────────
        uname_raw = _run("uname -s 2>/dev/null || echo 'Windows'")
        is_windows = "windows" in uname_raw.lower() or uname_raw.strip() == ""

        if is_windows:
            # ── Windows guest via SSH (OpenSSH on Windows Server 2019+) ──
            # Note: for older Windows without OpenSSH, use winrm (see docs)
            hostname    = _run("hostname")
            os_raw      = _run('powershell -Command "(Get-WmiObject Win32_OperatingSystem).Caption" 2>$null')
            ver_raw     = _run('powershell -Command "(Get-WmiObject Win32_OperatingSystem).Version" 2>$null')
            os_name     = os_raw.strip() or "Windows (version unknown)"
            os_version  = ver_raw.strip() or None
            kernel_ver  = os_version

            # Installed software (top-100 by name)
            pkg_raw  = _run(
                'powershell -Command "Get-ItemProperty HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* '
                '| Select-Object DisplayName,DisplayVersion | Where-Object {$_.DisplayName} '
                '| ForEach-Object {\"$($_.DisplayName) $($_.DisplayVersion)\"} | Select-Object -First 100" 2>$null'
            )
            packages = [p for p in pkg_raw.splitlines() if p.strip()][:100]

            # Running services
            svc_raw  = _run(
                'powershell -Command "Get-Service | Where-Object {$_.Status -eq \'Running\'} '
                '| Select-Object -ExpandProperty Name" 2>$null'
            )
            services = [s.strip() for s in svc_raw.splitlines() if s.strip()][:50]

            # Open TCP ports — use netstat with a safe PowerShell one-liner
            port_raw = _run(
                "powershell -Command \""
                "netstat -ano | Select-String LISTENING | "
                "ForEach-Object { (($_ -split '\\\\s+')[4]) -replace '.*:','' } | "
                "Sort-Object -Unique"
                "\" 2>$null"
            )
            open_ports: list[dict[str, Any]] = []
            for p in port_raw.splitlines():
                try:
                    open_ports.append({"port": int(p.strip()), "proto": "tcp"})
                except ValueError:
                    pass
            open_ports = open_ports[:30]

            # Java versions
            java_raw = _run(
                'powershell -Command "Get-Command java -ErrorAction SilentlyContinue '
                '| ForEach-Object { & $_.Source -version 2>&1 }" 2>$null'
            )
            java_versions = [l.strip() for l in java_raw.splitlines() if "version" in l.lower()]

            # .NET / .NET Framework versions
            dotnet_raw = _run(
                'powershell -Command '
                '"(Get-ChildItem \'HKLM:\\SOFTWARE\\Microsoft\\NET Framework Setup\\NDP\' -Recurse '
                '| Get-ItemPropertyValue -Name Version -EA 0) -join \'\n\'" 2>$null'
            )
            dotnet_versions = [l.strip() for l in dotnet_raw.splitlines() if l.strip()]
            # Also check .NET Core / .NET 5+
            dotnet_core_raw = _run("dotnet --list-runtimes 2>$null")
            dotnet_versions += [l.strip() for l in dotnet_core_raw.splitlines() if l.strip()]

            discovery_method = "ssh_windows"

        else:
            # ── Linux guest ───────────────────────────────────────────────
            os_release  = _run("cat /etc/os-release 2>/dev/null || echo ''")
            kernel_ver  = _run("uname -r")
            hostname    = _run("hostname")

            os_name = os_version = None
            for line in os_release.splitlines():
                if line.startswith("NAME="):
                    os_name    = line.split("=", 1)[1].strip('"')
                if line.startswith("VERSION="):
                    os_version = line.split("=", 1)[1].strip('"')

            pkg_raw = _run(
                "rpm -qa --qf '%{NAME}-%{VERSION}\n' 2>/dev/null || "
                "dpkg -l 2>/dev/null | awk 'NR>5{print $2\"-\"$3}' || echo ''"
            )
            packages = [p for p in pkg_raw.splitlines() if p][:100]

            svc_raw  = _run(
                "systemctl list-units --type=service --state=running --no-legend 2>/dev/null | "
                "awk '{print $1}' || service --status-all 2>&1 | grep '+' | awk '{print $4}'"
            )
            services = [s for s in svc_raw.splitlines() if s][:50]

            port_raw = _run(
                "ss -tlnp 2>/dev/null | tail -n +2 || netstat -tlnp 2>/dev/null | tail -n +3"
            )
            open_ports = []
            for line in port_raw.splitlines():
                parts = line.split()
                if len(parts) >= 4:
                    addr = parts[3] if len(parts) > 3 else parts[2]
                    pnum = addr.split(":")[-1]
                    try:
                        open_ports.append({"port": int(pnum), "proto": "tcp"})
                    except ValueError:
                        pass
            open_ports = open_ports[:30]

            java_raw = _run(
                "find /usr /opt -name 'java' -type f 2>/dev/null | "
                "xargs -I{} {} -version 2>&1 | grep 'version' | head -5"
            )
            java_versions = [l.strip() for l in java_raw.splitlines() if l.strip()]

            dotnet_raw      = _run("dotnet --list-runtimes 2>/dev/null || echo ''")
            dotnet_versions = [l.strip() for l in dotnet_raw.splitlines() if l.strip()]
            discovery_method = "ssh"

        info = GuestOSInfo(
            vm_name             = vm_name,
            hostname            = hostname,
            os_name             = os_name,
            os_version          = os_version,
            kernel_version      = kernel_ver,
            installed_packages  = packages,
            running_services    = services,
            open_ports          = open_ports,
            java_versions       = java_versions,
            dotnet_versions     = dotnet_versions,
            discovery_method    = discovery_method,
        )
        return info.model_dump(mode="json")

    finally:
        client.close()


def _guest_os_dry_run(params: dict[str, Any]) -> dict[str, Any]:
    vm_name = params.get("vm_name", "vm-demo")
    win     = "erp" in vm_name.lower() or "db" in vm_name.lower()

    if win:
        info = GuestOSInfo(
            vm_name          = vm_name,
            hostname         = vm_name.upper(),
            os_name          = "Windows Server 2019",
            os_version       = "10.0.17763",
            kernel_version   = "NT 10.0",
            installed_packages = ["iis-10.0", "sqlserver-2019", "dotnet-framework-4.8", "java-11.0.22"],
            running_services   = ["W3SVC", "MSSQLSERVER", "WinRM", "RpcSs"],
            open_ports         = [{"port": 80, "proto": "tcp"}, {"port": 443, "proto": "tcp"}, {"port": 1433, "proto": "tcp"}, {"port": 8080, "proto": "tcp"}],
            java_versions      = ["openjdk version 11.0.22 2024-01-16"],
            dotnet_versions    = [".NET Framework 4.8.1 (4.8.9232.0)"],
            discovery_method   = "ssh",
        )
    else:
        info = GuestOSInfo(
            vm_name          = vm_name,
            hostname         = vm_name,
            os_name          = random.choice(["Red Hat Enterprise Linux 9", "Ubuntu 22.04 LTS"]),
            os_version       = random.choice(["9.3", "22.04"]),
            kernel_version   = random.choice(["5.14.0-362.el9.x86_64", "5.15.0-91-generic"]),
            installed_packages = ["java-17-openjdk-17.0.10", "nginx-1.24.0", "python3-3.11.4", "postgresql-15.6", "kafka-3.6.0"],
            running_services   = ["nginx.service", "java-app.service", "postgresql.service", "sshd.service", "chronyd.service"],
            open_ports         = [{"port": 22, "proto": "tcp"}, {"port": 80, "proto": "tcp"}, {"port": 8080, "proto": "tcp"}, {"port": 5432, "proto": "tcp"}],
            java_versions      = ["openjdk version 17.0.10 2024-01-16"],
            dotnet_versions    = [],
            discovery_method   = "ssh",
        )
    result = info.model_dump(mode="json")
    result["_dry_run"] = True
    return result


# ===========================================================================
# 3. network_topology_handler
# ===========================================================================

async def network_topology_handler(
    params:  dict[str, Any],
    state:   PortfolioState,
    dry_run: bool,
) -> dict[str, Any]:
    """
    Build a full network topology map: port groups, VLANs, NSX segments.

    Params (live mode): same vCenter credentials as vcenter_inventory_handler.
    Returns: list of NetworkTopologyEntry dicts + VLAN summary.
    """
    await asyncio.sleep(0.2)

    if dry_run:
        return _network_topology_dry_run(params)

    # ── Real mode ────────────────────────────────────────────────────────────
    _check_import("pyVmomi", "pyvmomi>=8.0.0.1")
    from pyVmomi import vim                    # type: ignore
    from pyVmomi import connect as vmconnect   # type: ignore

    host      = params["vcenter_host"]
    user      = params["vcenter_user"]
    password  = params["vcenter_password"]
    port      = int(params.get("vcenter_port", 443))
    ssl_verify= bool(params.get("vcenter_ssl_verify", True))

    ssl_ctx = ssl.create_default_context()
    if not ssl_verify:
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode    = ssl.CERT_NONE

    si = vmconnect.SmartConnect(
        host=host, user=user, pwd=password, port=port, sslContext=ssl_ctx
    )
    try:
        content  = si.RetrieveContent()
        segments: list[NetworkTopologyEntry] = []
        vlan_set: set[int] = set()

        net_view = content.viewManager.CreateContainerView(
            content.rootFolder, [vim.Network], True
        )
        for net in net_view.view:
            vlan = None
            ntype = "standard"
            subnet = gateway = None

            if isinstance(net, vim.dvs.DistributedVirtualPortgroup):
                ntype   = "distributed"
                cfg_net = net.config
                if cfg_net and hasattr(cfg_net.defaultPortConfig, "vlan"):
                    vlan_cfg = cfg_net.defaultPortConfig.vlan
                    if hasattr(vlan_cfg, "vlanId") and isinstance(vlan_cfg.vlanId, int):
                        vlan = vlan_cfg.vlanId
                        vlan_set.add(vlan)
                # Extract gateway/subnet from DVPortgroup custom config fields if present
                if cfg_net and hasattr(cfg_net, "description") and cfg_net.description:
                    desc = cfg_net.description
                    # Convention: description may contain "gw=10.0.1.1 subnet=10.0.1.0/24"
                    for token in desc.split():
                        if token.startswith("gw="):
                            gateway = token[3:].strip()
                        elif token.startswith("subnet="):
                            subnet = token[7:].strip()

            # NSX segment detection — by name heuristic OR opaque network type
            is_opaque = isinstance(net, vim.OpaqueNetwork)
            if is_opaque or "nsx" in net.name.lower() or "segment" in net.name.lower():
                ntype = "nsx_segment"
                # OpaqueNetwork ID often encodes subnet info in summary
                if is_opaque and hasattr(net, "summary") and net.summary:
                    opaque_id = getattr(net.summary, "opaqueNetworkId", None)
                    if opaque_id:
                        subnet = subnet or str(opaque_id)  # use as identifier until NSX API call

            connected = [vm.name for vm in (net.vm or [])]
            segments.append(NetworkTopologyEntry(
                segment_name  = net.name,
                vlan_id       = vlan,
                segment_type  = ntype,
                gateway       = gateway,
                subnet        = subnet,
                connected_vms = connected,
            ))
        net_view.Destroy()

        return {
            "vcenter_host":    host,
            "segment_count":   len(segments),
            "vlan_ids":        sorted(vlan_set),
            "segments":        [s.model_dump(mode="json") for s in segments],
            "nsx_detected":    any(s.segment_type == "nsx_segment" for s in segments),
            "collected_at":    datetime.utcnow().isoformat(),
        }
    finally:
        vmconnect.Disconnect(si)


def _network_topology_dry_run(params: dict[str, Any]) -> dict[str, Any]:
    segments = [
        NetworkTopologyEntry(segment_name="PROD-VLAN-101",    vlan_id=101, segment_type="distributed", gateway="10.10.1.1",   subnet="10.10.1.0/24",  connected_vms=["payments-svc-01","auth-svc-01"]),
        NetworkTopologyEntry(segment_name="PROD-VLAN-102",    vlan_id=102, segment_type="distributed", gateway="10.10.2.1",   subnet="10.10.2.0/24",  connected_vms=["erp-app-01","erp-db-01"]),
        NetworkTopologyEntry(segment_name="DEV-VLAN-200",     vlan_id=200, segment_type="standard",    gateway="10.20.0.1",   subnet="10.20.0.0/24",  connected_vms=["notification-svc-01","reporting-worker-01"]),
        NetworkTopologyEntry(segment_name="MGMT-VLAN-10",     vlan_id=10,  segment_type="standard",    gateway="10.0.0.1",    subnet="10.0.0.0/24",   connected_vms=[]),
        NetworkTopologyEntry(segment_name="NSX-Segment-DMZ",  vlan_id=None,segment_type="nsx_segment", gateway="192.168.1.1", subnet="192.168.1.0/28",connected_vms=[]),
    ]
    return {
        "vcenter_host":  params.get("vcenter_host", "vcsa-demo.corp.local"),
        "segment_count": len(segments),
        "vlan_ids":      [101, 102, 200, 10],
        "segments":      [s.model_dump(mode="json") for s in segments],
        "nsx_detected":  True,
        "collected_at":  datetime.utcnow().isoformat(),
        "_dry_run":      True,
    }


# ===========================================================================
# 4. vm_migration_handler
# ===========================================================================

async def vm_migration_handler(
    params:  dict[str, Any],
    state:   PortfolioState,
    dry_run: bool,
) -> dict[str, Any]:
    """
    Initiate a VM migration job using Azure Migrate REST API.
    Supports three migration tools: azure_migrate | vmware_hcx | vmotion

    Params:
        vm_name                   : str
        migration_tool            : str   — "azure_migrate" | "vmware_hcx" | "vmotion"
        # Azure Migrate params
        subscription_id           : str
        resource_group            : str
        migrate_project           : str
        target_resource_group     : str
        target_network            : str
        target_vm_sku             : str   — Azure VM size, e.g. "Standard_D4s_v3"
        # HCX / vMotion params
        hcx_manager_url           : str
        target_cluster            : str
        target_datastore          : str
        action                    : str   — "replicate" | "cutover" | "status"

    Returns: VMigrationJob dict
    """
    await asyncio.sleep(0.5)

    if dry_run:
        return _vm_migration_dry_run(params)

    tool   = params.get("migration_tool", "azure_migrate")
    action = params.get("action", "replicate")

    if tool == "azure_migrate":
        return await _azure_migrate_handler(params, action)
    elif tool == "vmware_hcx":
        return await _hcx_migration_handler(params, action)
    elif tool == "vmotion":
        return await _vmotion_handler(params, action)
    else:
        raise ValueError(f"Unknown migration_tool '{tool}'. Choose: azure_migrate | vmware_hcx | vmotion")


async def _azure_migrate_handler(params: dict[str, Any], action: str) -> dict[str, Any]:
    """
    Azure Migrate Server Migration — uses Azure REST API directly via httpx.

    NOTE: azure-mgmt-migrate covers assessment/discovery only.  Actual VM
    replication and cutover use Azure Site Recovery (ASR) REST APIs,
    accessed here directly so we avoid a heavy SDK dependency.

    Prerequisites:
      - Azure Migrate appliance deployed and registered to the project
      - VMs already discovered in the Azure Migrate project
      - Service principal or managed identity with 'Contributor' on the
        Recovery Services vault created by Azure Migrate

    Required params:
        subscription_id, resource_group, migrate_project, vault_name,
        fabric_name, protection_container, vm_name, target_resource_group
    Optional:
        target_vm_sku  (e.g. "Standard_D4s_v3")
        target_network (Azure VNet resource ID)
    """
    _check_import("httpx",           "httpx>=0.27.0")
    _check_import("azure.identity",  "azure-identity>=1.16.0")

    import httpx                                          # type: ignore
    from azure.identity import DefaultAzureCredential    # type: ignore

    subscription_id   = params["subscription_id"]
    resource_group    = params["resource_group"]
    vault_name        = params["vault_name"]              # Recovery Services vault
    fabric_name       = params["fabric_name"]             # ASR fabric (= vCenter site)
    container_name    = params["protection_container"]    # ASR protection container
    vm_name           = params["vm_name"]
    api_version       = "2023-06-01"                      # ASR stable API version

    # Acquire bearer token
    credential = DefaultAzureCredential()
    token      = credential.get_token("https://management.azure.com/.default").token
    headers    = {
        "Authorization": f"Bearer {token}",
        "Content-Type":  "application/json",
    }
    base_url = (
        f"https://management.azure.com/subscriptions/{subscription_id}"
        f"/resourceGroups/{resource_group}"
        f"/providers/Microsoft.RecoveryServices/vaults/{vault_name}"
    )

    # ── Replicate (enable replication) ──────────────────────────────────
    if action == "replicate":
        # Policy and replication extension must already exist in the vault.
        # This call enables replication for the discovered machine.
        item_name = vm_name.replace(" ", "_")
        url = (
            f"{base_url}/replicationFabrics/{fabric_name}"
            f"/replicationProtectionContainers/{container_name}"
            f"/replicationProtectedItems/{item_name}?api-version={api_version}"
        )
        payload = {
            "properties": {
                "policyId": (
                    f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
                    f"/providers/Microsoft.RecoveryServices/vaults/{vault_name}"
                    f"/replicationPolicies/MigratePolicy"
                ),
                "providerSpecificDetails": {
                    "instanceType": "VMwareCbt",
                    "vmwareMachineId": params.get("vmware_machine_id", ""),
                    "targetResourceGroupId": (
                        f"/subscriptions/{subscription_id}"
                        f"/resourceGroups/{params.get('target_resource_group', resource_group)}"
                    ),
                    "targetNetworkId": params.get("target_network", ""),
                    "targetVmSize":    params.get("target_vm_sku", "Standard_D4s_v3"),
                    "licenseType":     params.get("license_type", "NoLicenseType"),
                    "dataMoverRunAsAccountId": params.get("data_mover_account_id", ""),
                    "snapshotRunAsAccountId":  params.get("snapshot_account_id", ""),
                },
            }
        }
        async with httpx.AsyncClient() as c:
            resp = await c.put(url, json=payload, headers=headers, timeout=60)
            resp.raise_for_status()
            data = resp.json()
        return VMigrationJob(
            job_id       = data.get("name", f"asr-{vm_name}"),
            vm_name      = vm_name,
            tool         = "azure_migrate",
            status       = "replicating",
            target       = params.get("target_resource_group", resource_group),
            started_at   = datetime.utcnow(),
            progress_pct = 0.0,
        ).model_dump(mode="json")

    # ── Cutover (migrate the VM) ─────────────────────────────────────────
    if action == "cutover":
        item_name = vm_name.replace(" ", "_")
        url = (
            f"{base_url}/replicationFabrics/{fabric_name}"
            f"/replicationProtectionContainers/{container_name}"
            f"/replicationProtectedItems/{item_name}/migrate?api-version={api_version}"
        )
        payload = {
            "properties": {
                "providerSpecificDetails": {
                    "instanceType":    "VMwareCbt",
                    "performShutdown": str(params.get("perform_shutdown", True)).lower(),
                }
            }
        }
        async with httpx.AsyncClient() as c:
            resp = await c.post(url, json=payload, headers=headers, timeout=60)
            resp.raise_for_status()
            data = resp.json()
        return VMigrationJob(
            job_id       = data.get("name", f"cutover-{vm_name}"),
            vm_name      = vm_name,
            tool         = "azure_migrate",
            status       = "cutover",
            target       = params.get("target_resource_group", resource_group),
            started_at   = datetime.utcnow(),
            progress_pct = 90.0,
        ).model_dump(mode="json")

    # ── Status (check replication health) ────────────────────────────────
    if action == "status":
        item_name = vm_name.replace(" ", "_")
        url = (
            f"{base_url}/replicationFabrics/{fabric_name}"
            f"/replicationProtectionContainers/{container_name}"
            f"/replicationProtectedItems/{item_name}?api-version={api_version}"
        )
        async with httpx.AsyncClient() as c:
            resp = await c.get(url, headers=headers, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        props      = data.get("properties", {})
        pct_raw    = props.get("providerSpecificDetails", {}).get("migrationProgressPercentage", 0)
        state      = props.get("migrationState", "Unknown")
        state_map  = {
            "EnableMigrationInProgress": "replicating",
            "MigrationSucceeded":        "completed",
            "MigrationFailed":           "failed",
            "MigrationInProgress":       "cutover",
        }
        return VMigrationJob(
            job_id       = data.get("name", item_name),
            vm_name      = vm_name,
            tool         = "azure_migrate",
            status       = state_map.get(state, state.lower()),
            target       = params.get("target_resource_group", resource_group),
            progress_pct = float(pct_raw),
        ).model_dump(mode="json")

    raise ValueError(f"Unsupported Azure Migrate action: '{action}'. Use: replicate | cutover | status")


async def _hcx_migration_handler(params: dict[str, Any], action: str) -> dict[str, Any]:
    """
    VMware HCX migration via HCX Manager REST API.
    Requires HCX deployed and paired between source and target.
    """
    _check_import("httpx", "httpx>=0.27.0")
    import httpx  # type: ignore

    hcx_url  = params["hcx_manager_url"].rstrip("/")
    vm_name  = params["vm_name"]
    token    = params.get("hcx_token", "")          # HCX session token

    headers  = {"Content-Type": "application/json", "x-hm-authorization": token}

    if action == "replicate":
        # POST /hybridity/api/migrations — start Replication Assisted vMotion (RAV)
        payload = {
            "migrationType":  "RAV",
            "sourceSite":     params.get("source_site",  "OnPrem"),
            "destinationSite":params.get("target_site",  "Azure-VMC"),
            "migrateVMs": [{
                "vmName":       vm_name,
                "trunkNICs":    params.get("trunk_nics",    []),
                "transferNICs": params.get("transfer_nics", []),
            }],
        }
        async with httpx.AsyncClient(verify=params.get("ssl_verify", True)) as c:
            resp = await c.post(f"{hcx_url}/hybridity/api/migrations", json=payload, headers=headers, timeout=60)
            resp.raise_for_status()
            data = resp.json()
        return VMigrationJob(
            job_id      = data.get("migrationId", "hcx-pending"),
            vm_name     = vm_name,
            tool        = "vmware_hcx",
            status      = "replicating",
            started_at  = datetime.utcnow(),
            progress_pct= 0.0,
        ).model_dump(mode="json")

    if action == "cutover":
        # POST /hybridity/api/migrations/{migrationId}/actions — trigger cutover
        migration_id = params.get("migration_id", "")
        if not migration_id:
            raise ValueError("'migration_id' is required for HCX cutover action")
        url = f"{hcx_url}/hybridity/api/migrations/{migration_id}/actions"
        payload = {"action": "switchOver", "forcePowerOff": params.get("force_power_off", False)}
        async with httpx.AsyncClient(verify=params.get("ssl_verify", True)) as c:
            resp = await c.post(url, json=payload, headers=headers, timeout=60)
            resp.raise_for_status()
            data = resp.json()
        return VMigrationJob(
            job_id       = migration_id,
            vm_name      = vm_name,
            tool         = "vmware_hcx",
            status       = "cutover",
            started_at   = datetime.utcnow(),
            progress_pct = 90.0,
        ).model_dump(mode="json")

    if action == "status":
        # GET /hybridity/api/migrations/{migrationId}
        migration_id = params.get("migration_id", "")
        if not migration_id:
            raise ValueError("'migration_id' is required for HCX status action")
        url = f"{hcx_url}/hybridity/api/migrations/{migration_id}"
        async with httpx.AsyncClient(verify=params.get("ssl_verify", True)) as c:
            resp = await c.get(url, headers=headers, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        state_map = {
            "RUNNING":      "replicating",
            "COMPLETED":    "completed",
            "FAILED":       "failed",
            "SWITCHINGOVER":"cutover",
        }
        raw_state = data.get("state", "UNKNOWN").upper()
        return VMigrationJob(
            job_id       = migration_id,
            vm_name      = vm_name,
            tool         = "vmware_hcx",
            status       = state_map.get(raw_state, raw_state.lower()),
            progress_pct = float(data.get("progressPercentage", 0)),
        ).model_dump(mode="json")

    raise ValueError(f"Unsupported HCX action: '{action}'. Use: replicate | cutover | status")


async def _vmotion_handler(params: dict[str, Any], action: str) -> dict[str, Any]:
    """
    Intra-vCenter vMotion (live VM migration between ESXi hosts/datastores).
    Requires pyVmomi and source + target host in the same vCenter.
    """
    _check_import("pyVmomi", "pyvmomi>=8.0.0.1")
    from pyVmomi import vim                    # type: ignore
    from pyVmomi import connect as vmconnect   # type: ignore

    host      = params["vcenter_host"]
    user      = params["vcenter_user"]
    password  = params["vcenter_password"]
    vm_name   = params["vm_name"]
    tgt_host  = params["target_host"]      # ESXi FQDN
    tgt_ds    = params.get("target_datastore", "")

    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode    = ssl.CERT_NONE

    si = vmconnect.SmartConnect(
        host=host, user=user, pwd=password, port=443, sslContext=ssl_ctx
    )
    try:
        content  = si.RetrieveContent()
        vm_view  = content.viewManager.CreateContainerView(
            content.rootFolder, [vim.VirtualMachine], True
        )
        vm_obj   = next((v for v in vm_view.view if v.name == vm_name), None)
        vm_view.Destroy()
        if vm_obj is None:
            raise ValueError(f"VM '{vm_name}' not found in vCenter")

        host_view = content.viewManager.CreateContainerView(
            content.rootFolder, [vim.HostSystem], True
        )
        tgt_host_obj = next((h for h in host_view.view if h.name == tgt_host), None)
        host_view.Destroy()
        if tgt_host_obj is None:
            raise ValueError(f"Target host '{tgt_host}' not found in vCenter")

        relocate_spec      = vim.vm.RelocateSpec()
        relocate_spec.host = tgt_host_obj
        # resourcePool lives on ClusterComputeResource or ComputeResource parent
        # getattr guard prevents AttributeError on standalone hosts outside a cluster
        parent_pool = getattr(tgt_host_obj.parent, "resourcePool", None)
        if parent_pool is None and hasattr(tgt_host_obj, "parent"):
            # Standalone host — use the host's own resource pool
            parent_pool = getattr(tgt_host_obj, "resourcePool", None)
        relocate_spec.pool = parent_pool

        if tgt_ds:
            ds_view = content.viewManager.CreateContainerView(
                content.rootFolder, [vim.Datastore], True
            )
            ds_obj = next((d for d in ds_view.view if d.name == tgt_ds), None)
            ds_view.Destroy()
            if ds_obj:
                relocate_spec.datastore = ds_obj

        task = vm_obj.Relocate(relocate_spec)
        # Task runs asynchronously; return immediately with job ID
        return VMigrationJob(
            job_id      = str(task._moId),
            vm_name     = vm_name,
            tool        = "vmotion",
            status      = "replicating",
            source_host = vm_obj.runtime.host.name if vm_obj.runtime.host else None,
            target      = tgt_host,
            started_at  = datetime.utcnow(),
            progress_pct= 0.0,
        ).model_dump(mode="json")
    finally:
        vmconnect.Disconnect(si)


def _vm_migration_dry_run(params: dict[str, Any]) -> dict[str, Any]:
    vm_name = params.get("vm_name", "vm-demo")
    tool    = params.get("migration_tool", "azure_migrate")
    action  = params.get("action", "replicate")
    status_map = {
        "replicate": "replicating",
        "cutover":   "cutover",
        "status":    "replicating",
    }
    job = VMigrationJob(
        job_id       = f"job-{vm_name}-{random.randint(1000,9999)}",
        vm_name      = vm_name,
        tool         = tool,
        status       = status_map.get(action, "pending"),
        source_host  = "esxi-01.corp.local",
        target       = params.get("target_resource_group", "rg-migration-landing"),
        started_at   = datetime.utcnow(),
        progress_pct = random.uniform(10, 85) if action == "status" else 5.0,
    )
    result = job.model_dump(mode="json")
    result["_dry_run"] = True
    return result


# ===========================================================================
# 5. file_import_handler  (Excel / CSV fallback)
# ===========================================================================

# Expected column names (case-insensitive, spaces normalised to underscores)
FILE_IMPORT_COLUMNS = {
    "vm_name":       ["vm_name", "name", "vm name", "virtual machine", "virtual machine name"],
    "ip_address":    ["ip_address", "ip", "ip address", "primary ip"],
    "guest_os":      ["guest_os", "os", "operating system", "guestos"],
    "cpu_count":     ["cpu_count", "cpus", "cpu", "num cpu", "vcpu"],
    "memory_mb":     ["memory_mb", "memory", "ram", "memory (mb)", "ram (mb)"],
    "memory_gb":     ["memory_gb", "memory (gb)", "ram (gb)", "ram gb"],
    "disk_gb":       ["disk_gb", "disk", "storage", "disk (gb)", "storage (gb)", "provisioned storage gb"],
    "power_state":   ["power_state", "power", "powerstate", "power state"],
    "host_name":     ["host_name", "esxi host", "host", "esx host"],
    "cluster":       ["cluster", "cluster name"],
    "datacenter":    ["datacenter", "dc", "data center"],
    "datastore":     ["datastore", "ds", "datastore name"],
    "network":       ["network", "vlan", "port group", "network name"],
    "team_owner":    ["team_owner", "team", "owner", "owner team"],
    "criticality":   ["criticality", "business criticality", "priority"],
    "annotation":    ["annotation", "notes", "description", "comments"],
}


def _normalise_col(col: str) -> str:
    return col.lower().strip().replace(" ", "_").replace("-", "_")


def _map_columns(headers: list[str]) -> dict[str, int]:
    """Map canonical field names to column indices."""
    normed = [_normalise_col(h) for h in headers]
    mapping: dict[str, int] = {}
    for canonical, aliases in FILE_IMPORT_COLUMNS.items():
        for alias in aliases:
            alias_n = _normalise_col(alias)
            if alias_n in normed:
                mapping[canonical] = normed.index(alias_n)
                break
    return mapping


def _row_to_vm(row: list[str], col_map: dict[str, int], row_idx: int) -> VMwareVM:
    def get(field: str, default: str = "") -> str:
        idx = col_map.get(field)
        if idx is None or idx >= len(row):
            return default
        return row[idx].strip()

    name = get("vm_name") or f"vm-imported-{row_idx}"

    # Memory: prefer memory_mb, fall back to memory_gb * 1024
    mem_mb = 0
    if "memory_mb" in col_map:
        try: mem_mb = int(float(get("memory_mb") or 0))
        except ValueError: pass
    elif "memory_gb" in col_map:
        try: mem_mb = int(float(get("memory_gb") or 0) * 1024)
        except ValueError: pass

    disk_gb = 0.0
    try: disk_gb = float(get("disk_gb") or 0)
    except ValueError: pass

    cpu = 0
    try: cpu = int(float(get("cpu_count") or 0))
    except ValueError: pass

    power_raw = get("power_state", "unknown").lower()
    power_map_import = {
        "on": VMPowerState.ON, "poweredon": VMPowerState.ON, "running": VMPowerState.ON,
        "off":VMPowerState.OFF,"poweredoff":VMPowerState.OFF,"stopped": VMPowerState.OFF,
        "suspended":VMPowerState.SUSPENDED,
    }
    power = power_map_import.get(power_raw, VMPowerState.UNKNOWN)

    ip_raw = get("ip_address")
    ips    = [ip.strip() for ip in ip_raw.split(",") if ip.strip()] if ip_raw else []

    return VMwareVM(
        vm_id       = f"import-{row_idx}",
        name        = name,
        guest_os    = get("guest_os"),
        guest_os_full=get("guest_os"),
        power_state = power,
        ip_addresses= ips,
        cpu_count   = cpu,
        memory_mb   = mem_mb,
        disk_gb     = disk_gb,
        host_name   = get("host_name"),
        datacenter  = get("datacenter"),
        cluster     = get("cluster"),
        datastore   = get("datastore"),
        annotation  = get("annotation"),
        source      = "file_import",
    )


async def file_import_handler(
    params:  dict[str, Any],
    state:   PortfolioState,
    dry_run: bool,
) -> dict[str, Any]:
    """
    Import a VM inventory from an Excel (.xlsx) or CSV file.
    Used when vCenter is unavailable.

    Params:
        file_path     : str — absolute path to .xlsx or .csv file
        sheet_name    : str — Excel sheet name (default: first sheet)

    Returns: VCenterInventory-compatible dict with source="file_import"
    """
    await asyncio.sleep(0.2)

    if dry_run:
        return _file_import_dry_run(params)

    file_path = Path(params.get("file_path", ""))
    if not file_path.exists():
        raise FileNotFoundError(
            f"VM inventory file not found: {file_path}\n"
            "Please supply an Excel (.xlsx) or CSV (.csv) file with VM details."
        )

    suffix = file_path.suffix.lower()
    rows: list[list[str]] = []

    if suffix == ".csv":
        with file_path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            all_rows = list(reader)
        if not all_rows:
            raise ValueError("CSV file is empty.")
        headers = all_rows[0]
        rows    = all_rows[1:]

    elif suffix in (".xlsx", ".xls"):
        _check_import("openpyxl", "openpyxl>=3.1.2")
        import openpyxl  # type: ignore
        wb    = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        sheet_name = params.get("sheet_name")
        ws    = wb[sheet_name] if sheet_name and sheet_name in wb.sheetnames else wb.active
        all_rows = [[str(cell.value or "") for cell in row] for row in ws.iter_rows()]
        wb.close()
        if not all_rows:
            raise ValueError("Excel file is empty.")
        headers = all_rows[0]
        rows    = all_rows[1:]
    else:
        raise ValueError(f"Unsupported file type '{suffix}'. Use .xlsx or .csv")

    col_map  = _map_columns(headers)
    if "vm_name" not in col_map:
        raise ValueError(
            "Could not find a 'VM Name' column. "
            f"Expected one of: {FILE_IMPORT_COLUMNS['vm_name']}. "
            f"Found columns: {headers}"
        )

    vms: list[VMwareVM] = []
    errors: list[str]   = []
    for idx, row in enumerate(rows, start=2):
        if not any(cell.strip() for cell in row):
            continue     # skip blank rows
        try:
            vms.append(_row_to_vm(row, col_map, idx))
        except Exception as exc:
            errors.append(f"Row {idx}: {exc}")

    inventory = VCenterInventory(
        vcenter_host = str(file_path),
        datacenter   = "imported",
        vms          = vms,
        source       = "file_import",
    )
    result = inventory.model_dump(mode="json")
    result["vm_count"]       = len(vms)
    result["import_errors"]  = errors
    result["columns_mapped"] = list(col_map.keys())
    result["source_file"]    = str(file_path)
    return result


def _file_import_dry_run(params: dict[str, Any]) -> dict[str, Any]:
    """Return a sample of what a successful file import produces."""
    sample_vms = [
        VMwareVM(vm_id="import-1", name="web-server-01", guest_os="ubuntu64Guest", guest_os_full="Ubuntu 22.04 LTS",                 power_state=VMPowerState.ON,  ip_addresses=["10.10.5.10"], cpu_count=4,  memory_mb=8192,  disk_gb=100.0,  host_name="esxi-01.corp.local", source="file_import"),
        VMwareVM(vm_id="import-2", name="app-server-01", guest_os="rhel9_64Guest", guest_os_full="Red Hat Enterprise Linux 9",        power_state=VMPowerState.ON,  ip_addresses=["10.10.5.11"], cpu_count=8,  memory_mb=16384, disk_gb=200.0,  host_name="esxi-02.corp.local", source="file_import"),
        VMwareVM(vm_id="import-3", name="db-server-01",  guest_os="windows9Server64Guest", guest_os_full="Windows Server 2019",       power_state=VMPowerState.ON,  ip_addresses=["10.10.5.12"], cpu_count=8,  memory_mb=32768, disk_gb=1000.0, host_name="esxi-02.corp.local", source="file_import"),
        VMwareVM(vm_id="import-4", name="batch-server-01",guest_os="rhel9_64Guest",guest_os_full="Red Hat Enterprise Linux 9",        power_state=VMPowerState.OFF, ip_addresses=[],             cpu_count=4,  memory_mb=8192,  disk_gb=200.0,  host_name="esxi-03.corp.local", source="file_import"),
    ]
    inventory = VCenterInventory(
        vcenter_host = params.get("file_path", "vm-inventory-sample.xlsx"),
        datacenter   = "imported",
        vms          = sample_vms,
        source       = "file_import",
    )
    result = inventory.model_dump(mode="json")
    result["vm_count"]       = len(sample_vms)
    result["import_errors"]  = []
    result["columns_mapped"] = list(FILE_IMPORT_COLUMNS.keys())
    result["source_file"]    = params.get("file_path", "vm-inventory-sample.xlsx")
    result["_dry_run"]       = True
    result["sample_columns"] = (
        "Expected Excel/CSV columns: VM Name, IP Address, Guest OS, CPU Count, "
        "Memory (GB), Disk (GB), Power State, ESXi Host, Cluster, Datacenter, "
        "Datastore, Network, Team Owner, Criticality, Annotation/Notes"
    )
    return result
