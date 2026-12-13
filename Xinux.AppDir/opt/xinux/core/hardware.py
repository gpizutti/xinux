import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SystemProfile:
    cpu_cores: int
    ram_total_mb: int
    ram_total_gb: float
    supported_algorithms: list[str]
    zswap_enabled: bool
    recommended_algo: str
    recommended_swappiness: int
    recommended_zram_mb: int
    recommend_disk_swapfile: bool
    recommended_swapfile_mb: int
    disk_swapfile_active: bool
    disk_swapfile_size_mb: int
    reason: str


@dataclass
class ZramStats:
    active: bool
    current_algo: str
    disksize_mb: float
    orig_data_mb: float
    compr_data_mb: float
    mem_used_mb: float
    saved_mb: float
    compression_ratio: float


def get_ram_mb() -> int:
    with open("/proc/meminfo", "r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) // 1024
    return 0


def get_supported_zram_algorithms() -> list[str]:
    comp_file = Path("/sys/block/zram0/comp_algorithm")
    if comp_file.exists():
        return [a.strip("[]") for a in comp_file.read_text(encoding="utf-8").split()]
    return ["lzo-rle", "lzo", "lz4", "zstd"]


def is_zswap_enabled() -> bool:
    zswap_file = Path("/sys/module/zswap/parameters/enabled")
    if zswap_file.exists():
        return zswap_file.read_text(encoding="utf-8").strip().upper() in ("Y", "1")
    return False


def get_disk_swapfile_info() -> tuple[bool, int]:
    swap_path = Path("/swapfile_xinux")
    swaps_file = Path("/proc/swaps")

    in_proc_swaps = False
    if swaps_file.exists():
        in_proc_swaps = "/swapfile_xinux" in swaps_file.read_text(encoding="utf-8")

    if swap_path.exists():
        try:
            size_mb = swap_path.stat().st_size // (1024 * 1024)
            return True, size_mb
        except OSError:
            return in_proc_swaps, 0

    return in_proc_swaps, 0


def analyze_system() -> SystemProfile:
    cores = os.cpu_count() or 1
    ram_mb = get_ram_mb()
    ram_gb = round(ram_mb / 1024, 2)
    algos = get_supported_zram_algorithms()
    zswap = is_zswap_enabled()

    fast_algo = next((a for a in ("lzo-rle", "lzo", "lz4") if a in algos), "lzo")

    if cores <= 2:
        algo = fast_algo
        zram_mb = ram_mb
        reason = f"CPU com {cores} core(s): priorizando {algo.upper()} para evitar sobrecarga de CPU."
    elif ram_gb <= 16.5:
        algo = "zstd" if "zstd" in algos else fast_algo
        zram_mb = ram_mb
        reason = f"{cores} cores e {ram_gb} GB RAM: usando {algo.upper()} para máxima compactação."
    else:
        algo = fast_algo
        zram_mb = min(ram_mb // 2, 8192)
        reason = f"{ram_gb} GB RAM detectados: usando {algo.upper()} para baixa latência."

    if ram_gb <= 4.5:
        swappiness = 85
    elif ram_gb <= 8.5:
        swappiness = 95
    else:
        swappiness = 100

    # Recomenda Swapfile de apoio em disco SOMENTE para sistemas com menos de 8 GB reais (ex: 4 GB ou 6 GB)
    recommend_swapfile = ram_gb < 6.5
    swapfile_mb = 4096 if recommend_swapfile else 2048
    swap_exists, swap_current_mb = get_disk_swapfile_info()

    return SystemProfile(
        cpu_cores=cores,
        ram_total_mb=ram_mb,
        ram_total_gb=ram_gb,
        supported_algorithms=algos,
        zswap_enabled=zswap,
        recommended_algo=algo,
        recommended_swappiness=swappiness,
        recommended_zram_mb=zram_mb,
        recommend_disk_swapfile=recommend_swapfile,
        recommended_swapfile_mb=swapfile_mb,
        disk_swapfile_active=swap_exists,
        disk_swapfile_size_mb=swap_current_mb,
        reason=reason,
    )


def get_zram_stats() -> ZramStats:
    zram_dir = Path("/sys/block/zram0")
    mm_stat_file = zram_dir / "mm_stat"
    disksize_file = zram_dir / "disksize"
    algo_file = zram_dir / "comp_algorithm"

    if not mm_stat_file.exists() or not disksize_file.exists():
        return ZramStats(False, "N/A", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    try:
        disksize_bytes = int(disksize_file.read_text(encoding="utf-8").strip())
        if disksize_bytes == 0:
            return ZramStats(False, "Inativo", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

        current_algo = "desconhecido"
        if algo_file.exists():
            for token in algo_file.read_text(encoding="utf-8").split():
                if token.startswith("[") and token.endswith("]"):
                    current_algo = token.strip("[]").upper()
                    break

        parts = [int(x) for x in mm_stat_file.read_text(encoding="utf-8").split()]
        orig_bytes, compr_bytes, mem_used_bytes = parts[0], parts[1], parts[2]

        mib = 1024 * 1024
        disksize_mb = round(disksize_bytes / mib, 1)
        orig_mb = round(orig_bytes / mib, 1)
        compr_mb = round(compr_bytes / mib, 1)
        mem_used_mb = round(mem_used_bytes / mib, 1)
        saved_mb = round(max(0.0, orig_mb - mem_used_mb), 1)
        ratio = round(orig_bytes / mem_used_bytes, 2) if mem_used_bytes > 0 else 0.0

        return ZramStats(True, current_algo, disksize_mb, orig_mb, compr_mb, mem_used_mb, saved_mb, ratio)
    except (OSError, ValueError, IndexError):
        return ZramStats(False, "Erro", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)


ZRAM_ALGO_DESCRIPTIONS: dict[str, str] = {
    "zstd": "Alta taxa de compressão (economiza mais RAM) com excelente velocidade em CPUs modernas.",
    "lzo-rle": "Padrão rápido do kernel Linux; baixíssimo uso de CPU, ideal para 2 núcleos ou menos.",
    "lzo": "Algoritmo leve e estável, porém com menor economia de memória que o ZSTD.",
    "lz4": "Foco total em latência mínima; recomendado quando há bastante RAM (16 GB+).",
    "lz4hc": "Versão de maior compactação do LZ4; mantém leitura rápida com escrita um pouco mais pesada.",
    "deflate": "Algoritmo legado (GZIP); mais lento que ZSTD/LZ4, não recomendado para uso diário.",
    "842": "Algoritmo voltado a hardware específico (IBM); baixa eficiência em processadores x86/AMD.",
}
