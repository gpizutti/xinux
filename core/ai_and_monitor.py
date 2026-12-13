import glob as _glob
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class MountedDiskInfo:
    device: str
    mountpoint: str
    fstype: str
    total_gb: float
    used_gb: float
    free_gb: float
    used_percent: float


@dataclass
class GpuDeviceInfo:
    vendor: str  # "NVIDIA", "AMD", "INTEL", "UNKNOWN"
    name: str
    driver: str
    vram_or_status: str


@dataclass
class SystemToolStatus:
    id: str
    name: str
    description: str
    installed_native: bool
    installed_flatpak: bool
    flatpak_id: str = ""
    launch_cmd: str = ""


@dataclass
class AiAppItem:
    id: str
    name: str
    badge: str
    description: str
    info_url: str
    installed_local: bool
    installed_flatpak: bool
    installed_snap: bool
    has_local: bool = True
    local_label: str = "Instalar Local"
    flatpak_id: str = ""
    snap_name: str = ""


@dataclass
class CpuMonitorSnapshot:
    vendor: str
    model: str
    architecture: str
    physical_cores: int | None
    logical_cpus: int
    cache_summary: str
    usage_percent: float
    current_clock_avg_mhz: float | None
    current_clock_min_mhz: float | None
    current_clock_max_mhz: float | None
    governor: str
    avx_active: list[str] = field(default_factory=list)
    cpu_features_active: list[str] = field(default_factory=list)
    temperatures_c: list[tuple[str, float]] = field(default_factory=list)
    tdp_watts: list[tuple[str, float]] = field(default_factory=list)
    voltages_v: list[tuple[str, float]] = field(default_factory=list)
    active_mitigations: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class NetworkInterfaceSnapshot:
    iface: str
    kind: str
    state: str
    driver: str
    mac: str
    ipv4: list[str] = field(default_factory=list)
    ipv6: list[str] = field(default_factory=list)
    link_speed_mbps: int | None = None
    duplex: str = ""
    mtu: int | None = None
    rx_mbs: float = 0.0
    tx_mbs: float = 0.0
    rx_mbps: float = 0.0
    tx_mbps: float = 0.0
    rx_pps: float = 0.0
    tx_pps: float = 0.0
    temperature_c: float | None = None
    voltage_v: float | None = None


PCI_VENDOR_MAP: dict[str, str] = {
    "0x10de": "NVIDIA",
    "0x1002": "AMD",
    "0x1022": "AMD",
    "0x8086": "INTEL",
}

GPU_DEVICE_MODELS: dict[str, dict[str, str]] = {
    "NVIDIA": {
        "0x1e02": "NVIDIA TITAN RTX",
        "0x1e04": "NVIDIA GeForce RTX 2080 Ti",
        "0x1e07": "NVIDIA GeForce RTX 2080 Ti",
        "0x1e81": "NVIDIA GeForce RTX 2080 Super",
        "0x1e82": "NVIDIA GeForce RTX 2080",
        "0x1e87": "NVIDIA GeForce RTX 2080",
        "0x1e84": "NVIDIA GeForce RTX 2070 Super",
        "0x1ec7": "NVIDIA GeForce RTX 2070 Super",
        "0x1f02": "NVIDIA GeForce RTX 2070",
        "0x1f07": "NVIDIA GeForce RTX 2070",
        "0x1f06": "NVIDIA GeForce RTX 2060 Super",
        "0x1f47": "NVIDIA GeForce RTX 2060 Super",
        "0x1e89": "NVIDIA GeForce RTX 2060",
        "0x1f08": "NVIDIA GeForce RTX 2060",
        "0x2203": "NVIDIA GeForce RTX 3090 Ti",
        "0x2204": "NVIDIA GeForce RTX 3090",
        "0x2208": "NVIDIA GeForce RTX 3080 Ti",
        "0x2206": "NVIDIA GeForce RTX 3080",
        "0x220a": "NVIDIA GeForce RTX 3080",
        "0x2216": "NVIDIA GeForce RTX 3080",
        "0x2207": "NVIDIA GeForce RTX 3070 Ti",
        "0x2482": "NVIDIA GeForce RTX 3070 Ti",
        "0x2484": "NVIDIA GeForce RTX 3070",
        "0x2488": "NVIDIA GeForce RTX 3070",
        "0x2486": "NVIDIA GeForce RTX 3060 Ti",
        "0x2489": "NVIDIA GeForce RTX 3060 Ti",
        "0x2487": "NVIDIA GeForce RTX 3060",
        "0x2503": "NVIDIA GeForce RTX 3060",
        "0x2504": "NVIDIA GeForce RTX 3060",
        "0x2507": "NVIDIA GeForce RTX 3050",
        "0x2684": "NVIDIA GeForce RTX 4090",
        "0x2685": "NVIDIA GeForce RTX 4090 D",
        "0x2702": "NVIDIA GeForce RTX 4080 Super",
        "0x2704": "NVIDIA GeForce RTX 4080",
        "0x2705": "NVIDIA GeForce RTX 4070 Ti Super",
        "0x2689": "NVIDIA GeForce RTX 4070 Ti Super",
        "0x2782": "NVIDIA GeForce RTX 4070 Ti",
        "0x2783": "NVIDIA GeForce RTX 4070 Super",
        "0x2786": "NVIDIA GeForce RTX 4070",
        "0x2709": "NVIDIA GeForce RTX 4070",
        "0x2803": "NVIDIA GeForce RTX 4060 Ti",
        "0x2805": "NVIDIA GeForce RTX 4060 Ti",
        "0x2882": "NVIDIA GeForce RTX 4060",
        "0x2901": "NVIDIA GeForce RTX 5090",
        "0x2902": "NVIDIA GeForce RTX 5080",
        "0x2903": "NVIDIA GeForce RTX 5070 Ti",
        "0x2904": "NVIDIA GeForce RTX 5070",
        "0x2905": "NVIDIA GeForce RTX 5060 Ti",
        "0x2906": "NVIDIA GeForce RTX 5060",
        "0x1001": "NVIDIA GeForce GTX TITAN Z",
        "0x1004": "NVIDIA GeForce GTX 780",
        "0x1007": "NVIDIA GeForce GTX 780",
        "0x1008": "NVIDIA GeForce GTX 780 Ti",
        "0x100a": "NVIDIA GeForce GTX 780 Ti",
        "0x1380": "NVIDIA GeForce GTX 750 Ti",
        "0x1381": "NVIDIA GeForce GTX 750",
        "0x13c0": "NVIDIA GeForce GTX 980",
        "0x13c2": "NVIDIA GeForce GTX 970",
        "0x1401": "NVIDIA GeForce GTX 960",
        "0x17c8": "NVIDIA GeForce GTX 980 Ti",
    },
    "AMD": {
        "0x731f": "AMD Radeon RX 5600 / 5600 XT / 5700 / 5700 XT (Navi 10)",
        "0x73df": "AMD Radeon RX 6700 XT / 6750 XT",
        "0x744c": "AMD Radeon RX 7900 XTX / 7900 XT",
        "0x66af": "AMD Radeon VII (Vega 20)",
        "0x1636": "AMD Radeon Vega / Gráficos Integrados (Renoir)",
        "0x1638": "AMD Radeon Vega / Gráficos Integrados (Cezanne)",
        "0x164e": "AMD Radeon 610M / Ryzen Integrada (Raphael)",
        "0x1681": "AMD Radeon 680M (Rembrandt)",
        "0x150e": "AMD Radeon 880M / 890M (Strix)",
        "0x1114": "AMD Radeon 840M / 860M (Krackan)",
        "0x7483": "AMD Radeon RX 7600 XT",
        "0x7550": "AMD Radeon RX 9070 XT",
        "0x7551": "AMD Radeon RX 9070",
    },
    "INTEL": {
        "0x56a0": "Intel Arc A770",
        "0x56a1": "Intel Arc A750",
        "0x56b0": "Intel Arc A770M",
        "0x56b1": "Intel Arc A730M",
        "0x7d40": "Intel Arc Graphics (Meteor Lake)",
        "0x64a0": "Intel Arc Graphics (Lunar Lake)",
        "0x56a2": "Intel Arc A580",
        "0x46a6": "Intel Iris Xe Graphics (Alder Lake-P GT2)",
        "0x46d1": "Intel UHD Graphics (Alder Lake-N)",
        "0x9a49": "Intel Iris Xe Graphics",
        "0x9a60": "Intel UHD Graphics (11th Gen)",
        "0x9a68": "Intel UHD Graphics (11th Gen)",
        "0x8a54": "Intel Iris Plus Graphics (Gen11)",
        "0x8a5a": "Intel Iris Plus Graphics (Gen11)",
        "0x8a5c": "Intel Iris Plus Graphics (Gen11)",
        "0x8a56": "Intel UHD Graphics (Gen11)",
        "0x8a58": "Intel UHD Graphics (Gen11)",
        "0x8a57": "Intel HD Graphics (Gen11)",
        "0x8a59": "Intel HD Graphics (Gen11)",
    },
}

