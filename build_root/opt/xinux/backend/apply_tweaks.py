#!/usr/bin/env python3
import sys
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

ALLOWED_ZRAM_ALGOS = {"lzo", "lzo-rle", "lz4", "lz4hc", "zstd", "deflate"}
ALLOWED_BTRFS_ALGOS = {
    "zstd:1", "zstd:3", "zstd:5", "zstd:9", "zstd:15",
    "lzo", "lz4", "zlib:3", "none",
}

EPIC_DEB_URL = "https://launcher-public-service-prod06.ol.epicgames.com/launcher/api/installer/download/EpicGamesLauncher-x86_64.deb"
EPIC_APPIMAGE_URL = "https://launcher-public-service-prod06.ol.epicgames.com/launcher/api/installer/download/EpicGamesLauncher-x86_64.AppImage"


def log_step(msg: str) -> None:
    print(msg, flush=True)


def run_cmd(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    log_step(f"$ {' '.join(cmd)}")
    env = os.environ.copy()
    env["DEBIAN_FRONTEND"] = "noninteractive"
    return subprocess.run(cmd, check=check, text=True, capture_output=True, env=env)


def detect_pkg_manager() -> str:
    if shutil.which("apt-get"):
        return "deb"
    if shutil.which("dnf"):
        return "rpm"
    if shutil.which("pacman"):
        return "arch"
    return "unknown"


def _run_as_target_user(
    user_name: str,
    cmd: list[str],
    env: dict[str, str] | None = None,
    timeout: int | None = None,
) -> subprocess.CompletedProcess:
    log_step(f"$ (usuário {user_name}) {' '.join(cmd)}")
    env_prefix = [f"{k}={v}" for k, v in (env or {}).items()]
    full = ["env", *env_prefix, *cmd] if env_prefix else list(cmd)
    if user_name and user_name != "root" and shutil.which("runuser"):
        full = ["runuser", "-u", user_name, "--", *full]
    return subprocess.run(full, text=True, capture_output=True, timeout=timeout)


def _tail(res: subprocess.CompletedProcess, lines: int = 6) -> str:
    txt = (res.stderr or "").strip() or (res.stdout or "").strip()
    return "\n".join(txt.splitlines()[-lines:])


def _run_must(cmd: list[str], what: str) -> subprocess.CompletedProcess:
    """Executa e levanta erro com o final do log se falhar (nunca engole falhas)."""
    res = run_cmd(cmd, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Falha em {what}: {_tail(res) or 'sem detalhes'}")
    return res


def _apt_has(pkg: str) -> bool:
    res = subprocess.run(["apt-cache", "policy", pkg], text=True, capture_output=True)
    return res.returncode == 0 and "Candidate:" in res.stdout and "Candidate: (none)" not in res.stdout


def _apt_names_matching(regex: str) -> list[str]:
    res = subprocess.run(["apt-cache", "search", "--names-only", regex], text=True, capture_output=True)
    return [ln.split(" - ", 1)[0].strip() for ln in res.stdout.splitlines() if ln.strip()]


def _apt_install_available(pkgs: list[str]) -> tuple[list[str], list[str]]:
    """Instala só o que existe no repositório (um pacote ausente não aborta mais o resto)."""
    ok = [p for p in pkgs if _apt_has(p)]
    missing = [p for p in pkgs if p not in ok]
    if ok:
        _run_must(["apt-get", "install", "-y", *ok], f"apt-get install {' '.join(ok)}")
    return ok, missing


def _install_aur_helper_pkg(pkg: str, user_name: str) -> None:
    helper = "yay" if shutil.which("yay") else ("paru" if shutil.which("paru") else "")
    if not helper:
        raise RuntimeError(f"Para instalar '{pkg}' no Arch Linux, instale o yay ou paru primeiro.")
    res = _run_as_target_user(user_name, [helper, "-S", "--noconfirm", pkg])
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"Falha ao instalar {pkg} via {helper}.")


# --- 1. ZRAM + SWAPFILE EM DISCO ---
def manage_disk_swapfile(enable: bool, size_mb: int) -> str:
    swap_path = Path("/swapfile_xinux")
    fstab = Path("/etc/fstab")

    if not enable:
        run_cmd(["swapoff", str(swap_path)], check=False)
        swap_path.unlink(missing_ok=True)
        if fstab.exists():
            lines = [l for l in fstab.read_text(encoding="utf-8").splitlines() if "/swapfile_xinux" not in l]
            fstab.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return "Swapfile em disco removido."

    if not (512 <= size_mb <= 32768):
        raise ValueError("Tamanho de swapfile inválido (512 MB - 32 GB).")

    if swap_path.exists():
        current_mb = swap_path.stat().st_size // (1024 * 1024)
        if abs(current_mb - size_mb) <= 2:
            swaps_txt = Path("/proc/swaps").read_text(encoding="utf-8") if Path("/proc/swaps").exists() else ""
            if "/swapfile_xinux" not in swaps_txt:
                run_cmd(["swapon", "-p", "10", str(swap_path)], check=False)
            if fstab.exists() and "/swapfile_xinux" not in fstab.read_text(encoding="utf-8"):
                lines = fstab.read_text(encoding="utf-8").splitlines()
                lines.append(f"{swap_path}\tnone\tswap\tsw,pri=10\t0\t0")
                fstab.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return f"Swapfile existente mantido ({current_mb} MB, prioridade 10)."

    run_cmd(["swapoff", str(swap_path)], check=False)
    swap_path.unlink(missing_ok=True)

    swap_path.touch()
    os.chmod(swap_path, 0o600)
    run_cmd(["chattr", "+C", str(swap_path)], check=False)

    run_cmd(["dd", "if=/dev/zero", f"of={swap_path}", "bs=1M", f"count={size_mb}", "status=none"])
    os.chmod(swap_path, 0o600)
    run_cmd(["mkswap", str(swap_path)])
    run_cmd(["swapon", "-p", "10", str(swap_path)])

    if fstab.exists():
        shutil.copy2(fstab, "/etc/fstab.bak")
        lines = [l for l in fstab.read_text(encoding="utf-8").splitlines() if "/swapfile_xinux" not in l]
        lines.append(f"{swap_path}\tnone\tswap\tsw,pri=10\t0\t0")
        fstab.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return f"Swapfile de apoio criado ({size_mb} MB, prioridade 10)."


def apply_zram(payload: dict) -> str:
    algo = str(payload.get("algo", "lzo"))
    swappiness = int(payload.get("swappiness", 100))
    zram_mb = int(payload.get("zram_mb", 1024))
    enable_swapfile = bool(payload.get("enable_swapfile", False))
    swapfile_mb = int(payload.get("swapfile_mb", 4096))

    if algo not in ALLOWED_ZRAM_ALGOS:
        raise ValueError(f"Algoritmo ZRAM inválido: {algo}")
    if not (0 <= swappiness <= 200):
        raise ValueError("Swappiness inválido.")
    if not (256 <= zram_mb <= 65536):
        raise ValueError("Tamanho ZRAM fora dos limites.")

    zswap_param = Path("/sys/module/zswap/parameters/enabled")
    if zswap_param.exists():
        zswap_param.write_text("N\n", encoding="utf-8")

    Path("/etc/modules-load.d/zram.conf").write_text("zram\n", encoding="utf-8")
    Path("/etc/udev/rules.d/99-linux-optimizer-zram.rules").write_text(
        f'ACTION=="add", KERNEL=="zram0", ATTR{{comp_algorithm}}="{algo}", '
        f'ATTR{{disksize}}="{zram_mb}M", TAG+="systemd"\n',
        encoding="utf-8",
    )

    service_content = """[Unit]
Description=Xinux - Otimizações do Xavier para Linux (ZRAM)
After=dev-zram0.device
Requires=dev-zram0.device

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStartPre=-/bin/sh -c 'echo N > /sys/module/zswap/parameters/enabled'
ExecStart=/sbin/mkswap /dev/zram0
ExecStart=/sbin/swapon -p 100 /dev/zram0
ExecStop=/sbin/swapoff /dev/zram0

[Install]
WantedBy=multi-user.target
"""
    Path("/etc/systemd/system/linux-optimizer-zram.service").write_text(service_content, encoding="utf-8")
    Path("/etc/sysctl.d/99-linux-optimizer-zram.conf").write_text(f"vm.swappiness={swappiness}\n", encoding="utf-8")

    run_cmd(["sysctl", "--system"])
    run_cmd(["systemctl", "daemon-reload"])
    run_cmd(["systemctl", "enable", "linux-optimizer-zram.service"])
    run_cmd(["swapoff", "/dev/zram0"], check=False)
    run_cmd(["modprobe", "-r", "zram"], check=False)
    run_cmd(["udevadm", "control", "--reload-rules"])
    run_cmd(["modprobe", "zram"])
    run_cmd(["udevadm", "trigger", "--subsystem-match=block", "--action=add"])
    run_cmd(["systemctl", "restart", "linux-optimizer-zram.service"])

    swap_msg = manage_disk_swapfile(enable_swapfile, swapfile_mb)
    return f"ZRAM ativo ({algo.upper()}, {zram_mb} MB) | {swap_msg}"


def revert_zram() -> str:
    run_cmd(["systemctl", "disable", "--now", "linux-optimizer-zram.service"], check=False)
    for f in [
        "/etc/modules-load.d/zram.conf",
        "/etc/udev/rules.d/99-linux-optimizer-zram.rules",
        "/etc/systemd/system/linux-optimizer-zram.service",
        "/etc/sysctl.d/99-linux-optimizer-zram.conf",
    ]:
        Path(f).unlink(missing_ok=True)
    run_cmd(["udevadm", "control", "--reload-rules"])
    run_cmd(["systemctl", "daemon-reload"])
    run_cmd(["sysctl", "--system"])
    manage_disk_swapfile(False, 0)
    return "Configurações ZRAM e Swapfile revertidas."


# --- 2. BTRFS ---
def run_compsize_privileged(mountpoint: str) -> str:
    if not mountpoint.startswith("/") or ".." in mountpoint:
        raise ValueError("Ponto de montagem inválido.")

    if not shutil.which("compsize"):
        pm = detect_pkg_manager()
        if pm == "deb":
            run_cmd(["apt-get", "update"])
            run_cmd(["apt-get", "install", "-y", "btrfs-compsize"])
        elif pm == "rpm":
            run_cmd(["dnf", "install", "-y", "compsize"])
        elif pm == "arch":
            run_cmd(["pacman", "-Sy", "--noconfirm", "compsize"])

    res = run_cmd(["compsize", "-x", mountpoint])
    for line in res.stdout.splitlines():
        if line.strip().startswith("TOTAL"):
            parts = line.split()
            if len(parts) >= 5:
                return f"Taxa real (compsize): {parts[1]} | Em disco: {parts[2]} (Original: {parts[3]})"
    return res.stdout.strip()


def apply_btrfs_compression(payload: dict) -> str:
    mountpoint = str(payload.get("mountpoint", ""))
    algo = str(payload.get("algo", "zstd:1"))

    if algo not in ALLOWED_BTRFS_ALGOS:
        raise ValueError(f"Algoritmo BTRFS inválido: {algo}")
    if not mountpoint.startswith("/") or ".." in mountpoint:
        raise ValueError("Ponto de montagem inválido.")

    run_cmd(["mount", "-o", f"remount,compress={algo}", mountpoint])

    fstab = Path("/etc/fstab")
    if fstab.exists():
        shutil.copy2(fstab, "/etc/fstab.bak")
        new_lines = []
        for line in fstab.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                new_lines.append(line)
                continue
            cols = line.split()
            if len(cols) >= 4 and cols[1] == mountpoint and cols[2] == "btrfs":
                opts = [o for o in cols[3].split(",") if not o.startswith(("compress=", "compress-force="))]
                opts.append(f"compress={algo}")
                cols[3] = ",".join(opts)
                new_lines.append("\t".join(cols))
            else:
                new_lines.append(line)
        fstab.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    return f"Compressão BTRFS ({algo}) aplicada em '{mountpoint}'."


# --- 3. GRUB EDITOR ---
def _rebuild_grub_config() -> None:
    if shutil.which("update-grub"):
        run_cmd(["update-grub"])
    elif shutil.which("grub2-mkconfig"):
        cfg_dest = "/boot/grub2/grub.cfg" if Path("/boot/grub2/grub.cfg").exists() else "/boot/efi/EFI/fedora/grub.cfg"
        run_cmd(["grub2-mkconfig", "-o", cfg_dest])
    elif shutil.which("grub-mkconfig"):
        run_cmd(["grub-mkconfig", "-o", "/boot/grub/grub.cfg"])
    else:
        raise RuntimeError("Nenhum comando update-grub / grub-mkconfig encontrado.")


def apply_grub_changes(payload: dict) -> str:
    default_file = Path("/etc/default/grub")
    if not default_file.exists():
        raise FileNotFoundError("/etc/default/grub não encontrado.")

    if payload.get("restore_backup"):
        bak_file = Path("/etc/default/grub.bak")
        if not bak_file.exists():
            raise FileNotFoundError("Backup /etc/default/grub.bak não encontrado.")
        shutil.copy2(bak_file, default_file)
        _rebuild_grub_config()
        return "Backup /etc/default/grub.bak restaurado e GRUB atualizado!"

    timeout = max(0, min(60, int(payload.get("timeout", 5))))
    timeout_style = str(payload.get("timeout_style", "menu"))
    if timeout_style not in {"menu", "hidden", "countdown"}:
        timeout_style = "menu"

    cmdline = str(payload.get("cmdline", "quiet splash")).replace('"', "").replace("\n", " ").strip()
    gfxmode = str(payload.get("gfxmode", "auto")).replace('"', "").strip() or "auto"
    keep_payload = bool(payload.get("keep_payload", True))
    gfxpayload = "keep" if keep_payload else str(payload.get("gfxpayload_linux", "auto")).replace('"', "").strip() or "auto"
    color_normal = str(payload.get("color_normal", "light-gray/black")).replace('"', "").strip() or "light-gray/black"
    color_highlight = str(payload.get("color_highlight", "white/blue")).replace('"', "").strip() or "white/blue"
    theme_path = str(payload.get("theme_path", "")).replace('"', "").strip()
    ordered_entries: list[str] = payload.get("entries", [])

    shutil.copy2(default_file, "/etc/default/grub.bak")
    grub_default_val = f'"{ordered_entries[0]}"' if ordered_entries else "0"

    lines = default_file.read_text(encoding="utf-8").splitlines()
    keys_written = set()
    new_lines = []

    replacements = {
        "GRUB_DEFAULT": f"GRUB_DEFAULT={grub_default_val}",
        "GRUB_TIMEOUT": f"GRUB_TIMEOUT={timeout}",
        "GRUB_TIMEOUT_STYLE": f"GRUB_TIMEOUT_STYLE={timeout_style}",
        "GRUB_CMDLINE_LINUX_DEFAULT": f'GRUB_CMDLINE_LINUX_DEFAULT="{cmdline}"',
        "GRUB_GFXMODE": f'GRUB_GFXMODE="{gfxmode}"',
        "GRUB_GFXPAYLOAD_LINUX": f'GRUB_GFXPAYLOAD_LINUX="{gfxpayload}"',
        "GRUB_COLOR_NORMAL": f'GRUB_COLOR_NORMAL="{color_normal}"',
        "GRUB_COLOR_HIGHLIGHT": f'GRUB_COLOR_HIGHLIGHT="{color_highlight}"',
    }
    if theme_path:
        replacements["GRUB_THEME"] = f'GRUB_THEME="{theme_path}"'

    for line in lines:
        stripped = line.strip()
        matched_key = None
        for k in replacements:
            if stripped.startswith(f"{k}=") or stripped.startswith(f"#{k}="):
                matched_key = k
                break
        if matched_key:
            if matched_key not in keys_written:
                new_lines.append(replacements[matched_key])
                keys_written.add(matched_key)
        else:
            new_lines.append(line)

    for k, v in replacements.items():
        if k not in keys_written:
            new_lines.append(v)

    default_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    Path("/etc/grub.d/.xinux_order.json").write_text(
        json.dumps(ordered_entries, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    _rebuild_grub_config()
    return f"GRUB atualizado! Entrada padrão: {grub_default_val} | Timeout: {timeout}s | Resolução: {gfxmode}."


# --- 4. LIMPEZA DE /var/cache, TEMPORÁRIOS, LIXEIRAS E REPARO ---
def clean_var_cache_system() -> str:
    log_step("Limpando caches de pacotes e softwares em /var/cache...")
    if shutil.which("apt-get"):
        run_cmd(["apt-get", "clean"], check=False)
    if shutil.which("dnf"):
        run_cmd(["dnf", "clean", "all"], check=False)
    if shutil.which("pacman"):
        run_cmd(["pacman", "-Sc", "--noconfirm"], check=False)
    pk_cache = Path("/var/cache/PackageKit")
    if pk_cache.exists():
        for item in pk_cache.iterdir():
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            else:
                item.unlink(missing_ok=True)
    return "Caches de pacotes do sistema (/var/cache) limpos com sucesso!"


def run_system_cleanup(user_home: str, clean_trash_and_tmp: bool = True, clean_pkg_and_logs: bool = True) -> str:
    logs: list[str] = ["Iniciando limpeza profunda do sistema..."]

    if clean_pkg_and_logs:
        if shutil.which("apt-get"):
            run_cmd(["apt-get", "clean"], check=False)
            r_auto = run_cmd(["apt-get", "autoremove", "-y"], check=False)
            logs.append(f"• Cache APT e pacotes órfãos limpos ({'OK' if r_auto.returncode == 0 else 'aviso'}).")
        if shutil.which("dnf"):
            run_cmd(["dnf", "clean", "all"], check=False)
            logs.append("• Cache DNF/RPM limpo.")
        if shutil.which("pacman"):
            run_cmd(["pacman", "-Sc", "--noconfirm"], check=False)
            logs.append("• Cache Pacman limpo.")
        if shutil.which("journalctl"):
            r_j = run_cmd(["journalctl", "--vacuum-time=3d"], check=False)
            logs.append(f"• Logs antigos do journald removidos ({'OK' if r_j.returncode == 0 else 'aviso'}).")

    if clean_trash_and_tmp:
        log_step("Esvaziando todas as lixeiras e temporários (/tmp e /var/tmp)...")
        run_cmd(["find", "/var/tmp", "-mindepth", "1", "-mtime", "+1", "-delete"], check=False)
        run_cmd(["find", "/tmp", "-mindepth", "1", "-mtime", "+1", "-delete"], check=False)
        logs.append("• Arquivos temporários antigos de /tmp e /var/tmp limpos.")

        trash_dirs: list[Path] = [Path("/root/.local/share/Trash/files"), Path("/root/.local/share/Trash/info")]
        if user_home and Path(user_home).exists():
            u_home = Path(user_home)
            trash_dirs.extend([u_home / ".local/share/Trash/files", u_home / ".local/share/Trash/info"])
            thumb = u_home / ".cache" / "thumbnails"
            if thumb.exists():
                shutil.rmtree(thumb, ignore_errors=True)
                thumb.mkdir(parents=True, exist_ok=True)
                logs.append("• Cache de miniaturas limpo.")

        for base in (Path("/media"), Path("/mnt"), Path("/run/media")):
            if base.exists():
                for tdir in base.glob("**/.Trash-*"):
                    trash_dirs.append(tdir / "files")
                    trash_dirs.append(tdir / "info")

        for td in trash_dirs:
            if td.exists():
                for child in td.iterdir():
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink(missing_ok=True)
        logs.append("• Todas as lixeiras do usuário, root e discos montados foram esvaziadas.")

    logs.append("\nLimpeza concluída com sucesso!")
    return "\n".join(logs)


def run_package_repair() -> str:
    logs: list[str] = ["Iniciando diagnóstico e reparo de pacotes..."]
    if shutil.which("dpkg") and shutil.which("apt-get"):
        apt_running = any(
            subprocess.run(["pgrep", "-x", proc], capture_output=True).returncode == 0
            for proc in ("apt", "apt-get", "dpkg")
        )
        if apt_running:
            raise RuntimeError("O APT ou DPKG está em uso no momento. Feche outras lojas/terminais e tente novamente.")

        for lock in ("/var/lib/dpkg/lock", "/var/lib/dpkg/lock-frontend", "/var/cache/apt/archives/lock"):
            Path(lock).unlink(missing_ok=True)

        dpkg_opts = ["-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold"]
        r1 = run_cmd(["dpkg", "--configure", "-a", "--force-confdef", "--force-confold"], check=False)
        logs.append(f"[dpkg --configure -a]: {'OK' if r1.returncode == 0 else r1.stderr.strip()}")

        r2 = run_cmd(["apt-get", "install", "-f", "-y", *dpkg_opts], check=False)
        logs.append(f"[apt-get install -f]: {'OK' if r2.returncode == 0 else r2.stderr.strip()}")
    elif shutil.which("rpm"):
        r1 = run_cmd(["rpm", "--rebuilddb"], check=False)
        logs.append(f"[rpm --rebuilddb]: {'OK' if r1.returncode == 0 else r1.stderr.strip()}")
        if shutil.which("dnf"):
            r2 = run_cmd(["dnf", "distro-sync", "-y", "--skip-broken"], check=False)
            logs.append(f"[dnf distro-sync]: {'OK' if r2.returncode == 0 else 'Concluído com avisos'}")
    elif shutil.which("pacman"):
        if subprocess.run(["pgrep", "-x", "pacman"], capture_output=True).returncode == 0:
            raise RuntimeError("O Pacman está em execução no momento.")
        Path("/var/lib/pacman/db.lck").unlink(missing_ok=True)
        r1 = run_cmd(["pacman", "-Syy"], check=False)
        logs.append(f"[pacman -Syy]: {'OK' if r1.returncode == 0 else r1.stderr.strip()}")

    logs.append("\nReparo finalizado.")
    return "\n".join(logs)


# --- 5. ECOSSISTEMA ESSENCIAL (FLATPAK, SNAP, GNOME, RPM FUSION) ---
def manage_ecosystem(payload: dict) -> str:
    target = payload.get("target")
    mode = payload.get("mode", "install")
    pm = detect_pkg_manager()

    if target == "rpmfusion":
        if pm != "rpm":
            raise RuntimeError("RPM Fusion é exclusivo para distribuições baseadas em RPM (Fedora/RHEL).")
        if mode == "install":
            fedora_ver = subprocess.run(["rpm", "-E", "%fedora"], text=True, capture_output=True).stdout.strip()
            if not fedora_ver:
                raise RuntimeError("Versão do Fedora não detectada.")
            run_cmd([
                "dnf", "install", "-y",
                f"https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-{fedora_ver}.noarch.rpm",
                f"https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-{fedora_ver}.noarch.rpm",
            ])
            run_cmd(["dnf", "groupupdate", "-y", "core"], check=False)
            return f"RPM Fusion Free e Nonfree instalados para o Fedora {fedora_ver}!"
        else:
            run_cmd(["dnf", "remove", "-y", "rpmfusion-free-release", "rpmfusion-nonfree-release"], check=False)
            return "Repositórios RPM Fusion removidos."

    if target == "flatpak":
        if mode == "install":
            if pm == "deb":
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "flatpak"])
                if shutil.which("gnome-software"):
                    run_cmd(["apt-get", "install", "-y", "gnome-software-plugin-flatpak"], check=False)
            elif pm == "rpm":
                run_cmd(["dnf", "install", "-y", "flatpak"])
            elif pm == "arch":
                run_cmd(["pacman", "-Sy", "--noconfirm", "flatpak"])
            run_cmd(["flatpak", "remote-add", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"])
            return "Flatpak instalado e repositório Flathub habilitado!"
        else:
            if pm == "deb":
                run_cmd(["apt-get", "purge", "-y", "flatpak", "gnome-software-plugin-flatpak"], check=False)
                run_cmd(["apt-get", "autoremove", "-y"], check=False)
            elif pm == "rpm":
                run_cmd(["dnf", "remove", "-y", "flatpak"], check=False)
            elif pm == "arch":
                run_cmd(["pacman", "-Rns", "--noconfirm", "flatpak"], check=False)
            return "Suporte a Flatpak removido do sistema."

    if target == "snap":
        if mode == "install":
            Path("/etc/apt/preferences.d/nosnap.pref").unlink(missing_ok=True)
            if pm == "deb":
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "snapd"])
            elif pm == "rpm":
                run_cmd(["dnf", "install", "-y", "snapd"])
                run_cmd(["ln", "-sf", "/var/lib/snapd/snap", "/snap"], check=False)
            elif pm == "arch":
                raise RuntimeError("No Arch Linux, instale o snapd via AUR (yay -S snapd).")
            run_cmd(["systemctl", "enable", "--now", "snapd.socket"], check=False)
            return "Suporte a Snap (snapd) instalado e ativado!"
        else:
            run_cmd(["systemctl", "disable", "--now", "snapd.service", "snapd.socket"], check=False)
            if pm == "deb":
                run_cmd(["apt-get", "purge", "-y", "snapd"], check=False)
                run_cmd(["apt-get", "autoremove", "-y"], check=False)
                Path("/etc/apt/preferences.d/nosnap.pref").write_text(
                    "Package: snapd\nPin: release a=*\nPin-Priority: -10\n",
                    encoding="utf-8",
                )
            elif pm == "rpm":
                run_cmd(["dnf", "remove", "-y", "snapd"], check=False)
            elif pm == "arch":
                run_cmd(["pacman", "-Rns", "--noconfirm", "snapd"], check=False)
            return "Suporte a Snap removido e bloqueado contra reinstalação automática."

    if target == "gnome_tools":
        if pm == "deb":
            run_cmd(["apt-get", "update"])
            pkgs = ["gnome-tweaks", "gnome-software", "nautilus-admin", "nautilus-image-converter", "python3-nautilus"]
            run_cmd(["apt-get", "install", "-y", *pkgs], check=False)
            if shutil.which("flatpak"):
                run_cmd(["apt-get", "install", "-y", "gnome-software-plugin-flatpak"], check=False)
        elif pm == "rpm":
            run_cmd(["dnf", "install", "-y", "gnome-tweaks", "gnome-software", "nautilus-python"], check=False)
        elif pm == "arch":
            run_cmd(["pacman", "-Sy", "--noconfirm", "gnome-tweaks", "gnome-software", "python-nautilus"], check=False)
        return "GNOME Tweaks, GNOME Software e Extensões do Nautilus instalados!"

    raise ValueError(f"Alvo desconhecido: {target}")


# --- 6. APPS RECOMENDADOS (NATIVO DEB/RPM/AUR + OPÇÃO FLATPAK) ---
def _configure_mozilla_apt_repo() -> None:
    keyrings_dir = Path("/etc/apt/keyrings")
    keyrings_dir.mkdir(parents=True, exist_ok=True)
    gpg_path = keyrings_dir / "packages.mozilla.org.gpg"

    run_cmd([
        "bash", "-c",
        f"wget -q https://packages.mozilla.org/apt/repo-signing-key.gpg -O- | gpg --dearmor --yes -o {gpg_path}",
    ])
    os.chmod(gpg_path, 0o644)

    Path("/etc/apt/sources.list.d/mozilla.sources").write_text(
        "Types: deb\n"
        "URIs: https://packages.mozilla.org/apt\n"
        "Suites: mozilla\n"
        "Components: main\n"
        "Signed-By: /etc/apt/keyrings/packages.mozilla.org.gpg\n",
        encoding="utf-8",
    )
    Path("/etc/apt/preferences.d/mozilla").write_text(
        "Package: *\n"
        "Pin: origin packages.mozilla.org\n"
        "Pin-Priority: 1000\n",
        encoding="utf-8",
    )


def _purge_mozilla_snap_and_flatpak(app_key: str) -> str:
    removed = []
    snap_name = "firefox" if app_key == "firefox" else "thunderbird"
    fp_id = "org.mozilla.firefox" if app_key == "firefox" else "org.mozilla.Thunderbird"

    if shutil.which("snap"):
        r = run_cmd(["snap", "remove", "--purge", snap_name], check=False)
        if r.returncode == 0:
            removed.append(f"Snap ({snap_name})")
    if shutil.which("flatpak"):
        r = run_cmd(["flatpak", "uninstall", "-y", "--delete-data", fp_id], check=False)
        if r.returncode == 0:
            removed.append(f"Flatpak ({fp_id})")

    if Path("/etc/apt/preferences.d").exists():
        Path(f"/etc/apt/preferences.d/xinux-no-{snap_name}-snap").write_text(
            f"Package: {snap_name}*\nPin: release o=Ubuntu*\nPin-Priority: -1\n",
            encoding="utf-8",
        )
    return ", ".join(removed) if removed else "Nenhuma versão Snap/Flatpak ativa"


def manage_catalog_app(payload: dict) -> str:
    app_id = str(payload.get("app_id", ""))
    mode = str(payload.get("mode", "install"))
    flatpak_id = str(payload.get("flatpak_id", ""))
    user_home = str(payload.get("user_home", ""))
    user_name = str(payload.get("user_name", ""))
    pm = detect_pkg_manager()

    if mode == "install_flatpak":
        if not flatpak_id:
            raise ValueError("Este aplicativo não possui ID Flatpak configurado.")
        if not shutil.which("flatpak"):
            if pm == "deb":
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "flatpak"])
            elif pm == "rpm":
                run_cmd(["dnf", "install", "-y", "flatpak"])
            elif pm == "arch":
                run_cmd(["pacman", "-Sy", "--noconfirm", "flatpak"])
        run_cmd(["flatpak", "remote-add", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"])
        run_cmd(["flatpak", "install", "-y", "flathub", flatpak_id])
        return f"Versão Flatpak ({flatpak_id}) instalada com sucesso via Flathub!"

    if mode == "remove_flatpak":
        if not flatpak_id or not shutil.which("flatpak"):
            raise RuntimeError("Flatpak não está instalado.")
        run_cmd(["flatpak", "uninstall", "-y", flatpak_id])
        return f"Versão Flatpak ({flatpak_id}) removida com sucesso!"

    if mode == "purge_snap_flatpak" and app_id in ("firefox", "thunderbird"):
        res = _purge_mozilla_snap_and_flatpak(app_id)
        return f"Limpeza Snap/Flatpak para {app_id.capitalize()}: {res}."

    if app_id in ("firefox", "thunderbird"):
        if mode == "install":
            _purge_mozilla_snap_and_flatpak(app_id)
            if pm == "deb":
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "wget", "gnupg"], check=False)
                _configure_mozilla_apt_repo()
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "--allow-downgrades", app_id])
                return f"{app_id.capitalize()} .deb oficial da Mozilla instalado!"
            elif pm == "rpm":
                run_cmd(["dnf", "install", "-y", app_id])
                return f"{app_id.capitalize()} nativo instalado via DNF!"
            elif pm == "arch":
                run_cmd(["pacman", "-Sy", "--noconfirm", app_id])
                return f"{app_id.capitalize()} nativo instalado via Pacman!"
        else:
            _purge_mozilla_snap_and_flatpak(app_id)
            if pm == "deb":
                run_cmd(["apt-get", "purge", "-y", app_id], check=False)
                run_cmd(["apt-get", "autoremove", "-y"], check=False)
            elif pm == "rpm":
                run_cmd(["dnf", "remove", "-y", app_id], check=False)
            elif pm == "arch":
                run_cmd(["pacman", "-Rns", "--noconfirm", app_id], check=False)
            return f"{app_id.capitalize()} nativo removido."

    if app_id == "chrome":
        if mode == "install":
            if pm == "deb":
                deb_tmp = "/tmp/google-chrome-stable_current_amd64.deb"
                urllib.request.urlretrieve("https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb", deb_tmp)
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", deb_tmp])
                Path(deb_tmp).unlink(missing_ok=True)
            elif pm == "rpm":
                run_cmd(["dnf", "install", "-y", "https://dl.google.com/linux/direct/google-chrome-stable_current_x86_64.rpm"])
            elif pm == "arch":
                _install_aur_helper_pkg("google-chrome", user_name)
            return "Google Chrome nativo instalado!"
        else:
            if pm == "deb":
                run_cmd(["apt-get", "purge", "-y", "google-chrome-stable"], check=False)
            elif pm == "rpm":
                run_cmd(["dnf", "remove", "-y", "google-chrome-stable"], check=False)
            elif pm == "arch":
                run_cmd(["pacman", "-Rns", "--noconfirm", "google-chrome"], check=False)
            return "Google Chrome nativo removido."

    if app_id == "brave":
        if mode == "install":
            if pm == "deb":
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "curl"], check=False)
                run_cmd(["curl", "-fsSLo", "/usr/share/keyrings/brave-browser-archive-keyring.gpg", "https://brave-browser-apt-release.s3.brave.com/brave-browser-archive-keyring.gpg"])
                Path("/etc/apt/sources.list.d/brave-browser-release.list").write_text(
                    "deb [signed-by=/usr/share/keyrings/brave-browser-archive-keyring.gpg] https://brave-browser-apt-release.s3.brave.com/ stable main\n",
                    encoding="utf-8",
                )
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "brave-browser"])
            elif pm == "rpm":
                run_cmd(["dnf", "install", "-y", "dnf-plugins-core"], check=False)
                run_cmd(["dnf", "config-manager", "--add-repo", "https://brave-browser-rpm-release.s3.brave.com/brave-browser.repo"], check=False)
                run_cmd(["rpm", "--import", "https://brave-browser-rpm-release.s3.brave.com/brave-core.asc"], check=False)
                run_cmd(["dnf", "install", "-y", "brave-browser"])
            elif pm == "arch":
                _install_aur_helper_pkg("brave-bin", user_name)
            return "Brave Browser nativo instalado!"
        else:
            if pm == "deb":
                run_cmd(["apt-get", "purge", "-y", "brave-browser"], check=False)
            elif pm == "rpm":
                run_cmd(["dnf", "remove", "-y", "brave-browser"], check=False)
            elif pm == "arch":
                run_cmd(["pacman", "-Rns", "--noconfirm", "brave-bin"], check=False)
            return "Brave Browser nativo removido."

    if app_id == "edge":
        if mode == "install":
            if pm == "deb":
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "wget", "gpg"], check=False)
                run_cmd(["bash", "-c", "wget -qO- https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor --yes -o /usr/share/keyrings/microsoft-edge.gpg"])
                Path("/etc/apt/sources.list.d/microsoft-edge.list").write_text(
                    "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-edge.gpg] https://packages.microsoft.com/repos/edge stable main\n",
                    encoding="utf-8",
                )
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "microsoft-edge-stable"])
            elif pm == "rpm":
                run_cmd(["rpm", "--import", "https://packages.microsoft.com/keys/microsoft.asc"], check=False)
                run_cmd(["dnf", "config-manager", "--add-repo", "https://packages.microsoft.com/yumrepos/edge"], check=False)
                run_cmd(["dnf", "install", "-y", "microsoft-edge-stable"])
            elif pm == "arch":
                _install_aur_helper_pkg("microsoft-edge-stable-bin", user_name)
            return "Microsoft Edge nativo instalado!"
        else:
            if pm == "deb":
                run_cmd(["apt-get", "purge", "-y", "microsoft-edge-stable"], check=False)
            elif pm == "rpm":
                run_cmd(["dnf", "remove", "-y", "microsoft-edge-stable"], check=False)
            elif pm == "arch":
                run_cmd(["pacman", "-Rns", "--noconfirm", "microsoft-edge-stable-bin"], check=False)
            return "Microsoft Edge nativo removido."

    if app_id == "epic_games":
        home_p = Path(user_home) if user_home else Path("/root")
        local_bin = home_p / ".local/bin"
        local_apps = home_p / ".local/share/applications"
        appimage_dest = local_bin / "EpicGamesLauncher.AppImage"
        desktop_dest = local_apps / "epic-games-launcher.desktop"

        if mode == "install":
            if pm == "deb":
                deb_tmp = "/tmp/EpicGamesLauncher-x86_64.deb"
                urllib.request.urlretrieve(EPIC_DEB_URL, deb_tmp)
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", deb_tmp])
                Path(deb_tmp).unlink(missing_ok=True)
                return "Epic Games Launcher (.deb oficial Preview) instalado!"
            else:
                local_bin.mkdir(parents=True, exist_ok=True)
                local_apps.mkdir(parents=True, exist_ok=True)
                urllib.request.urlretrieve(EPIC_APPIMAGE_URL, str(appimage_dest))
                os.chmod(appimage_dest, 0o755)
                desktop_dest.write_text(
                    f"[Desktop Entry]\nName=Epic Games Launcher\nExec={appimage_dest}\nIcon=applications-games\nType=Application\nCategories=Game;\n",
                    encoding="utf-8",
                )
                if user_name and user_name != "root":
                    run_cmd(["chown", "-R", f"{user_name}:{user_name}", str(local_bin), str(local_apps)], check=False)
                return "Epic Games Launcher (AppImage oficial Preview) instalado!"
        else:
            if pm == "deb":
                run_cmd(["apt-get", "purge", "-y", "epicgameslauncher", "epic-games-launcher", "epicgames-launcher"], check=False)
                run_cmd(["apt-get", "autoremove", "-y"], check=False)
            appimage_dest.unlink(missing_ok=True)
            desktop_dest.unlink(missing_ok=True)
            return "Epic Games Launcher removido."

    if app_id == "webapp_o365":
        return _manage_office_webapps(mode, pm_hint=detect_pkg_manager(), user_home=user_home, user_name=user_name)

    if app_id == "linuxtoys":
        if mode == "install":
            res = _run_as_target_user(user_name, ["bash", "-c", "curl -fsSL https://linux.toys/install.sh | bash"])
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or "Falha ao executar instalador do Linux Toys.")
            return "Linux Toys instalado com sucesso!"
        else:
            home_p = Path(user_home) if user_home else Path("/root")
            shutil.rmtree(home_p / ".local/share/linuxtoys", ignore_errors=True)
            (home_p / ".local/bin/linuxtoys").unlink(missing_ok=True)
            (home_p / ".local/share/applications/linuxtoys.desktop").unlink(missing_ok=True)
            return "Linux Toys removido."

    native_pkg_map: dict[str, dict[str, list[str]]] = {
        "vlc": {
            "deb": ["vlc", "libavcodec-extra", "gstreamer1.0-libav", "gstreamer1.0-plugins-bad", "gstreamer1.0-plugins-ugly"],
            "rpm": ["vlc", "gstreamer1-plugins-bad-free", "gstreamer1-plugins-ugly-free", "ffmpeg-free"],
            "arch": ["vlc", "gst-libav", "gst-plugins-bad", "gst-plugins-ugly", "ffmpeg"],
        },
        "gimp": {"deb": ["gimp"], "rpm": ["gimp"], "arch": ["gimp"]},
        "inkscape": {"deb": ["inkscape"], "rpm": ["inkscape"], "arch": ["inkscape"]},
        "kdenlive": {"deb": ["kdenlive"], "rpm": ["kdenlive"], "arch": ["kdenlive"]},
        "audacity": {"deb": ["audacity"], "rpm": ["audacity"], "arch": ["audacity"]},
        "audacious": {"deb": ["audacious", "audacious-plugins"], "rpm": ["audacious"], "arch": ["audacious"]},
        "steam": {"deb": ["steam-installer"], "rpm": ["steam"], "arch": ["steam"]},
        "heroic": {"deb": ["heroic"], "rpm": ["heroic-games-launcher-bin"], "arch": ["heroic-games-launcher-bin"]},
        "libreoffice": {"deb": ["libreoffice", "libreoffice-l10n-pt-br"], "rpm": ["libreoffice", "libreoffice-langpack-pt-BR"], "arch": ["libreoffice-fresh", "libreoffice-fresh-pt-br"]},
        "onlyoffice": {"deb": ["onlyoffice-desktopeditors"], "rpm": ["onlyoffice-desktopeditors"], "arch": ["onlyoffice-bin"]},
        "bitwarden": {"deb": ["bitwarden"], "rpm": ["bitwarden"], "arch": ["bitwarden"]},
        "zapzap": {"deb": ["zapzap"], "rpm": ["zapzap"], "arch": ["zapzap"]},
        "fedy": {"rpm": ["fedy"]},
        "evolution": {"deb": ["evolution"], "rpm": ["evolution"], "arch": ["evolution"]},
        "kmail": {"deb": ["kmail"], "rpm": ["kmail"], "arch": ["kmail"]},
        "vscode": {"deb": ["code"], "rpm": ["code"], "arch": ["visual-studio-code-bin"]},
        "github_desktop": {"deb": ["github-desktop"], "rpm": ["github-desktop"], "arch": ["github-desktop-bin"]},
        "gparted": {"deb": ["gparted"], "rpm": ["gparted"], "arch": ["gparted"]},
        "flameshot": {"deb": ["flameshot"], "rpm": ["flameshot"], "arch": ["flameshot"]},
    }

    if app_id in native_pkg_map:
        pkgs = native_pkg_map[app_id].get(pm, [])
        if mode == "install":
            if app_id == "steam" and pm == "deb":
                run_cmd(["dpkg", "--add-architecture", "i386"], check=False)
            if app_id == "vscode" and pm == "deb":
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "wget", "gpg"], check=False)
                run_cmd(["bash", "-c", "wget -qO- https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor --yes -o /usr/share/keyrings/packages.microsoft.gpg"])
                Path("/etc/apt/sources.list.d/vscode.list").write_text(
                    "deb [arch=amd64 signed-by=/usr/share/keyrings/packages.microsoft.gpg] https://packages.microsoft.com/repos/code stable main\n",
                    encoding="utf-8",
                )
            elif app_id == "vscode" and pm == "rpm":
                run_cmd(["rpm", "--import", "https://packages.microsoft.com/keys/microsoft.asc"], check=False)
                Path("/etc/yum.repos.d/vscode.repo").write_text(
                    "[code]\nname=Visual Studio Code\nbaseurl=https://packages.microsoft.com/yumrepos/vscode\nenabled=1\ngpgcheck=1\ngpgkey=https://packages.microsoft.com/keys/microsoft.asc\n",
                    encoding="utf-8",
                )

            if pm == "deb" and pkgs:
                run_cmd(["apt-get", "update"])
                res = run_cmd(["apt-get", "install", "-y", *pkgs], check=False)
                if res.returncode != 0:
                    raise RuntimeError(f"Pacote nativo indisponível no APT para '{app_id}'. Utilize o botão 'Instalar Flatpak' ao lado.")
            elif pm == "rpm" and pkgs:
                res = run_cmd(["dnf", "install", "-y", *pkgs], check=False)
                if res.returncode != 0:
                    raise RuntimeError(f"Pacote nativo indisponível no DNF para '{app_id}'. Utilize o botão 'Instalar Flatpak' ao lado.")
            elif pm == "arch" and pkgs:
                aur_only = {"onlyoffice-bin", "visual-studio-code-bin", "github-desktop-bin", "heroic-games-launcher-bin"}
                if any(p in aur_only for p in pkgs):
                    for p in pkgs:
                        _install_aur_helper_pkg(p, user_name)
                else:
                    run_cmd(["pacman", "-Sy", "--noconfirm", *pkgs])
            else:
                raise RuntimeError("Gerenciador de pacotes não suportado para este app.")
            return f"Aplicativo '{app_id}' ({pm.upper()}) instalado com sucesso!"
        else:
            if pm == "deb" and pkgs:
                run_cmd(["apt-get", "purge", "-y", *pkgs], check=False)
                run_cmd(["apt-get", "autoremove", "-y"], check=False)
            elif pm == "rpm" and pkgs:
                run_cmd(["dnf", "remove", "-y", *pkgs], check=False)
            elif pm == "arch" and pkgs:
                run_cmd(["pacman", "-Rns", "--noconfirm", *pkgs], check=False)
            return f"Aplicativo '{app_id}' ({pm.upper()}) removido."

    raise ValueError(f"Aplicativo desconhecido: {app_id}")


