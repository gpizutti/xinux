import os
import re
import shutil
import subprocess
from dataclasses import dataclass


@dataclass
class BtrfsAlgoSpec:
    id: str
    label: str
    recommended: bool
    description: str


BTRFS_ALGORITHMS: list[BtrfsAlgoSpec] = [
    BtrfsAlgoSpec(
        "zstd:1",
        "ZSTD 1 (Recomendado — Baixo consumo de CPU)",
        True,
        "Indicado para quem deseja o menor consumo de CPU possível com excelente taxa de compressão.",
    ),
    BtrfsAlgoSpec(
        "zstd:3",
        "ZSTD 3 (Recomendado — Meio-termo ideal)",
        True,
        "Meio-termo ideal entre velocidade de gravação, economia de espaço em disco e uso de processador.",
    ),
    BtrfsAlgoSpec(
        "zstd:5",
        "ZSTD 5 (Recomendado — Backup / Pouco uso)",
        True,
        "Indicado para partições de backup, arquivos frios ou volumes de pouco uso contínuo.",
    ),
    BtrfsAlgoSpec(
        "zstd:9",
        "ZSTD 9 (Não indicado)",
        False,
        "Não indicado para uso diário: compressão muito pesada que penaliza a latência de escrita.",
    ),
    BtrfsAlgoSpec(
        "zstd:15",
        "ZSTD 15 (Não indicado)",
        False,
        "Não indicado: nível máximo extremo; consome muita CPU e RAM para ganho marginal sobre o ZSTD 5.",
    ),
    BtrfsAlgoSpec(
        "lzo",
        "LZO (Não indicado)",
        False,
        "Não indicado: algoritmo legado; rápido na descompressão, mas com taxa de economia bem inferior ao ZSTD 1.",
    ),
    BtrfsAlgoSpec(
        "lz4",
        "LZ4 (Não indicado)",
        False,
        "Não indicado: foco extremo em velocidade bruta, porém com baixa compactação em discos SSD modernos.",
    ),
    BtrfsAlgoSpec(
        "zlib:3",
        "ZLIB 3 (Não indicado)",
        False,
        "Não indicado: algoritmo antigo baseado em DEFLATE, mais lento e menos eficiente que o ZSTD.",
    ),
]


@dataclass
class BtrfsMount:
    device: str
    mountpoint: str
    options: str
    current_compression: str
    recommended_compression: str
    compsize_summary: str
    compsize_installed: bool


def get_recommended_btrfs_algo(cores: int) -> str:
    if cores <= 4:
        return "zstd:1"
    return "zstd:3"


def run_compsize_check(mountpoint: str) -> tuple[bool, str]:
    """Verifica status do compsize sem solicitar senha na inicialização."""
    if not shutil.which("compsize"):
        return False, "Utilitário 'compsize' não instalado. Clique em 'Avaliar com compsize' para instalar e medir."
    return True, "Pronto para análise. Clique em 'Avaliar com compsize' para medir os blocos do disco."


    for cmd in (["compsize", "-x", mountpoint], ["pkexec", "compsize", "-x", mountpoint]):
        res = subprocess.run(cmd, text=True, capture_output=True)
        if res.returncode == 0 and res.stdout:
            # Procura a linha "TOTAL       64%      12G      7.8G      12G"
            for line in res.stdout.splitlines():
                if line.strip().startswith("TOTAL"):
                    parts = line.split()
                    if len(parts) >= 5:
                        ratio, disk_used, uncompr = parts[1], parts[2], parts[3]
                        return True, f"Taxa atual (compsize): {ratio} | Ocupado em disco: {disk_used} (Original: {uncompr})"
    return True, "Pronto para análise. Clique em 'Analisar com compsize (Root)' para ler os blocos do disco."


def scan_btrfs_mounts() -> list[BtrfsMount]:
    cores = os.cpu_count() or 1
    rec_algo = get_recommended_btrfs_algo(cores)
    compsize_ok = bool(shutil.which("compsize"))
    mounts: list[BtrfsMount] = []

    with open("/proc/mounts", "r", encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) < 4:
                continue
            device, mountpoint, fstype, options = parts[0], parts[1], parts[2], parts[3]

            if fstype != "btrfs":
                continue
            if mountpoint.startswith(("/run/", "/var/lib/docker", "/snap")):
                continue

            match = re.search(r"(?:^|,)(compress(?:-force)?=[^,]+)", options)
            current = match.group(1) if match else "Desativada (padrão)"
            _, summary = run_compsize_check(mountpoint)

            mounts.append(
                BtrfsMount(
                    device=device,
                    mountpoint=mountpoint,
                    options=options,
                    current_compression=current,
                    recommended_compression=rec_algo,
                    compsize_summary=summary,
                    compsize_installed=compsize_ok,
                )
            )

    return mounts

