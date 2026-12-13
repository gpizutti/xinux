import csv
import datetime
import hashlib
import html
import io
import multiprocessing
import os
import platform
import shutil
import subprocess
import threading
import time
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from core.hardware import SystemProfile, get_zram_stats
from core.grub_manager import GrubConfig
from core.apps_manager import CacheTargetInfo, EnvironmentStatus


@dataclass
class CpuBenchmarkResult:
    duration_seconds: int
    pi_single_ops_sec: float
    pi_multi_ops_sec: float
    crypto_single_mb_sec: float
    crypto_comp_multi_mb_sec: float
    cpu_cores: int
    score_total: int
    aborted: bool = False


@dataclass
class ReportSection:
    title: str
    rows: list[tuple[str, str]] = field(default_factory=list)


def _pi_worker(stop_ts: float, stop_event: threading.Event | None) -> int:
    iterations = 0
    while time.perf_counter() < stop_ts:
        if stop_event and stop_event.is_set():
            break
        acc = 0.0
        sign = 1.0
        for k in range(1, 50000, 2):
            acc += sign / k
            sign = -sign
        _ = acc * 4.0
        iterations += 1
    return iterations


def _crypto_comp_worker(stop_ts: float, stop_event: threading.Event | None) -> int:
    """Executa hashing criptográfico (SHA-256 + BLAKE2b) e compactação Zlib em blocos de 256 KB."""
    payload = os.urandom(262144)  # 256 KB
    bytes_processed = 0
    while time.perf_counter() < stop_ts:
        if stop_event and stop_event.is_set():
            break
        h1 = hashlib.sha256(payload).digest()
        h2 = hashlib.blake2b(payload, key=h1[:32]).digest()
        comp = zlib.compress(payload[:65536] + h2, level=3)
        _ = len(comp)
        bytes_processed += len(payload)
    return bytes_processed