_PREV_CPU_STAT: tuple[int, int] | None = None
_PREV_NET_COUNTERS: dict[str, tuple[float, int, int, int, int]] = {}


def _read_sys_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def _parse_int(raw: str) -> int | None:
    s = raw.strip()
    if not s:
        return None
    if re.fullmatch(r"[+-]?\d+", s):
        return int(s)
    return None


def _run_quick_cmd(cmd: list[str], timeout: float = 2.0) -> str:
    if not cmd or not shutil.which(cmd[0]):
        return ""
    try:
        res = subprocess.run(cmd, text=True, capture_output=True, timeout=timeout)
        return res.stdout if res.returncode == 0 else ""
    except (subprocess.TimeoutExpired, OSError):
        return ""


def _detect_cpu_vendor(vendor_id: str, model: str, arch: str) -> str:
    low_v = vendor_id.lower()
    low_m = model.lower()
    if "authenticamd" in low_v or "amd" in low_m or "ryzen" in low_m or "epyc" in low_m or "athlon" in low_m:
        return "amd"
    if "genuineintel" in low_v or "intel" in low_m or "xeon" in low_m or "celeron" in low_m or "pentium" in low_m:
        return "intel"
    if arch.lower().startswith(("aarch64", "arm")):
        return "arm"
    return "unknown"


def _collect_cpu_usage_percent() -> float:
    global _PREV_CPU_STAT
    stat_txt = _read_sys_text(Path("/proc/stat"))
    cpu_line = next((ln for ln in stat_txt.splitlines() if ln.startswith("cpu ")), "")
    if not cpu_line:
        return 0.0
    vals = [int(x) for x in cpu_line.split()[1:] if x.isdigit()]
    if len(vals) < 4:
        return 0.0
    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
    total = sum(vals)
    prev = _PREV_CPU_STAT
    _PREV_CPU_STAT = (total, idle)
    if not prev or total <= prev[0]:
        return 0.0
    delta_total = total - prev[0]
    delta_idle = max(0, idle - prev[1])
    pct = ((delta_total - delta_idle) / delta_total) * 100.0
    return round(max(0.0, min(100.0, pct)), 1)


def _collect_cpu_clocks_and_governor(cpuinfo_mhz: list[float]) -> tuple[float | None, float | None, float | None, str]:
    freqs_mhz: list[float] = []
    for p in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq")):
        val = _parse_int(_read_sys_text(p))
        if val is not None and val > 0:
            freqs_mhz.append(round(val / 1000.0, 1))

    if not freqs_mhz:
        for p in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/cpuinfo_cur_freq")):
            val = _parse_int(_read_sys_text(p))
            if val is not None and val > 0:
                freqs_mhz.append(round(val / 1000.0, 1))

    if not freqs_mhz and cpuinfo_mhz:
        freqs_mhz = [round(x, 1) for x in cpuinfo_mhz if x > 0]

    governors = {
        _read_sys_text(p)
        for p in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_governor")
        if _read_sys_text(p)
    }
    gov_str = ", ".join(sorted(governors)) if governors else "N/D"

    if not freqs_mhz:
        return None, None, None, gov_str

    avg_mhz = round(sum(freqs_mhz) / len(freqs_mhz), 1)
    min_mhz = round(min(freqs_mhz), 1)
    max_mhz = round(max(freqs_mhz), 1)
    return avg_mhz, min_mhz, max_mhz, gov_str


