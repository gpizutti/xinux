import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

GRUB_RESOLUTIONS: list[str] = [
    "auto",
    "1280x720",
    "1920x1080",
    "2560x1440",
    "3840x2160",
]

GRUB_COLOR_PRESETS: list[tuple[str, str, str]] = [
    ("Padrão GRUB (Cinza claro/Preto · Branco/Azul)", "light-gray/black", "white/blue"),
    ("Alto Contraste (Branco/Preto · Preto/Cinza claro)", "white/black", "black/light-gray"),
    ("Terminal Ciano (Ciano/Preto · Branco/Azul)", "cyan/black", "white/blue"),
    ("Terminal Verde (Verde/Preto · Verde claro/Preto)", "green/black", "light-green/black"),
    ("Azul Clássico (Ciano claro/Azul · Amarelo/Azul)", "light-cyan/blue", "yellow/blue"),
]

GRUB_KERNEL_PRESETS: list[tuple[str, str]] = [
    ("Manter atual", ""),
    ("Padrão (quiet splash)", "quiet splash"),
    ("NVIDIA DRM Modeset (quiet splash nvidia-drm.modeset=1)", "quiet splash nvidia-drm.modeset=1"),
    ("Diagnóstico / Modo seguro (nomodeset)", "nomodeset"),
]

GRUB_THEME_SHORTCUTS: list[tuple[str, str, str]] = [
    ("Vimix GRUB Theme", "Tema moderno compatível com Full HD e 4K", "https://github.com/vinceliuice/grub2-themes"),
    ("Tela GRUB Theme", "Visual limpo e minimalista para GRUB 2", "https://github.com/vinceliuice/grub2-themes"),
    ("Temas da Comunidade (GNOME-Look)", "Catálogo de temas GRUB (Breeze, distros e personalizados)", "https://www.gnome-look.org/browse?cat=109"),
]


@dataclass
class GrubConfig:
    installed: bool
    requires_root_to_read: bool
    grub_cfg_path: str
    timeout: int
    timeout_style: str
    cmdline_default: str
    entries: list[str]
    gfxmode: str = "auto"
    gfxpayload_linux: str = "keep"
    color_normal: str = "light-gray/black"
    color_highlight: str = "white/blue"
    theme_path: str = ""
    backup_exists: bool = False


def find_grub_cfg() -> Path | None:
    candidates = [
        Path("/boot/grub/grub.cfg"),
        Path("/boot/grub2/grub.cfg"),
    ]
    efi_base = Path("/boot/efi/EFI")
    if efi_base.exists():
        try:
            candidates.extend(efi_base.glob("*/grub.cfg"))
        except OSError:
            pass

    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def parse_grub_text(text: str) -> list[str]:
    entries: list[str] = []
    pattern = re.compile(r"^(?:menuentry|submenu)\s+['\"]([^'\"]+)['\"]")

    for line in text.splitlines():
        if line.startswith(("menuentry ", "submenu ")):
            match = pattern.match(line)
            if match:
                title = match.group(1)
                if title not in entries:
                    entries.append(title)
    return entries


def read_grub_entries_privileged(grub_cfg_path: str) -> list[str]:
    if not grub_cfg_path or not shutil.which("pkexec"):
        return []
    res = subprocess.run(
        ["pkexec", "cat", grub_cfg_path],
        text=True,
        capture_output=True,
    )
    if res.returncode == 0 and res.stdout:
        return parse_grub_text(res.stdout)
    return []


def read_grub_config() -> GrubConfig:
    default_file = Path("/etc/default/grub")
    backup_file = Path("/etc/default/grub.bak")
    grub_cfg = find_grub_cfg()

    if not default_file.exists():
        return GrubConfig(False, False, "", 5, "menu", "quiet splash", [], backup_exists=backup_file.exists())

    timeout = 5
    timeout_style = "menu"
    cmdline = "quiet splash"
    gfxmode = "auto"
    gfxpayload_linux = "keep"
    color_normal = "light-gray/black"
    color_highlight = "white/blue"
    theme_path = ""

    for line in default_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        val = val.strip().strip('"').strip("'")
        if key == "GRUB_TIMEOUT":
            try:
                timeout = int(val)
            except ValueError:
                timeout = 5
        elif key == "GRUB_TIMEOUT_STYLE":
            timeout_style = val
        elif key == "GRUB_CMDLINE_LINUX_DEFAULT":
            cmdline = val
        elif key == "GRUB_GFXMODE" and val:
            gfxmode = val
        elif key == "GRUB_GFXPAYLOAD_LINUX" and val:
            gfxpayload_linux = val
        elif key == "GRUB_COLOR_NORMAL" and val:
            color_normal = val
        elif key == "GRUB_COLOR_HIGHLIGHT" and val:
            color_highlight = val
        elif key == "GRUB_THEME" and val:
            theme_path = val

    entries: list[str] = []
    requires_root = False
    cfg_str = str(grub_cfg) if grub_cfg else ""

    if grub_cfg:
        try:
            text = grub_cfg.read_text(encoding="utf-8", errors="ignore")
            entries = parse_grub_text(text)
        except OSError:
            requires_root = True

    return GrubConfig(
        installed=True,
        requires_root_to_read=requires_root,
        grub_cfg_path=cfg_str,
        timeout=timeout,
        timeout_style=timeout_style,
        cmdline_default=cmdline,
        entries=entries,
        gfxmode=gfxmode,
        gfxpayload_linux=gfxpayload_linux,
        color_normal=color_normal,
        color_highlight=color_highlight,
        theme_path=theme_path,
        backup_exists=backup_file.exists(),
    )