def run_cpu_pi_benchmark(
    total_seconds: int = 40,
    stop_event: threading.Event | None = None,
    progress_cb=None,
) -> CpuBenchmarkResult:
    """
    Executa benchmark completo em 4 fases (padrão 40s = 10s por fase):
      1) PI Single-Thread
      2) PI Multi-Thread
      3) Criptografia SHA-256/BLAKE2b + Compactação Single-Thread
      4) Criptografia SHA-256/BLAKE2b + Compactação Multi-Thread
    """
    total_seconds = max(4, min(160, int(total_seconds)))
    phase_sec = total_seconds / 4.0
    cores = max(1, multiprocessing.cpu_count())

    def _check_abort() -> bool:
        return bool(stop_event and stop_event.is_set())

    # Fase 1: PI Single-Thread
    if progress_cb:
        progress_cb(f"Fase 1/4 ({phase_sec:.0f}s): Cálculo de PI Single-Thread...")
    t0 = time.perf_counter()
    s_iters = _pi_worker(t0 + phase_sec, stop_event)
    el1 = max(0.05, time.perf_counter() - t0)
    pi_single = round(s_iters / el1, 1)

    if _check_abort():
        return CpuBenchmarkResult(int(el1), pi_single, 0.0, 0.0, 0.0, cores, 0, aborted=True)

    # Fase 2: PI Multi-Thread
    if progress_cb:
        progress_cb(f"Fase 2/4 ({phase_sec:.0f}s): Cálculo de PI Multi-Thread ({cores} núcleos)...")
    t1 = time.perf_counter()
    stop_m1 = t1 + phase_sec
    results_m1: list[int] = []
    lock = threading.Lock()

    def _run_pi_m():
        c = _pi_worker(stop_m1, stop_event)
        with lock:
            results_m1.append(c)

    threads1 = [threading.Thread(target=_run_pi_m) for _ in range(cores)]
    for t in threads1:
        t.start()
    for t in threads1:
        t.join()
    el2 = max(0.05, time.perf_counter() - t1)
    pi_multi = round(sum(results_m1) / el2, 1)

    if _check_abort():
        return CpuBenchmarkResult(int(el1 + el2), pi_single, pi_multi, 0.0, 0.0, cores, 0, aborted=True)

    # Fase 3: Criptografia + Compactação Single-Thread
    if progress_cb:
        progress_cb(f"Fase 3/4 ({phase_sec:.0f}s): Criptografia (SHA-256/BLAKE2b) + Compactação Single-Thread...")
    t2 = time.perf_counter()
    bytes_s = _crypto_comp_worker(t2 + phase_sec, stop_event)
    el3 = max(0.05, time.perf_counter() - t2)
    crypto_single_mb = round((bytes_s / (1024 * 1024)) / el3, 1)

    if _check_abort():
        return CpuBenchmarkResult(int(el1 + el2 + el3), pi_single, pi_multi, crypto_single_mb, 0.0, cores, 0, aborted=True)

    # Fase 4: Criptografia + Compactação Multi-Thread
    if progress_cb:
        progress_cb(f"Fase 4/4 ({phase_sec:.0f}s): Criptografia + Compactação Multi-Thread ({cores} núcleos)...")
    t3 = time.perf_counter()
    stop_m2 = t3 + phase_sec
    results_m2: list[int] = []

    def _run_crypto_m():
        b = _crypto_comp_worker(stop_m2, stop_event)
        with lock:
            results_m2.append(b)

    threads2 = [threading.Thread(target=_run_crypto_m) for _ in range(cores)]
    for t in threads2:
        t.start()
    for t in threads2:
        t.join()
    el4 = max(0.05, time.perf_counter() - t3)
    crypto_multi_mb = round((sum(results_m2) / (1024 * 1024)) / el4, 1)

    total_elapsed = max(1, round(el1 + el2 + el3 + el4))
    score = int(round((pi_single * 12) + (pi_multi * 4) + (crypto_single_mb * 2.5) + (crypto_multi_mb * 1.2)))

    return CpuBenchmarkResult(
        duration_seconds=total_elapsed,
        pi_single_ops_sec=pi_single,
        pi_multi_ops_sec=pi_multi,
        crypto_single_mb_sec=crypto_single_mb,
        crypto_comp_multi_mb_sec=crypto_multi_mb,
        cpu_cores=cores,
        score_total=score,
        aborted=_check_abort(),
    )


def _run_cmd_text(cmd: list[str]) -> str:
    if not shutil.which(cmd[0]):
        return ""
    res = subprocess.run(cmd, text=True, capture_output=True)
    return res.stdout.strip() if res.returncode == 0 else ""


def _get_os_pretty() -> str:
    os_rel = Path("/etc/os-release")
    if os_rel.exists():
        for line in os_rel.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    return platform.platform()


def _get_cpu_model() -> str:
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or "Desconhecido"


def _get_gpu_lines() -> list[tuple[str, str]]:
    gpus: list[tuple[str, str]] = []
    lspci_out = _run_cmd_text(["lspci", "-nn"])
    idx = 1
    for line in lspci_out.splitlines():
        low = line.lower()
        if any(k in low for k in ("vga compatible controller", "3d controller", "display controller")):
            desc = line.split(": ", 1)[1] if ": " in line else line
            gpus.append((f"Placa de Vídeo / GPU #{idx}", desc))
            idx += 1
    if not gpus:
        gpus.append(("Placa de Vídeo / GPU", "Nenhuma GPU dedicada/integrada listada via lspci"))
    return gpus


def _get_pci_devices() -> list[tuple[str, str]]:
    lspci_out = _run_cmd_text(["lspci"])
    rows: list[tuple[str, str]] = []
    for line in lspci_out.splitlines():
        if " " in line:
            slot, desc = line.split(" ", 1)
            rows.append((f"PCI {slot}", desc.strip()))
    return rows or [("Dispositivos PCI", "lspci indisponível")]