def _collect_cpu_sensors_and_tdp() -> tuple[list[tuple[str, float]], list[tuple[str, float]], list[tuple[str, float]], list[str]]:
    temps: list[tuple[str, float]] = []
    tdp_list: list[tuple[str, float]] = []
    voltages: list[tuple[str, float]] = []
    notes: list[str] = []

    for cap in sorted(Path("/sys/class/powercap").glob("intel-rapl:*")):
        if ":" in cap.name.split("intel-rapl:", 1)[1]:
            continue
        cap_name = _read_sys_text(cap / "name") or cap.name
        for idx in ("0", "1"):
            uw = _parse_int(_read_sys_text(cap / f"constraint_{idx}_power_limit_uw"))
            if uw is not None and uw > 0:
                w_val = round(uw / 1_000_000.0, 1)
                tdp_list.append((f"{cap_name} (PL{int(idx) + 1})", w_val))

    cpu_chip_tokens = ("coretemp", "k10temp", "zenpower", "cpu", "nct", "it87", "w83", "jc42")
    for hw in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
        chip = (_read_sys_text(hw / "name") or hw.name).strip()
        chip_low = chip.lower()
        is_cpu = any(tok in chip_low for tok in cpu_chip_tokens)

        for t_path in sorted(hw.glob("temp*_input")):
            m = re.search(r"temp(\d+)_input$", t_path.name)
            if not m:
                continue
            t_idx = m.group(1)
            label = _read_sys_text(hw / f"temp{t_idx}_label") or f"{chip} temp{t_idx}"
            raw_mc = _parse_int(_read_sys_text(t_path))
            if raw_mc is not None:
                val_c = round(raw_mc / 1000.0, 1)
                if -20.0 <= val_c <= 135.0 and (is_cpu or any(k in label.lower() for k in ("cpu", "tctl", "tdie", "package", "core"))):
                    temps.append((label, val_c))

        if is_cpu:
            for p_cap in sorted(hw.glob("power*_cap")):
                m = re.search(r"power(\d+)_cap$", p_cap.name)
                p_idx = m.group(1) if m else ""
                label = _read_sys_text(hw / f"power{p_idx}_label") or f"{chip} cap{p_idx}"
                raw_uw = _parse_int(_read_sys_text(p_cap))
                if raw_uw is not None and raw_uw > 0:
                    tdp_list.append((label, round(raw_uw / 1_000_000.0, 1)))

            for v_path in sorted(hw.glob("in*_input")):
                m = re.search(r"in(\d+)_input$", v_path.name)
                if not m:
                    continue
                v_idx = m.group(1)
                label = _read_sys_text(hw / f"in{v_idx}_label") or f"{chip} in{v_idx}"
                raw_mv = _parse_int(_read_sys_text(v_path))
                if raw_mv is not None and raw_mv > 0:
                    val_v = round(raw_mv / 1000.0, 3)
                    if 0.2 <= val_v <= 5.5:
                        voltages.append((label, val_v))

    sensors_out = _run_quick_cmd(["sensors"], timeout=2.5)
    if sensors_out:
        for line in sensors_out.splitlines():
            clean = line.strip()
            if not clean or ":" not in clean:
                continue
            label_part, rest = clean.split(":", 1)
            label_clean = label_part.strip()
            low_lbl = label_clean.lower()

            if not any(k in low_lbl for k in ("vcore", "svi2", "vddcr", "vid", "cpu", "package", "tctl", "tdie", "ppt", "tdp")):
                continue

            m_v = re.search(r"([+-]?\d+\.\d+)\s*V\b", rest)
            if m_v and any(k in low_lbl for k in ("vcore", "svi2", "vddcr", "vid", "cpu")):
                val_v = round(float(m_v.group(1)), 3)
                if 0.2 <= val_v <= 5.5 and all(existing_lbl != label_clean for existing_lbl, _ in voltages):
                    voltages.append((label_clean, val_v))

            m_w = re.search(r"(\d+(?:\.\d+)?)\s*W\b", rest)
            if m_w and any(k in low_lbl for k in ("ppt", "tdp", "power", "package")):
                val_w = round(float(m_w.group(1)), 1)
                if 1.0 <= val_w <= 1000.0 and all(existing_lbl != label_clean for existing_lbl, _ in tdp_list):
                    tdp_list.append((label_clean, val_w))

            m_c = re.search(r"([+-]?\d+(?:\.\d+)?)\s*°C", rest)
            if m_c and any(k in low_lbl for k in ("core", "tctl", "tdie", "package", "cpu")):
                val_c = round(float(m_c.group(1)), 1)
                if -20.0 <= val_c <= 135.0 and all(existing_lbl != label_clean for existing_lbl, _ in temps):
                    temps.append((label_clean, val_c))

    if not tdp_list:
        notes.append("TDP nominal/limite não exposto em powercap/hwmon nesta CPU ou kernel.")
    if not voltages:
        notes.append("Tensões da CPU não expostas em hwmon/sensors (comum em alguns kernels/BIOS).")

    return temps[:6], tdp_list[:4], voltages[:6], notes


def collect_cpu_monitor_snapshot() -> CpuMonitorSnapshot:
    """Coleta informações técnicas, fabricante, flags AVX, uso, clock, temperatura, TDP e tensões da CPU."""
    cpuinfo_txt = _read_sys_text(Path("/proc/cpuinfo"))
    vendor_id = ""
    model = "CPU Desconhecida"
    cache_size = "N/D"
    flags: set[str] = set()
    logical_cpus = 0
    core_pairs: set[tuple[str, str]] = set()
    current_phys_id = "0"
    cpuinfo_mhz: list[float] = []

    for line in cpuinfo_txt.splitlines():
        if not line.strip():
            continue
        if line.startswith("processor"):
            logical_cpus += 1
        elif line.startswith("vendor_id") and not vendor_id:
            vendor_id = line.split(":", 1)[1].strip()
        elif line.startswith("physical id"):
            current_phys_id = line.split(":", 1)[1].strip()
        elif line.startswith("core id"):
            core_pairs.add((current_phys_id, line.split(":", 1)[1].strip()))
        elif line.startswith("model name") and model == "CPU Desconhecida":
            model = re.sub(r"\s+", " ", line.split(":", 1)[1].strip())
        elif line.startswith("cache size") and cache_size == "N/D":
            cache_size = line.split(":", 1)[1].strip()
        elif line.startswith("cpu MHz"):
            try:
                mhz_val = float(line.split(":", 1)[1].strip())
                if mhz_val > 0:
                    cpuinfo_mhz.append(mhz_val)
            except ValueError:
                pass
        elif line.startswith("flags") and not flags:
            flags = set(line.split(":", 1)[1].strip().split())

    arch = os.uname().machine if hasattr(os, "uname") else "x86_64"
    vendor = _detect_cpu_vendor(vendor_id, model, arch)
    physical_cores = len(core_pairs) if core_pairs else (logical_cpus if logical_cpus > 0 else None)

    cache_parts: list[str] = []
    for idx_dir in sorted(Path("/sys/devices/system/cpu/cpu0/cache").glob("index*")) if Path("/sys/devices/system/cpu/cpu0/cache").exists() else []:
        c_type = _read_sys_text(idx_dir / "type")
        c_lvl = _read_sys_text(idx_dir / "level")
        c_sz = _read_sys_text(idx_dir / "size")
        if c_sz and c_lvl:
            label = f"L{c_lvl} {c_type}".strip()
            cache_parts.append(f"{label}: {c_sz}")
    cache_summary = " • ".join(cache_parts[:4]) if cache_parts else cache_size

    avx_checks = [
        ("AVX", "avx"),
        ("AVX2", "avx2"),
        ("AVX-512 (F)", "avx512f"),
        ("AVX-512 (BW)", "avx512bw"),
        ("AVX-512 (DQ)", "avx512dq"),
        ("AVX-512 (VL)", "avx512vl"),
        ("AVX-VNNI", "avx_vnni"),
        ("FMA3", "fma"),
    ]
    avx_active = [label for label, flag in avx_checks if flag in flags]

    feature_checks = [
        ("AES-NI", "aes"),
        ("SHA", "sha_ni"),
        ("SSE4.2", "sse4_2"),
        ("RDRAND", "rdrand"),
        ("VT-x", "vmx"),
        ("AMD-V", "svm"),
    ]
    features_active = [label for label, flag in feature_checks if flag in flags]

    mitigations: list[str] = []
    vuln_dir = Path("/sys/devices/system/cpu/vulnerabilities")
    if vuln_dir.exists():
        for v_file in sorted(vuln_dir.iterdir()):
            status_txt = _read_sys_text(v_file)
            if status_txt and not status_txt.startswith(("Not affected", "Vulnerable")):
                short_status = status_txt.split("(", 1)[0].strip()
                mitigations.append(f"{v_file.name}: {short_status}")

    usage_pct = _collect_cpu_usage_percent()
    avg_mhz, min_mhz, max_mhz, governor = _collect_cpu_clocks_and_governor(cpuinfo_mhz)
    temps_c, tdp_w, volts_v, notes = _collect_cpu_sensors_and_tdp()

    return CpuMonitorSnapshot(
        vendor=vendor,
        model=model,
        architecture=arch,
        physical_cores=physical_cores,
        logical_cpus=logical_cpus,
        cache_summary=cache_summary,
        usage_percent=usage_pct,
        current_clock_avg_mhz=avg_mhz,
        current_clock_min_mhz=min_mhz,
        current_clock_max_mhz=max_mhz,
        governor=governor,
        avx_active=avx_active,
        cpu_features_active=features_active,
        temperatures_c=temps_c,
        tdp_watts=tdp_w,
        voltages_v=volts_v,
        active_mitigations=mitigations,
        notes=notes,
    )