# --- 7. FERRAMENTAS DO MONITOR (GNOME RESOURCES / DISKS / KDE PARTITION) ---
def manage_monitor_tool(payload: dict) -> str:
    tool_id = str(payload.get("tool_id", ""))
    mode = str(payload.get("mode", "install"))
    flatpak_id = str(payload.get("flatpak_id", ""))
    pm = detect_pkg_manager()

    if mode == "install_flatpak":
        if not flatpak_id:
            raise ValueError("Ferramenta sem pacote Flatpak.")
        if not shutil.which("flatpak"):
            if pm == "deb":
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "flatpak"])
            elif pm == "rpm":
                run_cmd(["dnf", "install", "-y", "flatpak"])
            elif pm == "arch":
                run_cmd(["pacman", "-Sy", "--noconfirm", "flatpak"])
        run_cmd(["flatpak", "remote-add", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"])
        run_cmd(["flatpak", "install", "-y", "flathub", flatpak_id])
        return f"Ferramenta instalada via Flatpak ({flatpak_id})!"

    if mode == "remove_flatpak":
        run_cmd(["flatpak", "uninstall", "-y", flatpak_id], check=False)
        return f"Ferramenta Flatpak ({flatpak_id}) removida."

    pkg_map = {
        "gnome_resources": {"deb": ["gnome-system-monitor"], "rpm": ["resources"], "arch": ["resources"]},
        "gnome_disks": {"deb": ["gnome-disk-utility"], "rpm": ["gnome-disk-utility"], "arch": ["gnome-disk-utility"]},
        "kde_partitionmanager": {"deb": ["partitionmanager"], "rpm": ["kde-partitionmanager"], "arch": ["partitionmanager"]},
        "baobab": {"deb": ["baobab"], "rpm": ["baobab"], "arch": ["baobab"]},
        "filelight": {"deb": ["filelight"], "rpm": ["filelight"], "arch": ["filelight"]},
    }
    pkgs = pkg_map.get(tool_id, {}).get(pm, [])
    if not pkgs:
        raise RuntimeError(f"Pacote nativo indisponível para {tool_id} ({pm}). Use a opção Flatpak.")

    if mode == "install":
        if pm == "deb":
            run_cmd(["apt-get", "update"])
            run_cmd(["apt-get", "install", "-y", *pkgs])
        elif pm == "rpm":
            run_cmd(["dnf", "install", "-y", *pkgs])
        elif pm == "arch":
            run_cmd(["pacman", "-Sy", "--noconfirm", *pkgs])
        return f"Ferramenta ({', '.join(pkgs)}) instalada com sucesso!"
    else:
        if pm == "deb":
            run_cmd(["apt-get", "purge", "-y", *pkgs], check=False)
        elif pm == "rpm":
            run_cmd(["dnf", "remove", "-y", *pkgs], check=False)
        elif pm == "arch":
            run_cmd(["pacman", "-Rns", "--noconfirm", *pkgs], check=False)
        return f"Ferramenta ({', '.join(pkgs)}) removida."


# --- 8. DRIVERS GPU PARA IA (NVIDIA CUDA / AMD ROCM / INTEL) + OVERRIDE ROCM ---
def manage_rocm_override(payload: dict) -> str:
    """Ativa ou desativa HSA_OVERRIDE_GFX_VERSION=10.3.0 em /etc/environment e no systemd."""
    enable = bool(payload.get("enable", True))
    gfx_val = str(payload.get("gfx_version", "10.3.0")).strip() or "10.3.0"
    env_file = Path("/etc/environment")

    lines = env_file.read_text(encoding="utf-8", errors="ignore").splitlines() if env_file.exists() else []
    filtered = [ln for ln in lines if not ln.strip().startswith("HSA_OVERRIDE_GFX_VERSION=")]

    if enable:
        filtered.append(f'HSA_OVERRIDE_GFX_VERSION="{gfx_val}"')
        env_file.write_text("\n".join(filtered) + "\n", encoding="utf-8")
        if shutil.which("systemctl"):
            run_cmd(["systemctl", "set-environment", f"HSA_OVERRIDE_GFX_VERSION={gfx_val}"], check=False)
        return (
            f"Override ROCm ativado (HSA_OVERRIDE_GFX_VERSION={gfx_val} em /etc/environment). "
            "Reinicie a sessão (logout/login) ou reinicie o serviço Ollama para aplicar."
        )
    else:
        env_file.write_text("\n".join(filtered) + ("\n" if filtered else ""), encoding="utf-8")
        if shutil.which("systemctl"):
            run_cmd(["systemctl", "unset-environment", "HSA_OVERRIDE_GFX_VERSION"], check=False)
        return "Override ROCm (HSA_OVERRIDE_GFX_VERSION) removido de /etc/environment."


def _ensure_ubuntu_universe() -> None:
    """Garante o componente universe ativo tanto no ubuntu.sources (DEB822) quanto no sources.list."""
    deb822 = Path("/etc/apt/sources.list.d/ubuntu.sources")
    if deb822.exists():
        txt = deb822.read_text(encoding="utf-8", errors="ignore")
        new_lines = []
        changed = False
        for line in txt.splitlines():
            if line.startswith("Components:") and "universe" not in line.split():
                line = line.rstrip() + " universe"
                changed = True
            new_lines.append(line)
        if changed:
            deb822.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    elif shutil.which("add-apt-repository"):
        run_cmd(["add-apt-repository", "-y", "universe"], check=False)


def _configure_amd_rocm_repo() -> bool:
    """Adiciona o repositório oficial repo.radeon.com usando uma suite LTS compatível (noble)."""
    os_rel = Path("/etc/os-release")
    codename = ""
    if os_rel.exists():
        for line in os_rel.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("VERSION_CODENAME="):
                codename = line.split("=", 1)[1].strip().strip('"').lower()
                break

    supported_lts = {"noble", "jammy"}
    target_suite = codename if codename in supported_lts else "noble"

    keyrings = Path("/etc/apt/keyrings")
    keyrings.mkdir(parents=True, exist_ok=True)
    gpg_file = keyrings / "rocm.gpg"
    rocm_list = Path("/etc/apt/sources.list.d/rocm.list")
    rocm_pin = Path("/etc/apt/preferences.d/rocm-pin-600")

    run_cmd(["apt-get", "install", "-y", "wget", "gnupg", "ca-certificates"], check=False)
    res_key = run_cmd([
        "bash", "-c",
        f"wget -q -O - https://repo.radeon.com/rocm/rocm.gpg.key | gpg --dearmor --yes -o {gpg_file}",
    ], check=False)
    if res_key.returncode != 0 or not gpg_file.exists():
        return False

    os.chmod(gpg_file, 0o644)
    rocm_list.write_text(
        f"deb [arch=amd64 signed-by={gpg_file}] https://repo.radeon.com/rocm/apt/latest {target_suite} main\n",
        encoding="utf-8",
    )
    rocm_pin.write_text(
        "Package: *\nPin: release o=repo.radeon.com\nPin-Priority: 600\n",
        encoding="utf-8",
    )
    upd = run_cmd(["apt-get", "update"], check=False)
    if not _apt_has("rocminfo"):
        rocm_list.unlink(missing_ok=True)
        rocm_pin.unlink(missing_ok=True)
        run_cmd(["apt-get", "update"], check=False)
        return False
    return upd.returncode == 0


def manage_ai_gpu_driver(payload: dict) -> str:
    vendor = str(payload.get("vendor", "")).upper()
    distro = str(payload.get("distro", "ubuntu")).lower()
    user_name = str(payload.get("user_name", ""))

    if vendor == "NVIDIA":
        if distro == "ubuntu":
            run_cmd(["apt-get", "update"])
            run_cmd(["apt-get", "install", "-y", "ubuntu-drivers-common"], check=False)
            if shutil.which("ubuntu-drivers"):
                run_cmd(["ubuntu-drivers", "autoinstall"], check=False)
            run_cmd(["apt-get", "install", "-y", "nvidia-cuda-toolkit"], check=False)
            return "Driver proprietário NVIDIA + CUDA Toolkit instalados para Ubuntu/Debian! Reinicie para ativar."
        elif distro == "fedora":
            fedora_ver = subprocess.run(["rpm", "-E", "%fedora"], text=True, capture_output=True).stdout.strip()
            if fedora_ver:
                run_cmd([
                    "dnf", "install", "-y",
                    f"https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-{fedora_ver}.noarch.rpm",
                    f"https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-{fedora_ver}.noarch.rpm",
                ], check=False)
            run_cmd(["dnf", "install", "-y", "akmod-nvidia", "xorg-x11-drv-nvidia-cuda"])
            return "Driver proprietário NVIDIA + suporte CUDA instalados no Fedora/RHEL! Aguarde 2 min pelo akmod e reinicie."
        elif distro == "suse":
            run_cmd(["zypper", "--non-interactive", "addrepo", "-f", "https://download.nvidia.com/opensuse/tumbleweed", "NVIDIA"], check=False)
            run_cmd(["zypper", "--non-interactive", "--gpg-auto-import-keys", "refresh"], check=False)
            run_cmd(["zypper", "--non-interactive", "install", "--auto-agree-with-licenses", "nvidia-driver-G06-kmp-default", "nvidia-compute-G06"], check=False)
            return "Driver proprietário NVIDIA + Compute instalados no openSUSE/SUSE! Reinicie o sistema."
        elif distro in ("cachyos", "arch"):
            if shutil.which("chwd"):
                run_cmd(["chwd", "-a", "pci", "nonfree", "0300"], check=False)
            run_cmd(["pacman", "-Sy", "--noconfirm", "nvidia-dkms", "nvidia-utils", "cuda"], check=False)
            return "Driver proprietário NVIDIA + CUDA instalados no CachyOS/Arch! Reinicie o sistema."

    if vendor == "AMD":
        notes: list[str] = []
        if distro == "ubuntu":
            _ensure_ubuntu_universe()
            upd = run_cmd(["apt-get", "update"], check=False)
            if upd.returncode != 0:
                notes.append("aviso no apt-get update (verifique repositórios de terceiros)")

            if not _apt_has("rocminfo"):
                log_step("rocminfo ausente nos repositórios padrão; adicionando repo.radeon.com (suite noble)...")
                if _configure_amd_rocm_repo():
                    notes.append("repositório oficial AMD ROCm (noble) adicionado")
                else:
                    notes.append("repo.radeon.com não disponível para esta versão")

            wanted = ["rocminfo", "rocm-smi", "rocm-smi-lib", "mesa-vulkan-drivers", "libhsa-runtime64-1"]
            if _apt_has("rocm-hip-runtime"):
                wanted.append("rocm-hip-runtime")
            hip_libs = sorted(
                _apt_names_matching(r"^libamdhip64-[0-9]+$"),
                key=lambda n: int(n.rsplit("-", 1)[1]),
            )
            if hip_libs:
                wanted.append(hip_libs[-1])

            _installed, missing = _apt_install_available(wanted)
            real_missing = [
                m for m in missing
                if m not in ("rocm-smi", "rocm-smi-lib")
                or not any(x in _installed for x in ("rocm-smi", "rocm-smi-lib"))
            ]
            if real_missing:
                notes.append(f"indisponíveis: {', '.join(real_missing)}")
        elif distro == "fedora":
            _run_must(["dnf", "install", "-y", "rocminfo", "rocm-hip", "rocm-opencl", "rocm-smi", "mesa-vulkan-drivers"], "dnf install ROCm")
        elif distro == "suse":
            _run_must(["zypper", "--non-interactive", "install", "rocminfo", "rocm-hip", "Mesa-vulkan-drivers"], "zypper install ROCm")
        elif distro in ("cachyos", "arch"):
            _run_must(["pacman", "-Sy", "--noconfirm", "rocm-hip-runtime", "rocminfo", "vulkan-radeon"], "pacman install ROCm")

        if user_name and user_name != "root":
            run_cmd(["usermod", "-aG", "render,video", user_name], check=False)

        has_rocm = any(shutil.which(b) for b in ("rocminfo", "rocm-smi")) or any(Path("/opt").glob("rocm*/bin/rocminfo"))
        if not has_rocm:
            raise RuntimeError("Nenhum componente ROCm foi instalado (rocminfo ausente após a instalação). " + " ".join(notes))
        extra = f" ({'; '.join(notes)})" if notes else ""
        return f"Stack AMD ROCm / HIP instalado{extra}. Faça logout/login para ativar os grupos render/video."

    if vendor == "INTEL":
        if distro == "ubuntu":
            run_cmd(["apt-get", "update"])
            run_cmd(["apt-get", "install", "-y", "intel-opencl-icd", "intel-level-zero-gpu", "level-zero", "clinfo", "intel-media-va-driver-non-free"], check=False)
        elif distro == "fedora":
            run_cmd(["dnf", "install", "-y", "intel-compute-runtime", "oneapi-level-zero", "clinfo", "intel-media-driver"], check=False)
        elif distro == "suse":
            run_cmd(["zypper", "--non-interactive", "install", "intel-opencl", "level-zero", "clinfo"], check=False)
        elif distro in ("cachyos", "arch"):
            run_cmd(["pacman", "-Sy", "--noconfirm", "intel-compute-runtime", "level-zero-loader", "clinfo", "intel-media-driver"], check=False)
        if user_name and user_name != "root":
            run_cmd(["usermod", "-aG", "render,video", user_name], check=False)
        return "Drivers proprietários/Compute Runtime Intel (Level Zero + OpenCL) instalados!"

    raise ValueError(f"Fabricante de GPU não suportado: {vendor}")


GPT4ALL_INSTALLER_URL = "https://gpt4all.io/installers/gpt4all-installer-linux.run"


def _download_file(url: str, dest: str, min_bytes: int = 1_000_000) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Xinux"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as out:
            shutil.copyfileobj(resp, out)
    except Exception as exc:
        raise RuntimeError(f"Não foi possível baixar {url}: {exc}") from exc
    if Path(dest).stat().st_size < min_bytes:
        raise RuntimeError(f"Download de {url} veio incompleto (arquivo muito pequeno).")


def _install_qt_runtime_deps(pm: str) -> None:
    """Bibliotecas que o Qt (usado pelo GPT4All) precisa para abrir a janela."""
    if pm == "deb":
        run_cmd(["apt-get", "update"], check=False)
        _apt_install_available([
            "libxcb-cursor0", "libxkbcommon-x11-0", "libxcb-xinerama0", "libxcb-icccm4",
            "libxcb-image0", "libxcb-keysyms1", "libxcb-render-util0", "libxcb-xkb1",
            "libxcb-shape0", "libgl1", "libvulkan1", "libfontconfig1",
        ])
    elif pm == "rpm":
        run_cmd(["dnf", "install", "-y", "xcb-util-cursor", "xcb-util-wm", "xcb-util-image",
                 "xcb-util-keysyms", "xcb-util-renderutil", "libxkbcommon-x11", "mesa-libGL"], check=False)
    elif pm == "arch":
        run_cmd(["pacman", "-Sy", "--noconfirm", "xcb-util-cursor", "xcb-util-wm", "xcb-util-image",
                 "xcb-util-keysyms", "xcb-util-renderutil", "libxkbcommon-x11"], check=False)


def _manage_gpt4all(mode: str, pm: str, user_name: str, home_p: Path) -> str:
    install_dir = home_p / "gpt4all"
    chat_bin = install_dir / "bin" / "chat"
    desktop_file = home_p / ".local/share/applications/gpt4all.desktop"

    if mode != "install_local":
        shutil.rmtree(install_dir, ignore_errors=True)
        desktop_file.unlink(missing_ok=True)
        return "GPT4All local removido (seus modelos em ~/.local/share/nomic.ai foram mantidos)."

    _install_qt_runtime_deps(pm)

    fd, run_tmp = tempfile.mkstemp(prefix="xinux-gpt4all-", suffix=".run")
    os.close(fd)
    try:
        log_step("Baixando instalador oficial do GPT4All...")
        _download_file(GPT4ALL_INSTALLER_URL, run_tmp)
        os.chmod(run_tmp, 0o755)

        env = {
            "QT_QPA_PLATFORM": "minimal",
            "HOME": str(home_p),
            "XDG_RUNTIME_DIR": f"/run/user/{os.getuid() if not user_name or user_name == 'root' else _uid_of(user_name)}",
        }
        res = _run_as_target_user(
            user_name,
            [run_tmp, "--root", str(install_dir), "--accept-licenses",
             "--default-answer", "--confirm-command", "install"],
            env=env,
            timeout=1800,
        )
    finally:
        Path(run_tmp).unlink(missing_ok=True)

    if not chat_bin.exists():
        raise RuntimeError(
            f"O instalador do GPT4All terminou sem criar {chat_bin} (código {res.returncode}). "
            f"Detalhes: {_tail(res) or 'sem saída'}. Alternativa: use o botão Flatpak."
        )

    icon = next(iter(sorted(install_dir.glob("*.png"))), None) or next(iter(sorted(install_dir.rglob("gpt4all*.png"))), None)
    desktop_file.parent.mkdir(parents=True, exist_ok=True)
    desktop_file.write_text(
        "[Desktop Entry]\n"
        "Name=GPT4All\n"
        "Comment=Chat com LLMs locais e LocalDocs (instalado pelo Xinux)\n"
        f"Exec={chat_bin}\n"
        f"Icon={icon if icon else 'applications-science'}\n"
        "Terminal=false\n"
        "Type=Application\n"
        "Categories=Utility;\n"
        "StartupWMClass=chat\n",
        encoding="utf-8",
    )
    if user_name and user_name != "root":
        run_cmd(["chown", "-R", f"{user_name}:{user_name}", str(desktop_file.parent), str(install_dir)], check=False)
    return f"GPT4All instalado em {install_dir} e atalho criado no menu de aplicativos!"


def _uid_of(user_name: str) -> int:
    import pwd
    try:
        return pwd.getpwnam(user_name).pw_uid
    except KeyError:
        return os.getuid()


# --- WEBAPPS MICROSOFT 365 ---
OFFICE_WEBAPPS: list[tuple[str, str, str, str, str]] = [
    ("m365", "Microsoft 365", "https://m365.cloud.microsoft/", "#D83B01",
     '<path d="M40.5 14 20 21.6v20.8l7-2.2V24.6l13.5-3.6v22.4L20 42.4 40.5 50l9.5-2.8V16.8z" fill="#fff"/>'),
    ("word", "Word", "https://word.cloud.microsoft/", "#185ABD",
     '<path d="M16 20l8 26 8-18 8 18 8-26" fill="none" stroke="#fff" stroke-width="5.5" stroke-linejoin="round" stroke-linecap="round"/>'),
    ("excel", "Excel", "https://excel.cloud.microsoft/", "#107C41",
     '<path d="M20 18l24 28M44 18L20 46" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round"/>'),
    ("powerpoint", "PowerPoint", "https://powerpoint.cloud.microsoft/", "#C43E1C",
     '<path d="M24 48V16h11a10 10 0 0 1 0 20H24" fill="none" stroke="#fff" stroke-width="6" stroke-linejoin="round" stroke-linecap="round"/>'),
    ("outlook", "Outlook", "https://outlook.cloud.microsoft/", "#0F6CBD",
     '<rect x="14" y="20" width="36" height="26" rx="3" fill="none" stroke="#fff" stroke-width="5"/><path d="M16 24l16 12 16-12" fill="none" stroke="#fff" stroke-width="5" stroke-linejoin="round"/>'),
    ("onenote", "OneNote", "https://onenote.cloud.microsoft/", "#7719AA",
     '<path d="M22 48V16l20 32V16" fill="none" stroke="#fff" stroke-width="6" stroke-linejoin="round" stroke-linecap="round"/>'),
    ("onedrive", "OneDrive", "https://onedrive.cloud.microsoft/", "#0364B8",
     '<path d="M20 44a9 9 0 0 1 1-18 12 12 0 0 1 23-2 10 10 0 0 1 1 20z" fill="#fff"/>'),
    ("teams", "Teams", "https://teams.cloud.microsoft/", "#5059C9",
     '<path d="M18 22h28M32 22v26" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round"/>'),
]

_CHROMIUM_BINARIES = [
    "google-chrome-stable", "google-chrome", "brave-browser", "microsoft-edge-stable", "microsoft-edge",
    "chromium", "chromium-browser", "vivaldi", "vivaldi-stable",
]
_CHROMIUM_EXTRA_PATHS = ["/snap/bin/chromium", "/usr/bin/chromium", "/usr/lib/chromium/chromium", "/opt/brave.com/brave/brave-browser"]
_CHROMIUM_FLATPAKS = ["org.chromium.Chromium", "com.google.Chrome", "com.brave.Browser", "com.microsoft.Edge", "com.vivaldi.Vivaldi"]


def _find_chromium_exec() -> list[str] | None:
    for b in _CHROMIUM_BINARIES:
        found = shutil.which(b)
        if found:
            return [b]
    for path in _CHROMIUM_EXTRA_PATHS:
        if Path(path).exists():
            return [path]
    if shutil.which("flatpak"):
        res = subprocess.run(["flatpak", "list", "--app", "--columns=application"], text=True, capture_output=True)
        installed = set(res.stdout.split())
        for fid in _CHROMIUM_FLATPAKS:
            if fid in installed:
                return ["flatpak", "run", fid]
    return None


def _ensure_chromium(pm: str) -> list[str]:
    found = _find_chromium_exec()
    if found:
        return found

    log_step("Nenhum navegador Chromium encontrado: instalando o Chromium...")
    os_id = ""
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if line.startswith("ID="):
                os_id = line.split("=", 1)[1].strip().strip('"').lower()
    except OSError:
        pass

    try:
        if pm == "deb":
            run_cmd(["apt-get", "update"], check=False)
            pkg = "chromium-browser" if os_id == "ubuntu" else "chromium"
            _run_must(["apt-get", "install", "-y", pkg], f"apt-get install {pkg}")
        elif pm == "rpm":
            _run_must(["dnf", "install", "-y", "chromium"], "dnf install chromium")
        elif pm == "arch":
            _run_must(["pacman", "-Sy", "--noconfirm", "chromium"], "pacman install chromium")
    except RuntimeError as exc:
        log_step(f"Instalação nativa do Chromium falhou ({exc}); tentando Flatpak...")

    found = _find_chromium_exec()
    if found:
        return found

    if not shutil.which("flatpak"):
        if pm == "deb":
            run_cmd(["apt-get", "install", "-y", "flatpak"], check=False)
        elif pm == "rpm":
            run_cmd(["dnf", "install", "-y", "flatpak"], check=False)
        elif pm == "arch":
            run_cmd(["pacman", "-Sy", "--noconfirm", "flatpak"], check=False)
    if shutil.which("flatpak"):
        run_cmd(["flatpak", "remote-add", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"], check=False)
        _run_must(["flatpak", "install", "-y", "flathub", "org.chromium.Chromium"], "flatpak install org.chromium.Chromium")
        found = _find_chromium_exec()
        if found:
            return found
    raise RuntimeError("Não foi possível instalar um navegador Chromium (necessário para criar os WebApps).")


def _office_icon_svg(color: str, glyph: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        f'<rect width="64" height="64" rx="14" fill="{color}"/>{glyph}</svg>\n'
    )


def _manage_office_webapps(mode: str, pm_hint: str, user_home: str, user_name: str) -> str:
    home_p = Path(user_home) if user_home else Path("/root")
    local_apps = home_p / ".local/share/applications"
    local_icons = home_p / ".local/share/icons/hicolor/scalable/apps"
    legacy_desktop = local_apps / "xinux-o365.desktop"
    legacy_icon = local_icons / "xinux-office365.svg"

    def desktop_path(key: str) -> Path:
        return local_apps / f"xinux-office-{key}.desktop"

    def icon_path(key: str) -> Path:
        return local_icons / f"xinux-office-{key}.svg"

    if mode != "install":
        for key, *_ in OFFICE_WEBAPPS:
            desktop_path(key).unlink(missing_ok=True)
            icon_path(key).unlink(missing_ok=True)
        legacy_desktop.unlink(missing_ok=True)
        legacy_icon.unlink(missing_ok=True)
        if shutil.which("update-desktop-database"):
            run_cmd(["update-desktop-database", str(local_apps)], check=False)
        return "WebApps do Microsoft 365 removidos."

    browser = _ensure_chromium(pm_hint)
    local_apps.mkdir(parents=True, exist_ok=True)
    local_icons.mkdir(parents=True, exist_ok=True)

    exec_prefix = " ".join(browser)
    for key, name, url, color, glyph in OFFICE_WEBAPPS:
        icon_path(key).write_text(_office_icon_svg(color, glyph), encoding="utf-8")
        wm_class = f"XinuxOffice-{key}"
        desktop_path(key).write_text(
            "[Desktop Entry]\n"
            "Version=1.0\n"
            "Type=Application\n"
            f"Name={name} (Microsoft 365)\n"
            f"GenericName={name} Web\n"
            f"Comment={name} em janela própria (WebApp Chromium criado pelo Xinux)\n"
            f"Exec={exec_prefix} --app={url} --class={wm_class}\n"
            f"Icon={icon_path(key)}\n"
            "Terminal=false\n"
            "Categories=Office;\n"
            f"StartupWMClass={wm_class}\n"
            "StartupNotify=true\n",
            encoding="utf-8",
        )

    legacy_desktop.unlink(missing_ok=True)
    legacy_icon.unlink(missing_ok=True)

    if user_name and user_name != "root":
        run_cmd(["chown", "-R", f"{user_name}:{user_name}", str(local_apps), str(local_icons)], check=False)
        _run_as_target_user(user_name, ["gtk-update-icon-cache", "-f", "-t", str(home_p / ".local/share/icons/hicolor")])
    if shutil.which("update-desktop-database"):
        _run_as_target_user(user_name, ["update-desktop-database", str(local_apps)])
    return f"{len(OFFICE_WEBAPPS)} WebApps Microsoft 365 criados (Word, Excel, PowerPoint, Outlook, OneNote, OneDrive, Teams) usando {browser[0] if len(browser)==1 else browser[-1]}!"


# --- 9. INSTALAÇÃO DE IAs LOCAIS ---
def manage_ai_app(payload: dict) -> str:
    app_id = str(payload.get("app_id", ""))
    mode = str(payload.get("mode", "install_local"))
    flatpak_id = str(payload.get("flatpak_id", ""))
    snap_name = str(payload.get("snap_name", ""))
    user_home = str(payload.get("user_home", ""))
    user_name = str(payload.get("user_name", ""))
    pm = detect_pkg_manager()
    home_p = Path(user_home) if user_home else Path("/root")

    if mode == "install_flatpak":
        if not shutil.which("flatpak"):
            if pm == "deb":
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "flatpak"])
            elif pm == "rpm":
                run_cmd(["dnf", "install", "-y", "flatpak"])
            elif pm == "arch":
                run_cmd(["pacman", "-Sy", "--noconfirm", "flatpak"])
        run_cmd(["flatpak", "remote-add", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"])
        run_cmd(["flatpak", "install", "-y", "flathub", flatpak_id])
        return f"IA instalada via Flatpak ({flatpak_id})!"

    if mode == "remove_flatpak":
        run_cmd(["flatpak", "uninstall", "-y", flatpak_id], check=False)
        return f"IA Flatpak ({flatpak_id}) removida."

    if mode == "install_snap":
        if not shutil.which("snap"):
            if pm == "deb":
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", "snapd"])
            elif pm == "rpm":
                run_cmd(["dnf", "install", "-y", "snapd"])
                run_cmd(["ln", "-sf", "/var/lib/snapd/snap", "/snap"], check=False)
        run_cmd(["systemctl", "enable", "--now", "snapd.socket"], check=False)
        run_cmd(["snap", "install", snap_name])
        return f"IA instalada via Snap ({snap_name})!"

    if mode == "remove_snap":
        run_cmd(["snap", "remove", "--purge", snap_name], check=False)
        return f"IA Snap ({snap_name}) removida."

    if app_id == "lm_studio":
        if mode == "install_local":
            res = _run_as_target_user(user_name, ["bash", "-c", "curl -fsSL https://lmstudio.ai/install.sh | bash"])
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or "Falha no instalador oficial do LM Studio.")
            return "LM Studio & Bionic instalados localmente com sucesso!"
        else:
            shutil.rmtree(home_p / ".lmstudio", ignore_errors=True)
            (home_p / ".local/bin/LM-Studio.AppImage").unlink(missing_ok=True)
            return "LM Studio local removido."

    if app_id == "ollama":
        if mode == "install_local":
            run_cmd(["bash", "-c", "curl -fsSL https://ollama.com/install.sh | sh"])
            run_cmd(["systemctl", "enable", "--now", "ollama"], check=False)
            return "Ollama instalado localmente e serviço ativo em http://localhost:11434!"
        else:
            run_cmd(["systemctl", "disable", "--now", "ollama"], check=False)
            Path("/usr/local/bin/ollama").unlink(missing_ok=True)
            Path("/etc/systemd/system/ollama.service").unlink(missing_ok=True)
            return "Ollama local removido."

    if app_id == "jan_ai":
        if mode == "install_local":
            if pm == "deb":
                deb_tmp = "/tmp/jan-linux-amd64.deb"
                urllib.request.urlretrieve("https://github.com/janhq/jan/releases/latest/download/jan-linux-amd64.deb", deb_tmp)
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", deb_tmp])
                Path(deb_tmp).unlink(missing_ok=True)
                return "Jan.ai (.deb oficial) instalado com sucesso!"
            else:
                local_bin = home_p / ".local/bin"
                local_bin.mkdir(parents=True, exist_ok=True)
                dest = local_bin / "Jan.AppImage"
                urllib.request.urlretrieve("https://github.com/janhq/jan/releases/latest/download/jan-linux-x86_64.AppImage", str(dest))
                os.chmod(dest, 0o755)
                return f"Jan.ai AppImage salvo em {dest}!"
        else:
            if pm == "deb":
                run_cmd(["apt-get", "purge", "-y", "jan"], check=False)
            (home_p / ".local/bin/Jan.AppImage").unlink(missing_ok=True)
            return "Jan.ai local removido."

    if app_id == "myna_ai":
        if mode == "install_local":
            if pm != "deb":
                raise RuntimeError("O instalador PPA do Myna é exclusivo para Ubuntu; em outras distros use a opção Snap.")
            run_cmd(["apt-get", "update"])
            run_cmd(["apt-get", "install", "-y", "software-properties-common"], check=False)
            run_cmd(["add-apt-repository", "-y", "ppa:canonical-desktop-team/myna"])
            run_cmd(["apt-get", "update"])
            run_cmd(["apt-get", "install", "-y", "myna-config"])
            return "Myna (Canonical Local Speech-to-Text) instalado! Abra 'Myna Settings' no menu."
        else:
            if pm == "deb":
                run_cmd(["apt-get", "purge", "-y", "myna-config"], check=False)
            return "Myna removido."

    if app_id == "gpt4all":
        return _manage_gpt4all(mode, pm, user_name, home_p)

    if app_id == "msty_ai":
        if mode == "install_local":
            if pm == "deb":
                deb_tmp = "/tmp/Msty_amd64.deb"
                urllib.request.urlretrieve("https://assets.msty.app/prod/latest/linux/amd64/Msty_amd64.deb", deb_tmp)
                run_cmd(["apt-get", "update"])
                run_cmd(["apt-get", "install", "-y", deb_tmp])
                Path(deb_tmp).unlink(missing_ok=True)
                return "Msty Studio (.deb) instalado com sucesso!"
            local_bin = home_p / ".local/bin"
            local_bin.mkdir(parents=True, exist_ok=True)
            dest = local_bin / "Msty.AppImage"
            urllib.request.urlretrieve("https://assets.msty.app/prod/latest/linux/amd64/Msty_x86_64.AppImage", str(dest))
            os.chmod(dest, 0o755)
            return f"Msty AppImage salvo em {dest}!"
        else:
            if pm == "deb":
                run_cmd(["apt-get", "purge", "-y", "msty"], check=False)
            (home_p / ".local/bin/Msty.AppImage").unlink(missing_ok=True)
            return "Msty local removido."

    if app_id == "open_webui":
        if mode == "install_local":
            res = _run_as_target_user(user_name, ["pip", "install", "--user", "--break-system-packages", "open-webui"])
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or "Falha ao instalar open-webui via pip.")
            return "Open WebUI instalado localmente! Execute 'open-webui serve' para abrir no navegador."
        else:
            _run_as_target_user(user_name, ["pip", "uninstall", "-y", "--break-system-packages", "open-webui"])
            return "Open WebUI removido."

    raise ValueError(f"IA desconhecida: {app_id}")


def main() -> None:
    if len(sys.argv) < 2:
        print("Uso: apply_tweaks.py '<json_payload>'", file=sys.stderr)
        sys.exit(1)

    try:
        cmd_data = json.loads(sys.argv[1])
        action = cmd_data.get("action")

        if action == "zram":
            print(apply_zram(cmd_data), flush=True)
        elif action == "revert-zram":
            print(revert_zram(), flush=True)
        elif action == "remove-swapfile":
            print(manage_disk_swapfile(False, 0), flush=True)
        elif action == "btrfs":
            print(apply_btrfs_compression(cmd_data), flush=True)
        elif action == "compsize":
            print(run_compsize_privileged(str(cmd_data.get("mountpoint", ""))), flush=True)
        elif action == "grub":
            print(apply_grub_changes(cmd_data), flush=True)
        elif action == "clean_var_cache":
            print(clean_var_cache_system(), flush=True)
        elif action == "clean":
            print(
                run_system_cleanup(
                    str(cmd_data.get("user_home", "")),
                    bool(cmd_data.get("clean_trash_and_tmp", True)),
                    bool(cmd_data.get("clean_pkg_and_logs", True)),
                ),
                flush=True,
            )
        elif action == "repair":
            print(run_package_repair(), flush=True)
        elif action == "ecosystem":
            print(manage_ecosystem(cmd_data), flush=True)
        elif action == "catalog_app":
            print(manage_catalog_app(cmd_data), flush=True)
        elif action == "monitor_tool":
            print(manage_monitor_tool(cmd_data), flush=True)
        elif action == "ai_driver":
            print(manage_ai_gpu_driver(cmd_data), flush=True)
        elif action == "rocm_override":
            print(manage_rocm_override(cmd_data), flush=True)
        elif action == "ai_app":
            print(manage_ai_app(cmd_data), flush=True)
        else:
            raise ValueError(f"Ação desconhecida: {action}")
    except Exception as exc:
        print(f"Erro: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