def _get_block_devices() -> list[tuple[str, str]]:
    lsblk_out = _run_cmd_text(["lsblk", "-d", "-o", "NAME,MODEL,SIZE,ROTA,TRAN", "-n"])
    rows: list[tuple[str, str]] = []
    for line in lsblk_out.splitlines():
        parts = line.split()
        if not parts:
            continue
        name = parts[0]
        if name.startswith(("loop", "zram", "ram")):
            continue
        rows.append((f"Disco /dev/{name}", " | ".join(parts[1:]) if len(parts) > 1 else "Dispositivo de bloco"))
    return rows or [("Discos Físicos", "Nenhum disco detectado")]


def _build_monitor_cpu_rows(cpu_monitor) -> list[tuple[str, str]]:
    if not cpu_monitor:
        return [("Monitor de CPU", "Snapshot da aba Monitor não informado")]

    vendor_label = getattr(cpu_monitor, "vendor", "desconhecido").upper()
    phys = getattr(cpu_monitor, "physical_cores", None)
    logi = getattr(cpu_monitor, "logical_cpus", 0)
    cores_str = f"{phys} físicos / {logi} lógicos" if phys else f"{logi} lógicos"

    avg_clk = getattr(cpu_monitor, "current_clock_avg_mhz", None)
    if avg_clk is not None:
        min_clk = getattr(cpu_monitor, "current_clock_min_mhz", avg_clk)
        max_clk = getattr(cpu_monitor, "current_clock_max_mhz", avg_clk)
        clock_str = f"Médio: {avg_clk:.0f} MHz (Mín: {min_clk:.0f} MHz / Máx: {max_clk:.0f} MHz)"
    else:
        clock_str = "Não disponível"

    temps = getattr(cpu_monitor, "temperatures_c", []) or []
    temp_str = ", ".join(f"{lbl}: {val:.1f}°C" for lbl, val in temps) if temps else "Não reportada pelos sensores"

    tdps = getattr(cpu_monitor, "tdp_watts", []) or []
    tdp_str = ", ".join(f"{lbl}: {val:.1f}W" for lbl, val in tdps) if tdps else "Não reportado"

    volts = getattr(cpu_monitor, "voltages_v", []) or []
    volt_str = ", ".join(f"{lbl}: {val:.3f}V" for lbl, val in volts) if volts else "Não reportada"

    avx = getattr(cpu_monitor, "avx_active", []) or []
    avx_str = ", ".join(avx) if avx else "Nenhuma extensão AVX detectada"

    feats = getattr(cpu_monitor, "cpu_features_active", []) or []
    feat_str = ", ".join(feats) if feats else "Padrão"

    mitigs = getattr(cpu_monitor, "active_mitigations", []) or []
    mitig_str = f"{len(mitigs)} ativas ({', '.join(mitigs)})" if mitigs else "Nenhuma mitigação ativa"

    return [
        ("Fabricante / Arquitetura", f"{vendor_label} ({getattr(cpu_monitor, 'architecture', 'N/D')})"),
        ("Modelo do Processador", getattr(cpu_monitor, "model", _get_cpu_model())),
        ("Núcleos", cores_str),
        ("Uso Instantâneo da CPU", f"{getattr(cpu_monitor, 'usage_percent', 0.0):.1f}%"),
        ("Frequência Atual (Clock)", clock_str),
        ("Temperatura (Sensores hwmon)", temp_str),
        ("TDP / Consumo de Potência", tdp_str),
        ("Tensões (Vcore / Sensores)", volt_str),
        ("Cache e Governor", f"{getattr(cpu_monitor, 'cache_summary', 'N/D')} | Governor: {getattr(cpu_monitor, 'governor', 'N/D')}"),
        ("Extensões Vetoriais / IA (AVX)", avx_str),
        ("Recursos Técnicos e Virtualização", feat_str),
        ("Mitigações de Segurança do Kernel", mitig_str),
    ]