def _collect_iface_ips(iface: str) -> tuple[list[str], list[str]]:
    ipv4: list[str] = []
    ipv6: list[str] = []
    out4 = _run_quick_cmd(["ip", "-4", "-o", "addr", "show", "dev", iface], timeout=1.5)
    for line in out4.splitlines():
        m = re.search(r"\binet\s+([^\s]+)", line)
        if m:
            ipv4.append(m.group(1))

    out6 = _run_quick_cmd(["ip", "-6", "-o", "addr", "show", "dev", iface], timeout=1.5)
    for line in out6.splitlines():
        m = re.search(r"\binet6\s+([^\s]+)", line)
        if m:
            ipv6.append(m.group(1))

    return ipv4, ipv6


def _collect_iface_sensors(iface_dir: Path, iface: str) -> tuple[float | None, float | None]:
    temp_c: float | None = None
    volt_v: float | None = None

    for t_file in sorted((iface_dir / "device" / "hwmon").glob("hwmon*/temp*_input")) if (iface_dir / "device" / "hwmon").exists() else []:
        raw_mc = _parse_int(_read_sys_text(t_file))
        if raw_mc is not None:
            temp_c = round(raw_mc / 1000.0, 1)
            break

    for v_file in sorted((iface_dir / "device" / "hwmon").glob("hwmon*/in*_input")) if (iface_dir / "device" / "hwmon").exists() else []:
        raw_mv = _parse_int(_read_sys_text(v_file))
        if raw_mv is not None and raw_mv > 0:
            volt_v = round(raw_mv / 1000.0, 3)
            break

    if temp_c is None or volt_v is None:
        ethtool_m = _run_quick_cmd(["ethtool", "-m", iface], timeout=1.5)
        for line in ethtool_m.splitlines():
            if temp_c is None and "module temperature" in line.lower():
                m_t = re.search(r"([+-]?\d+(?:\.\d+)?)\s*degrees\s*C", line, re.IGNORECASE)
                if m_t:
                    temp_c = round(float(m_t.group(1)), 1)
            if volt_v is None and "module voltage" in line.lower():
                m_v = re.search(r"(\d+(?:\.\d+)?)\s*V\b", line)
                if m_v:
                    volt_v = round(float(m_v.group(1)), 3)

    return temp_c, volt_v


def collect_network_interfaces_snapshot(include_loopback: bool = False) -> list[NetworkInterfaceSnapshot]:
    """Coleta informações, endereços, velocidade, uso de banda e sensores das placas de rede."""
    global _PREV_NET_COUNTERS
    now = time.monotonic()
    snapshots: list[NetworkInterfaceSnapshot] = []

    net_root = Path("/sys/class/net")
    if not net_root.exists():
        return snapshots

    for iface_dir in sorted(net_root.iterdir()):
        if not iface_dir.is_dir():
            continue
        iface = iface_dir.name
        if iface == "lo" and not include_loopback:
            continue

        if (iface_dir / "wireless").exists() or (iface_dir / "phy80211").exists():
            kind = "Wi-Fi"
        elif iface == "lo":
            kind = "Loopback"
        elif (iface_dir / "device").exists():
            kind = "Ethernet / PCIe"
        else:
            kind = "Virtual / Interface"

        state = _read_sys_text(iface_dir / "operstate") or "unknown"
        mac = _read_sys_text(iface_dir / "address") or "N/D"
        mtu = _parse_int(_read_sys_text(iface_dir / "mtu"))

        driver = "N/D"
        drv_link = iface_dir / "device" / "driver"
        if drv_link.exists():
            driver = drv_link.resolve().name

        speed_val = _parse_int(_read_sys_text(iface_dir / "speed"))
        speed_mbps = speed_val if (speed_val is not None and speed_val > 0) else None
        duplex = _read_sys_text(iface_dir / "duplex")

        rx_bytes = _parse_int(_read_sys_text(iface_dir / "statistics" / "rx_bytes")) or 0
        tx_bytes = _parse_int(_read_sys_text(iface_dir / "statistics" / "tx_bytes")) or 0
        rx_pkts = _parse_int(_read_sys_text(iface_dir / "statistics" / "rx_packets")) or 0
        tx_pkts = _parse_int(_read_sys_text(iface_dir / "statistics" / "tx_packets")) or 0

        rx_mbs = 0.0
        tx_mbs = 0.0
        rx_pps = 0.0
        tx_pps = 0.0

        prev = _PREV_NET_COUNTERS.get(iface)
        if prev is not None:
            prev_ts, prev_rx_b, prev_tx_b, prev_rx_p, prev_tx_p = prev
            dt = max(0.05, now - prev_ts)
            if rx_bytes >= prev_rx_b:
                rx_mbs = round(((rx_bytes - prev_rx_b) / dt) / (1024 * 1024), 2)
            if tx_bytes >= prev_tx_b:
                tx_mbs = round(((tx_bytes - prev_tx_b) / dt) / (1024 * 1024), 2)
            if rx_pkts >= prev_rx_p:
                rx_pps = round((rx_pkts - prev_rx_p) / dt, 0)
            if tx_pkts >= prev_tx_p:
                tx_pps = round((tx_pkts - prev_tx_p) / dt, 0)

        _PREV_NET_COUNTERS[iface] = (now, rx_bytes, tx_bytes, rx_pkts, tx_pkts)

        ipv4, ipv6 = _collect_iface_ips(iface)
        temp_c, volt_v = _collect_iface_sensors(iface_dir, iface)

        snapshots.append(
            NetworkInterfaceSnapshot(
                iface=iface,
                kind=kind,
                state=state,
                driver=driver,
                mac=mac,
                ipv4=ipv4,
                ipv6=ipv6,
                link_speed_mbps=speed_mbps,
                duplex=duplex,
                mtu=mtu,
                rx_mbs=rx_mbs,
                tx_mbs=tx_mbs,
                rx_mbps=round(rx_mbs * 8.0, 1),
                tx_mbps=round(tx_mbs * 8.0, 1),
                rx_pps=rx_pps,
                tx_pps=tx_pps,
                temperature_c=temp_c,
                voltage_v=volt_v,
            )
        )

    return snapshots


