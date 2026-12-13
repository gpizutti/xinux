import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CpuRamInfo:
    cpu_model: str
    ram_total_gb: float
    ram_used_gb: float
    ram_percent: float


@dataclass
class SwapInfo:
    swap_total_mb: int
    swap_free_mb: int
    swappiness: int


def get_cpu_ram_info() -> CpuRamInfo:
    cpu_model = "Processador desconhecido"
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break

    mem_total_kb = 0
    mem_avail_kb = 0
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("MemTotal:"):
                parts = line.split()
                if len(parts) >= 2:
                    mem_total_kb = int(parts[1])
            elif line.startswith("MemAvailable:"):
                parts = line.split()
                if len(parts) >= 2:
                    mem_avail_kb = int(parts[1])

    gib = 1024.0 * 1024.0
    total_gb = round(mem_total_kb / gib, 2) if mem_total_kb > 0 else 0.0
    used_kb = max(0, mem_total_kb - mem_avail_kb)
    used_gb = round(used_kb / gib, 2) if mem_total_kb > 0 else 0.0
    pct = round((used_kb / mem_total_kb) * 100.0, 1) if mem_total_kb > 0 else 0.0

    return CpuRamInfo(
        cpu_model=cpu_model,
        ram_total_gb=total_gb,
        ram_used_gb=used_gb,
        ram_percent=pct,
    )


def get_swap_swappiness() -> SwapInfo:
    swap_total_kb = 0
    swap_free_kb = 0
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("SwapTotal:"):
                parts = line.split()
                if len(parts) >= 2:
                    swap_total_kb = int(parts[1])
            elif line.startswith("SwapFree:"):
                parts = line.split()
                if len(parts) >= 2:
                    swap_free_kb = int(parts[1])

    swappiness = 60
    sw_path = Path("/proc/sys/vm/swappiness")
    if sw_path.exists():
        try:
            swappiness = int(sw_path.read_text(encoding="utf-8").strip())
        except ValueError:
            swappiness = 60

    return SwapInfo(
        swap_total_mb=swap_total_kb // 1024,
        swap_free_mb=swap_free_kb // 1024,
        swappiness=swappiness,
    )


def get_vfs_cache_pressure() -> int:
    vfs_path = Path("/proc/sys/vm/vfs_cache_pressure")
    if vfs_path.exists():
        try:
            return int(vfs_path.read_text(encoding="utf-8").strip())
        except ValueError:
            return 100
    return 100