def _build_monitor_network_rows(net_interfaces: list | None) -> list[tuple[str, str]]:
    if not net_interfaces:
        return [("Interfaces de Rede", "Nenhuma interface de rede ativa detectada")]

    rows: list[tuple[str, str]] = []
    for nic in net_interfaces:
        ipv4 = getattr(nic, "ipv4", []) or []
        ipv6 = getattr(nic, "ipv6", []) or []
        ip_txt = ", ".join(ipv4) if ipv4 else (ipv6[0] if ipv6 else "Sem IP")
        spd = getattr(nic, "link_speed_mbps", None)
        spd_txt = f"{spd} Mbps" if spd else "N/D"
        extras = []
        if getattr(nic, "temperature_c", None) is not None:
            extras.append(f"Temp: {nic.temperature_c:.1f}°C")
        if getattr(nic, "voltage_v", None) is not None:
            extras.append(f"Tensão: {nic.voltage_v:.3f}V")
        extra_str = f" | {' • '.join(extras)}" if extras else ""

        rows.append((
            f"Interface {nic.iface} ({nic.kind} • {nic.state.upper()})",
            f"Driver: {nic.driver} | MAC: {nic.mac} | IP: {ip_txt} | Link: {spd_txt}{extra_str} | "
            f"Tráfego: ↓ {nic.rx_mbs:.2f} MB/s ({nic.rx_mbps:.1f} Mbps) / ↑ {nic.tx_mbs:.2f} MB/s ({nic.tx_mbps:.1f} Mbps)",
        ))
    return rows


def _build_monitor_disks_rows(mounted_disks: list | None) -> list[tuple[str, str]]:
    if not mounted_disks:
        return _get_block_devices()

    rows = _get_block_devices()
    for d in mounted_disks:
        rows.append((
            f"Montagem {d.mountpoint} ({d.device} • {d.fstype})",
            f"Livre: {d.free_gb:.2f} GB | Usado: {d.used_gb:.2f} GB de {d.total_gb:.2f} GB ({d.used_percent:.1f}%)",
        ))
    return rows