def _which_any(bins: list[str]) -> str:
    for b in bins:
        if b.startswith("/"):
            if Path(b).exists():
                return b
        else:
            w = shutil.which(b)
            if w:
                return w
    return ""


def _check_flatpak(app_id: str) -> bool:
    if not app_id or not shutil.which("flatpak"):
        return False
    return subprocess.run(["flatpak", "info", app_id], capture_output=True).returncode == 0


def _check_snap(snap_name: str) -> bool:
    if not snap_name or not shutil.which("snap"):
        return False
    return subprocess.run(["snap", "list", snap_name], capture_output=True).returncode == 0


def lookup_gpu_model_name(vendor: str, device_hex: str) -> str:
    """Resolve o modelo da GPU pela tabela de Device IDs e, se existir, por /usr/share/misc/pci.ids."""
    dev_norm = device_hex.strip().lower()
    if dev_norm and not dev_norm.startswith("0x"):
        dev_norm = f"0x{dev_norm}"

    known = GPU_DEVICE_MODELS.get(vendor, {}).get(dev_norm)
    if known:
        return known

    raw_id = dev_norm.removeprefix("0x")
    pci_ids = Path("/usr/share/misc/pci.ids")
    if len(raw_id) == 4 and pci_ids.exists():
        vendor_prefix_map = {"NVIDIA": "10de", "AMD": "1002", "INTEL": "8086"}
        v_id = vendor_prefix_map.get(vendor)
        in_vendor = False
        for line in pci_ids.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line or line.startswith("#"):
                continue
            if not line.startswith(("\t", " ")):
                in_vendor = bool(v_id and line.lower().startswith(v_id))
            elif in_vendor and line.startswith("\t") and not line.startswith("\t\t"):
                parts = line.strip().split(maxsplit=1)
                if len(parts) == 2 and parts[0].lower() == raw_id:
                    return parts[1].strip()

    return ""


_GPU_PKG_PATTERNS: dict[str, str] = {
    "NVIDIA": r"(nvidia-(driver|utils|dkms|kernel|compute|settings|cuda|open)|libnvidia-|xserver-xorg-video-nvidia|"
              r"nvidia-cuda-toolkit|akmod-nvidia|xorg-x11-drv-nvidia|cuda-(toolkit|runtime|drivers))",
    "AMD": r"(libdrm-amdgpu|xserver-xorg-video-amdgpu|xorg-x11-drv-amdgpu|mesa-vulkan-drivers|mesa-va-drivers|"
           r"mesa-vdpau-drivers|rocm|libamdhip64|libhsa-runtime64|hipcc|libamd-comgr|vulkan-radeon)",
    "INTEL": r"(intel-opencl-icd|intel-level-zero-gpu|libze-intel-gpu|libze1|level-zero|intel-media-va-driver|"
             r"intel-compute-runtime|libigdgmm|libigc|intel-igc)",
}
_GPU_PKG_ANY = "|".join(p for p in _GPU_PKG_PATTERNS.values())


def detect_installed_gpu_driver_packages(vendor: str | None = None) -> dict[str, list[str]]:
    """Avalia pacotes de driver/runtime de GPU instalados via DEB (dpkg-query) e RPM (rpm)."""
    result: dict[str, list[str]] = {"deb": [], "rpm": []}
    pattern = re.compile(_GPU_PKG_PATTERNS.get(vendor.upper(), _GPU_PKG_ANY) if vendor else _GPU_PKG_ANY, re.IGNORECASE)

    def wanted(pkg_name: str) -> bool:
        low = pkg_name.lower()
        return bool(pattern.match(low)) and "firmware" not in low

    if shutil.which("dpkg-query"):
        res = subprocess.run(
            ["dpkg-query", "-W", "-f=${Package}\t${Version}\t${db:Status-Abbrev}\n"],
            text=True,
            capture_output=True,
            timeout=8,
        )
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                parts = line.split("\t")
                if len(parts) >= 3 and parts[2].strip().startswith("ii") and wanted(parts[0]):
                    result["deb"].append(f"{parts[0]} {parts[1]}")

    if shutil.which("rpm"):
        res = subprocess.run(["rpm", "-qa", "--qf", "%{NAME} %{VERSION}-%{RELEASE}\n"], text=True, capture_output=True, timeout=8)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                if wanted(line.split(" ", 1)[0]):
                    result["rpm"].append(line)

    return result


def _format_pkg_summary(vendor: str) -> str:
    pkgs = detect_installed_gpu_driver_packages(vendor)
    parts: list[str] = []
    if pkgs["deb"]:
        parts.append(f"DEB ({len(pkgs['deb'])}): {', '.join(pkgs['deb'][:3])}")
    if pkgs["rpm"]:
        parts.append(f"RPM ({len(pkgs['rpm'])}): {', '.join(pkgs['rpm'][:3])}")
    return " | ".join(parts)


def get_mounted_disks() -> list[MountedDiskInfo]:
    """Lê todos os discos e partições físicas montadas com espaço total, usado e livre."""
    disks: list[MountedDiskInfo] = []
    if not shutil.which("df"):
        return disks

    res = subprocess.run(
        ["df", "-B1", "-T", "-x", "tmpfs", "-x", "devtmpfs", "-x", "squashfs", "-x", "overlay", "-x", "efivarfs"],
        text=True,
        capture_output=True,
    )
    if res.returncode != 0:
        return disks

    seen_mounts: set[str] = set()
    for line in res.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 7:
            continue
        dev, fstype, total_b, used_b, avail_b, _pct, mp = (
            parts[0], parts[1], parts[2], parts[3], parts[4], parts[5], " ".join(parts[6:])
        )
        if mp in seen_mounts or mp.startswith(("/snap/", "/run/user/")):
            continue
        seen_mounts.add(mp)
        try:
            tot = int(total_b)
            usd = int(used_b)
            avl = int(avail_b)
            if tot <= 0:
                continue
            gb = 1024 ** 3
            disks.append(
                MountedDiskInfo(
                    device=dev,
                    mountpoint=mp,
                    fstype=fstype,
                    total_gb=round(tot / gb, 2),
                    used_gb=round(usd / gb, 2),
                    free_gb=round(avl / gb, 2),
                    used_percent=round((usd / tot) * 100.0, 1),
                )
            )
        except ValueError:
            continue
    return disks


def get_journal_disk_usage() -> str:
    if not shutil.which("journalctl"):
        return "journalctl não disponível"
    cmd = ["journalctl", "--disk-usage"]
    if shutil.which("ionice"):
        cmd = ["ionice", "-c", "3", *cmd]
    if shutil.which("nice"):
        cmd = ["nice", "-n", "19", *cmd]
    try:
        res = subprocess.run(cmd, text=True, capture_output=True, timeout=2.5)
        out = res.stdout.strip()
        if "take up" in out:
            return out.split("take up", 1)[1].strip().rstrip(".")
        return out or "0B"
    except subprocess.TimeoutExpired:
        return "Calculando em segundo plano..."


def scan_pci_vga_lines(privileged: bool = False) -> list[str]:
    """Retorna linhas PCI de vídeo (VGA / 3D / Display) via lspci e /sys/bus/pci/devices."""
    lines: list[str] = []
    lspci_bin = _which_any(["lspci", "/usr/bin/lspci", "/usr/sbin/lspci", "/sbin/lspci"])
    if lspci_bin:
        cmd = ["pkexec", lspci_bin, "-nnk"] if privileged else [lspci_bin, "-nnk"]
        try:
            res = subprocess.run(cmd, text=True, capture_output=True, timeout=10)
            current_block: list[str] = []
            keep = False
            for raw in res.stdout.splitlines():
                if raw and not raw[0].isspace():
                    if current_block and keep:
                        lines.extend(current_block)
                    current_block = [raw]
                    low = raw.lower()
                    keep = any(k in low for k in ("vga", "3d controller", "display controller"))
                elif current_block:
                    current_block.append(raw.strip())
            if current_block and keep:
                lines.extend(current_block)
        except Exception as exc:
            lines.append(f"[erro lspci] {exc}")

    for dev_dir in sorted(Path("/sys/bus/pci/devices").glob("*")):
        cls_path = dev_dir / "class"
        if not cls_path.exists():
            continue
        cls_hex = cls_path.read_text(encoding="utf-8").strip().lower()
        if cls_hex.startswith(("0x0300", "0x0302", "0x0380")):
            vendor = (dev_dir / "vendor").read_text(encoding="utf-8").strip().lower() if (dev_dir / "vendor").exists() else "?"
            device = (dev_dir / "device").read_text(encoding="utf-8").strip().lower() if (dev_dir / "device").exists() else "?"
            drv_link = dev_dir / "driver"
            drv = drv_link.resolve().name if drv_link.is_symlink() else "sem driver"
            v_name = PCI_VENDOR_MAP.get(vendor, vendor)
            lines.append(f"[sysfs {dev_dir.name}] class={cls_hex} vendor={v_name} ({vendor}) device={device} driver={drv}")

    return lines


def _nvidia_smi_status() -> str:
    if not shutil.which("nvidia-smi"):
        return ""
    smi = subprocess.run(
        ["nvidia-smi", "--query-gpu=driver_version,memory.total,memory.used,temperature.gpu", "--format=csv,noheader"],
        text=True,
        capture_output=True,
        timeout=5,
    )
    if smi.returncode == 0 and smi.stdout.strip():
        return f"Driver Proprietário {smi.stdout.strip()}"
    return ""


def detect_gpus() -> list[GpuDeviceInfo]:
    """Detecta GPUs NVIDIA, AMD e Intel, identifica o modelo e checa pacotes DEB/RPM."""
    gpus: list[GpuDeviceInfo] = []
    lspci_bin = _which_any(["lspci", "/usr/bin/lspci", "/usr/sbin/lspci", "/sbin/lspci"])

    if lspci_bin:
        res = subprocess.run([lspci_bin, "-nnk"], text=True, capture_output=True, timeout=10)
        blocks = res.stdout.split("\n\n")
        for blk in blocks:
            lines = blk.splitlines()
            if not lines:
                continue
            header = lines[0]
            low = header.lower()
            if not any(k in low for k in ("vga", "3d controller", "display controller")):
                continue

            vendor = "UNKNOWN"
            if "nvidia" in low or "[10de:" in low:
                vendor = "NVIDIA"
            elif "amd" in low or "ati" in low or "radeon" in low or "[1002:" in low or "[1022:" in low:
                vendor = "AMD"
            elif "intel" in low or "[8086:" in low:
                vendor = "INTEL"

            driver = "Não carregado"
            for l in lines[1:]:
                s = l.strip()
                if s.startswith("Kernel driver in use:"):
                    driver = s.split(":", 1)[1].strip()
                    break

            desc = header.split(": ", 1)[1] if ": " in header else header
            extra = f"Driver Kernel: {driver}"
            if vendor == "NVIDIA":
                smi_info = _nvidia_smi_status()
                if smi_info:
                    extra = smi_info

            pkg_summary = _format_pkg_summary(vendor)
            if pkg_summary:
                extra = f"{extra} | {pkg_summary}"

            gpus.append(GpuDeviceInfo(vendor=vendor, name=desc, driver=driver, vram_or_status=extra))

    if not gpus:
        for dev_dir in sorted(Path("/sys/bus/pci/devices").glob("*")):
            cls_path = dev_dir / "class"
            if not cls_path.exists():
                continue
            cls_hex = cls_path.read_text(encoding="utf-8").strip().lower()
            if not cls_hex.startswith(("0x0300", "0x0302", "0x0380")):
                continue

            vendor_hex = (dev_dir / "vendor").read_text(encoding="utf-8").strip().lower() if (dev_dir / "vendor").exists() else ""
            device_hex = (dev_dir / "device").read_text(encoding="utf-8").strip().lower() if (dev_dir / "device").exists() else ""
            vendor = PCI_VENDOR_MAP.get(vendor_hex, "UNKNOWN")
            drv_link = dev_dir / "driver"
            driver = drv_link.resolve().name if drv_link.is_symlink() else "Não carregado"

            model_name = lookup_gpu_model_name(vendor, device_hex)
            desc = (
                f"{model_name} [{dev_dir.name} • {vendor_hex}:{device_hex}]"
                if model_name
                else f"Controladora de Vídeo PCI {dev_dir.name} [{vendor_hex}:{device_hex}]"
            )
            extra = f"Driver Kernel: {driver} (classe {cls_hex})"
            if vendor == "NVIDIA":
                smi_info = _nvidia_smi_status()
                if smi_info:
                    extra = smi_info

            pkg_summary = _format_pkg_summary(vendor)
            if pkg_summary:
                extra = f"{extra} | {pkg_summary}"

            gpus.append(GpuDeviceInfo(vendor=vendor, name=desc, driver=driver, vram_or_status=extra))

    if not gpus:
        gpus.append(GpuDeviceInfo(vendor="UNKNOWN", name="GPU Genérica / Integrada", driver="auto", vram_or_status="Sem detalhes PCI"))
    return gpus