def build_full_report_sections(
    profile: SystemProfile,
    btrfs_mounts: list,
    grub_cfg: GrubConfig,
    browsers: list[CacheTargetInfo],
    env_status: EnvironmentStatus,
    bench_result: CpuBenchmarkResult | None = None,
    cpu_monitor=None,
    net_interfaces: list | None = None,
    zram_stats=None,
    mounted_disks: list | None = None,
) -> list[ReportSection]:
    if zram_stats is None:
        zram_stats = get_zram_stats()
    sections: list[ReportSection] = []

    sys_rows = [
        ("Data e Hora da Coleta", datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")),
        ("Distribuição / SO", _get_os_pretty()),
        ("Kernel Linux", platform.release()),
        ("Arquitetura", platform.machine()),
        ("Ambiente Gráfico", env_status.desktop_env),
        ("Gerenciador de Pacotes", env_status.pkg_manager.upper()),
    ]
    sections.append(ReportSection("1. Sistema Operacional e Ambiente", sys_rows))

    cpu_rows = [
        ("Processador (CPU)", _get_cpu_model()),
        ("Núcleos Lógicos", f"{profile.cpu_cores} threads"),
        ("Memória RAM Total", f"{profile.ram_total_gb} GB ({profile.ram_total_mb} MB)"),
    ]
    if bench_result:
        cpu_rows.extend([
            ("Benchmark CPU — Pontuação Geral", f"{bench_result.score_total} pts (Duração: {bench_result.duration_seconds}s)"),
            ("Benchmark PI — Single-Thread", f"{bench_result.pi_single_ops_sec:,.1f} ops/s"),
            ("Benchmark PI — Multi-Thread", f"{bench_result.pi_multi_ops_sec:,.1f} ops/s"),
            ("Criptografia (SHA-256/BLAKE2b) Single", f"{bench_result.crypto_single_mb_sec:,.1f} MB/s"),
            ("Criptografia + Compactação Multi", f"{bench_result.crypto_comp_multi_mb_sec:,.1f} MB/s"),
        ])
    else:
        cpu_rows.append(("Benchmark CPU (40s)", "Não executado nesta sessão"))
    sections.append(ReportSection("2. Processador, Memória e Benchmark", cpu_rows))

    sections.append(ReportSection("3. Monitor: Processador (CPU), Sensores e Recursos", _build_monitor_cpu_rows(cpu_monitor)))
    sections.append(ReportSection("4. Monitor: Placas de Rede e Tráfego", _build_monitor_network_rows(net_interfaces)))

    zram_rows = [
        ("Status ZRAM", "Ativo" if zram_stats.active else "Inativo"),
        ("Algoritmo Recomendado", profile.recommended_algo.upper()),
        ("Algoritmo Ativo", zram_stats.current_algo if zram_stats.active else "N/A"),
        ("Tamanho ZRAM Configurado", f"{zram_stats.disksize_mb if zram_stats.active else profile.recommended_zram_mb} MB"),
        ("Dados Originais / Comprimidos", f"{zram_stats.orig_data_mb} MB -> {zram_stats.compr_data_mb} MB" if zram_stats.active else "N/A"),
        ("RAM Física Ocupada / Economia Real", f"{zram_stats.mem_used_mb} MB ocupados | {zram_stats.saved_mb} MB economizados ({zram_stats.compression_ratio}x)" if zram_stats.active else "N/A"),
        ("Swapfile em Disco (/swapfile_xinux)", f"Ativo ({profile.disk_swapfile_size_mb} MB)" if profile.disk_swapfile_active else "Inativo"),
    ]
    sections.append(ReportSection("5. Monitor & Config: ZRAM e Swapfile", zram_rows))

    sections.append(ReportSection("6. Placas de Vídeo (GPU)", _get_gpu_lines()))
    sections.append(ReportSection("7. Monitor & Hardware: Discos e Partições Montadas", _build_monitor_disks_rows(mounted_disks)))

    btrfs_rows = [
        (f"Volume {m.mountpoint} ({m.device})", f"Compressão: {m.current_compression} | {m.compsize_summary}")
        for m in btrfs_mounts
    ] or [("Partições BTRFS", "Nenhuma partição BTRFS montada")]
    sections.append(ReportSection("8. Volumes BTRFS", btrfs_rows))

    grub_rows = [
        ("GRUB Detectado", "Sim" if grub_cfg.installed else "Não"),
        ("Tempo de Espera (GRUB_TIMEOUT)", f"{grub_cfg.timeout}s"),
        ("Estilo (GRUB_TIMEOUT_STYLE)", grub_cfg.timeout_style),
        ("Parâmetros Kernel", grub_cfg.cmdline_default),
    ]
    sections.append(ReportSection("9. Bootloader GRUB", grub_rows))

    browser_rows = [(b.name, f"Cache atual: {b.cache_size_mb:.2f} MB") for b in browsers] or [("Navegadores", "Nenhum detectado")]
    sections.append(ReportSection("10. Navegadores e Caches", browser_rows))

    installed_apps = [
        (a.name, f"Nativo ({a.native_source})" if a.installed_native else "Flatpak")
        for a in env_status.apps_catalog
        if a.installed_native or a.installed_flatpak
    ]
    sections.append(ReportSection("11. Aplicativos do Catálogo Instalados", installed_apps or [("Catálogo", "Nenhum instalado")]))
    sections.append(ReportSection("12. Inventário Completo de Dispositivos PCI", _get_pci_devices()))

    return sections


def export_report_txt(sections: list[ReportSection], app_version: str) -> str:
    lines = [
        "====================================================================",
        f"  XINUX ({app_version}) — RELATÓRIO COMPLETO DE HARDWARE E SISTEMA",
        "====================================================================",
        "",
    ]
    for sec in sections:
        lines.append(f"[{sec.title}]")
        for k, v in sec.rows:
            lines.append(f"  • {k}: {v}")
        lines.append("")
    return "\n".join(lines)


def export_report_csv(sections: list[ReportSection]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["Secao", "Item", "Valor"])
    for sec in sections:
        for k, v in sec.rows:
            writer.writerow([sec.title, k, v])
    return buf.getvalue()


def export_report_html(sections: list[ReportSection], app_version: str, logo_svg_path: Path) -> str:
    logo_html = ""
    if logo_svg_path.exists():
        svg_raw = logo_svg_path.read_text(encoding="utf-8", errors="ignore")
        logo_html = f'<div class="logo-box">{svg_raw}</div>'

    cards_html = []
    for sec in sections:
        rows_tr = "\n".join(
            f"<tr><td class='k'>{html.escape(k)}</td><td class='v'>{html.escape(v)}</td></tr>"
            for k, v in sec.rows
        )
        cards_html.append(
            f"""
            <details class="sec-card" open>
              <summary>{html.escape(sec.title)} <span class="badge">{len(sec.rows)} itens</span></summary>
              <table><tbody>{rows_tr}</tbody></table>
            </details>
            """
        )

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>Relatório Xinux ({html.escape(app_version)})</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background: #111318; color: #e6e9ef; margin: 0; padding: 24px; }}
  .container {{ max-width: 1120px; margin: 0 auto; }}
  header {{ display: flex; align-items: center; gap: 16px; background: #1a1d26; padding: 20px; border-radius: 14px; border: 1px solid #2b3040; margin-bottom: 20px; }}
  .logo-box svg {{ width: 52px; height: 52px; }}
  h1 {{ margin: 0; font-size: 1.5rem; color: #62a0ea; }}
  .toolbar {{ display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 18px; }}
  input[type="search"] {{ flex: 1; min-width: 240px; padding: 10px 14px; border-radius: 8px; border: 1px solid #353b4d; background: #1a1d26; color: #fff; }}
  button {{ padding: 10px 16px; border-radius: 8px; border: 1px solid #353b4d; background: #262b38; color: #fff; cursor: pointer; font-weight: 600; }}
  button:hover {{ background: #3584e4; }}
  details.sec-card {{ background: #1a1d26; border: 1px solid #2b3040; border-radius: 12px; margin-bottom: 14px; overflow: hidden; }}
  summary {{ padding: 14px 18px; font-weight: 700; cursor: pointer; background: #202430; display: flex; justify-content: space-between; align-items: center; }}
  .badge {{ font-size: 0.78rem; background: #2e3446; padding: 3px 10px; border-radius: 999px; color: #99c1f1; }}
  table {{ width: 100%; border-collapse: collapse; }}
  td {{ padding: 9px 18px; border-top: 1px solid #262b38; font-size: 0.92rem; }}
  td.k {{ width: 36%; color: #a5adcb; font-weight: 600; }}
</style>
</head>
<body>
<div class="container">
  <header>
    {logo_html}
    <div>
      <h1>Xinux ({html.escape(app_version)}) — Relatório Completo de Sistema e Hardware</h1>
      <p style="margin:4px 0 0;color:#9aa2b8;">Otimizações do Xavier para Linux • Inventário Técnico</p>
    </div>
  </header>
  <div class="toolbar">
    <input type="search" id="filtro" placeholder="Filtrar por GPU, PCI, disco, kernel, app..." oninput="filtrar()">
    <button onclick="toggleAll(true)">+ Expandir Tudo</button>
    <button onclick="toggleAll(false)">− Compactar Tudo</button>
    <button onclick="window.print()">Imprimir / Salvar PDF</button>
  </div>
  {''.join(cards_html)}
</div>
<script>
function toggleAll(open) {{ document.querySelectorAll('details.sec-card').forEach(d => d.open = open); }}
function filtrar() {{
  const q = document.getElementById('filtro').value.toLowerCase();
  document.querySelectorAll('details.sec-card').forEach(card => {{
    let visible = 0;
    card.querySelectorAll('tbody tr').forEach(tr => {{
      const show = tr.innerText.toLowerCase().includes(q);
      tr.style.display = show ? '' : 'none';
      if (show) visible++;
    }});
    card.style.display = visible > 0 ? '' : 'none';
  }});
}}
</script>
</body>
</html>"""