def scan_monitor_tools() -> list[SystemToolStatus]:
    """Avalia ferramentas KDE & GNOME de disco/partição e GNOME Resources."""
    return [
        SystemToolStatus(
            id="gnome_resources",
            name="GNOME Resources (Monitor Moderno de CPU, RAM, GPU, Discos e Apps)",
            description="Monitor completo estilo Gerenciador de Tarefas para Linux (mostra GPU, discos, rede e processos).",
            installed_native=bool(_which_any(["resources", "gnome-resources"])),
            installed_flatpak=_check_flatpak("net.nokyan.Resources"),
            flatpak_id="net.nokyan.Resources",
            launch_cmd="resources" if shutil.which("resources") else ("flatpak run net.nokyan.Resources" if _check_flatpak("net.nokyan.Resources") else ""),
        ),
        SystemToolStatus(
            id="gnome_disks",
            name="GNOME Disks (Discos e SMART)",
            description="Ferramenta GNOME para avaliar saúde SMART, partições, pontos de montagem e espaço livre.",
            installed_native=bool(shutil.which("gnome-disks")),
            installed_flatpak=False,
            launch_cmd="gnome-disks" if shutil.which("gnome-disks") else "",
        ),
        SystemToolStatus(
            id="kde_partitionmanager",
            name="KDE Partition Manager",
            description="Gerenciador de discos e partições do ecossistema KDE Plasma.",
            installed_native=bool(shutil.which("partitionmanager")),
            installed_flatpak=False,
            launch_cmd="partitionmanager" if shutil.which("partitionmanager") else "",
        ),
        SystemToolStatus(
            id="baobab",
            name="Analisador de Uso de Disco GNOME (Baobab)",
            description="Mapeia visualmente quais pastas e arquivos estão ocupando espaço nos discos.",
            installed_native=bool(shutil.which("baobab")),
            installed_flatpak=_check_flatpak("org.gnome.baobab"),
            flatpak_id="org.gnome.baobab",
            launch_cmd="baobab" if shutil.which("baobab") else ("flatpak run org.gnome.baobab" if _check_flatpak("org.gnome.baobab") else ""),
        ),
        SystemToolStatus(
            id="filelight",
            name="KDE Filelight (Mapa Radial de Espaço Livre)",
            description="Analisador visual interativo de espaço em disco do KDE.",
            installed_native=bool(shutil.which("filelight")),
            installed_flatpak=_check_flatpak("org.kde.filelight"),
            flatpak_id="org.kde.filelight",
            launch_cmd="filelight" if shutil.which("filelight") else ("flatpak run org.kde.filelight" if _check_flatpak("org.kde.filelight") else ""),
        ),
    ]


def detect_distro_family() -> str:
    """Identifica Ubuntu/Debian, Fedora/RedHat, openSUSE/SUSE ou CachyOS/Arch."""
    os_rel = Path("/etc/os-release")
    txt = os_rel.read_text(encoding="utf-8", errors="ignore").lower() if os_rel.exists() else ""
    if "cachyos" in txt:
        return "cachyos"
    if "arch" in txt or shutil.which("pacman"):
        return "arch"
    if "suse" in txt or shutil.which("zypper"):
        return "suse"
    if "fedora" in txt or "rhel" in txt or "red hat" in txt or shutil.which("dnf"):
        return "fedora"
    if "ubuntu" in txt or "debian" in txt or shutil.which("apt-get"):
        return "ubuntu"
    return "unknown"


def rocm_override_status() -> tuple[bool, str]:
    """Verifica se HSA_OVERRIDE_GFX_VERSION está definido em /etc/environment ou no ambiente atual."""
    env_file = Path("/etc/environment")
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            clean = line.strip()
            if clean.startswith("HSA_OVERRIDE_GFX_VERSION="):
                val = clean.split("=", 1)[1].strip().strip("\"'")
                return True, val or "10.3.0"
    env_val = os.environ.get("HSA_OVERRIDE_GFX_VERSION", "").strip()
    if env_val:
        return True, env_val
    return False, "10.3.0"


def detect_rocm() -> tuple[bool, str]:
    """Detecta ROCm de várias formas (binários, /opt/rocm*, bibliotecas, pacotes) e testa se há GPU utilizável."""
    evidence: list[str] = []
    for b in ("rocminfo", "rocm-smi", "hipcc", "hipconfig"):
        if shutil.which(b):
            evidence.append(b)
    for d in sorted(_glob.glob("/opt/rocm*")):
        if Path(d).is_dir():
            evidence.append(d)
            for b in ("rocminfo", "rocm-smi"):
                if (Path(d) / "bin" / b).exists():
                    evidence.append(f"{d}/bin/{b}")

    if shutil.which("ldconfig"):
        res = subprocess.run(["ldconfig", "-p"], text=True, capture_output=True, timeout=6)
        for lib in ("libamdhip64", "libhsa-runtime64"):
            if lib in res.stdout:
                evidence.append(f"{lib}.so")

    rocm_pkgs = detect_installed_gpu_driver_packages("AMD")["deb"] + detect_installed_gpu_driver_packages("AMD")["rpm"]
    strong_pkgs = [p for p in rocm_pkgs if p.split(" ", 1)[0].lower().startswith(("rocm", "libamdhip64", "hipcc", "libhsa-runtime64"))]
    evidence += [f"pacote {p.split(' ', 1)[0]}" for p in strong_pkgs[:3]]

    if not evidence:
        return False, "ROCm não instalado (instale para acelerar Ollama, LM Studio e PyTorch em GPUs AMD)."

    info = "; ".join(dict.fromkeys(evidence[:4]))
    msg = f"ROCm/HIP detectado ({info})."

    rocminfo = shutil.which("rocminfo") or next(iter(_glob.glob("/opt/rocm*/bin/rocminfo")), "")
    if rocminfo:
        try:
            res = subprocess.run([rocminfo], text=True, capture_output=True, timeout=10)
            gfx = sorted({w for w in res.stdout.split() if w.startswith("gfx") and w[3:4].isdigit()})
            if gfx:
                msg += f" GPU reconhecida pelo ROCm: {', '.join(gfx)}."
            else:
                msg += " Atenção: o rocminfo não listou nenhuma GPU compatível (GPU sem suporte oficial ou permissões render/video pendentes)."
        except (subprocess.TimeoutExpired, OSError):
            msg += " (rocminfo não respondeu em 10s)."
    if not Path("/dev/kfd").exists():
        msg += " /dev/kfd ausente (driver amdgpu/KFD não carregado)."
    return True, msg


def amd_rocm_support_note(gpu_names: list[str]) -> str:
    """Alerta sobre GPUs AMD sem suporte oficial no ROCm (nesses casos Vulkan costuma ser o caminho certo)."""
    for name in gpu_names:
        low = name.lower()
        if re.search(r"navi 1[0-4]\b|\brx 5[0-9]{3}\b", low):
            return (
                "RDNA1 (gfx101x) não tem suporte oficial no ROCm; para LLMs use Vulkan (Mesa RADV, já incluso) "
                "no LM Studio/llama.cpp. ROCm aqui só com HSA_OVERRIDE_GFX_VERSION=10.3.0 e sem garantias."
            )
        if re.search(r"polaris|\brx [45][0-9]{2}\b", low):
            return "Polaris (RX 4xx/5xx) não é suportada pelo ROCm atual; prefira Vulkan para LLMs."
    return ""


def check_ai_drivers_status() -> dict[str, tuple[bool, str]]:
    """Avalia status de drivers/runtimes de IA para NVIDIA (CUDA), AMD (ROCm) e Intel."""
    nv_driver_ok = bool(shutil.which("nvidia-smi")) and subprocess.run(["nvidia-smi"], capture_output=True).returncode == 0
    cuda_ok = bool(shutil.which("nvcc")) or Path("/usr/local/cuda").exists() or nv_driver_ok
    nv_pkgs = _format_pkg_summary("NVIDIA")
    nv_msg = (
        "Driver Proprietário NVIDIA ativo (suporte CUDA/Vulkan pronto para LLMs)."
        if nv_driver_ok
        else "Driver proprietário NVIDIA / CUDA não ativo (usando Nouveau ou sem driver)."
    )
    if nv_pkgs:
        nv_msg = f"{nv_msg} [{nv_pkgs}]"

    rocm_ok, amd_msg = detect_rocm()
    amd_pkgs = _format_pkg_summary("AMD")
    if amd_pkgs:
        amd_msg = f"{amd_msg} [{amd_pkgs}]"

    intel_libs = _glob.glob("/usr/lib*/libze_intel_gpu.so*") + _glob.glob("/usr/lib/*/libze_intel_gpu.so*")
    intel_icd = _glob.glob("/etc/OpenCL/vendors/intel*.icd")
    intel_ok = bool(intel_libs or intel_icd)
    intel_pkgs = _format_pkg_summary("INTEL")
    intel_msg = (
        "Intel Compute Runtime / Level Zero (OneAPI) detectado."
        if intel_ok
        else "Intel Compute Runtime / OpenCL / Level Zero não detectado (necessário para aceleração Intel Arc/Iris)."
    )
    if intel_pkgs:
        intel_msg = f"{intel_msg} [{intel_pkgs}]"

    return {
        "NVIDIA": (nv_driver_ok and cuda_ok, nv_msg),
        "AMD": (rocm_ok, amd_msg),
        "INTEL": (intel_ok, intel_msg),
    }


def build_ai_apps_catalog() -> list[AiAppItem]:
    home = Path.home()
    return [
        AiAppItem(
            id="lm_studio",
            name="LM Studio + Bionic (Recomendado — Poderoso e Fácil)",
            badge="★ Destaque para Meta Llama, Qwen, Google Gemma & DeepSeek",
            description="Interface gráfica completa e intuitiva para baixar e rodar modelos Meta Llama, Qwen, Google Gemma, Mistral e DeepSeek com 1 clique, servidor API local e aceleração GPU.",
            info_url="https://lmstudio.ai/",
            installed_local=bool(_which_any(["lms", str(home / ".lmstudio/bin/lms"), str(home / ".local/bin/LM-Studio.AppImage")])),
            installed_flatpak=_check_flatpak("ai.lmstudio.lm-studio"),
            installed_snap=False,
            local_label="Instalar Local (Oficial)",
            flatpak_id="ai.lmstudio.lm-studio",
        ),
        AiAppItem(
            id="ollama",
            name="Ollama (Motor de LLMs Local + API OpenAI)",
            badge="CLI + Serviço em Segundo Plano (CUDA / ROCm / CPU)",
            description="Executa modelos Llama, Qwen, Gemma, Phi e DeepSeek localmente com gerenciamento automático de VRAM e API REST local (http://localhost:11434) para integrar com editores e interfaces web.",
            info_url="https://ollama.com/download/linux",
            installed_local=bool(shutil.which("ollama")),
            installed_flatpak=False,
            installed_snap=_check_snap("ollama"),
            local_label="Instalar Local (Script Oficial)",
            snap_name="ollama",
        ),
        AiAppItem(
            id="jan_ai",
            name="Jan.ai (Assistente Offline Open-Source)",
            badge="100% Local & Privado • GGUF + API Compatível OpenAI",
            description="Alternativa open-source ao ChatGPT rodando 100% offline no seu PC, com hub integrado de modelos (Llama, Qwen, Gemma) e aceleração CUDA/Vulkan.",
            info_url="https://jan.ai/download",
            installed_local=bool(_which_any(["jan", str(home / ".local/bin/Jan.AppImage")])),
            installed_flatpak=_check_flatpak("ai.jan.Jan"),
            installed_snap=False,
            local_label="Instalar Local (.deb / AppImage)",
            flatpak_id="ai.jan.Jan",
        ),
        AiAppItem(
            id="myna_ai",
            name="Myna (Canonical — Ditado por Voz Offline Local)",
            badge="Speech-to-Text Privado (Whisper, Parakeet & FunASR)",
            description="Transcrição de voz em tempo real rodando 100% localmente sem enviar áudio para a nuvem; pressione um atalho e fale em qualquer aplicativo.",
            info_url="https://github.com/canonical/myna",
            installed_local=bool(_which_any(["myna-config", "myna"])),
            installed_flatpak=False,
            installed_snap=_check_snap("myna"),
            local_label="Instalar Local (PPA Ubuntu)",
            snap_name="myna",
        ),
        AiAppItem(
            id="gpt4all",
            name="GPT4All (Nomic AI — Chat Local + LocalDocs RAG)",
            badge="Leitura de PDFs e Pastas Locais sem Internet",
            description="Permite conversar com modelos locais (Llama, Qwen, Gemma) indexando seus próprios documentos PDF, TXT e Markdown privados sem enviar nada à nuvem.",
            info_url="https://www.nomic.ai/gpt4all",
            installed_local=bool(_which_any([str(home / "gpt4all/bin/chat"), "gpt4all"])),
            installed_flatpak=_check_flatpak("io.gpt4all.gpt4all"),
            installed_snap=False,
            local_label="Instalar Local (Binário)",
            flatpak_id="io.gpt4all.gpt4all",
        ),
        AiAppItem(
            id="msty_ai",
            name="Msty Studio (Hub Local Multi-Modelos & RAG)",
            badge="Conecta Modelos Locais + Bases de Conhecimento",
            description="Interface desktop moderna com suporte a múltiplos modelos simultâneos, RAG em documentos locais e integração direta com Ollama.",
            info_url="https://docs.msty.app/how-to-guides/install-msty-on-linux",
            installed_local=bool(_which_any(["msty", "/opt/Msty/msty", str(home / ".local/bin/Msty.AppImage")])),
            installed_flatpak=False,
            installed_snap=False,
            local_label="Instalar Local (.deb / AppImage)",
        ),
        AiAppItem(
            id="open_webui",
            name="Open WebUI (Interface Web Completa para Ollama)",
            badge="Painel Estilo ChatGPT no Navegador Local",
            description="Interface web rica com histórico, busca web local, upload de documentos e múltiplos usuários conectada diretamente ao Ollama.",
            info_url="https://docs.openwebui.com/getting-started/",
            installed_local=bool(_which_any(["open-webui", str(home / ".local/bin/open-webui")])),
            installed_flatpak=False,
            installed_snap=False,
            local_label="Instalar Local (Python/pip)",
        ),
    ]

