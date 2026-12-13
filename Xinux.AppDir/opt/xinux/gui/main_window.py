import datetime
import getpass
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path

import core.ai_and_monitor as _ai_mon
from core.ai_and_monitor import (
    amd_rocm_support_note,
    build_ai_apps_catalog,
    check_ai_drivers_status,
    collect_cpu_monitor_snapshot,
    collect_network_interfaces_snapshot,
    detect_distro_family,
    detect_gpus,
    get_journal_disk_usage,
    get_mounted_disks,
    scan_monitor_tools,
)


def rocm_override_status() -> tuple[bool, str]:
    if hasattr(_ai_mon, "rocm_override_status"):
        return _ai_mon.rocm_override_status()
    env_file = Path("/etc/environment")
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.strip().startswith("HSA_OVERRIDE_GFX_VERSION="):
                val = line.split("=", 1)[1].strip().strip("\"'")
                return True, val
    val = os.environ.get("HSA_OVERRIDE_GFX_VERSION", "")
    return (bool(val), val or "10.3.0")

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from core.hardware import ZRAM_ALGO_DESCRIPTIONS, analyze_system, get_zram_stats
from core.btrfs_analyzer import BTRFS_ALGORITHMS, scan_btrfs_mounts
from core.grub_manager import (
    GRUB_COLOR_PRESETS,
    GRUB_KERNEL_PRESETS,
    GRUB_RESOLUTIONS,
    GRUB_THEME_SHORTCUTS,
    read_grub_config,
    read_grub_entries_privileged,
)
from core.os_icons import THEME_FALLBACKS, detect_os_key, os_icon_path
from core.apps_manager import (
    CacheTargetInfo,
    scan_all_caches,
    scan_environment,
    scan_temp_and_trash,
)
from core.report_generator import (
    CpuBenchmarkResult,
    build_full_report_sections,
    export_report_csv,
    export_report_html,
    export_report_txt,
    run_cpu_pi_benchmark,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
README_FILE = PROJECT_ROOT / "README.md"
BACKEND_SCRIPT = PROJECT_ROOT / "backend" / "apply_tweaks.py"
ASSETS_DIR = PROJECT_ROOT / "assets"
LOGO_SVG = ASSETS_DIR / "xinux_logo.svg"
AVATAR_IMAGE = ASSETS_DIR / "xavier_avatar.jpg"
DONATE_QR_IMAGE = ASSETS_DIR / "donate_qr.png"
SUBSCRIBE_QR_IMAGE = ASSETS_DIR / "subscribe_qr.png"
GRUB_LOGO = ASSETS_DIR / "grub_logo.png"

APP_VERSION = "Beta 0.8"
GITHUB_URL = "https://github.com/gpizutti/xinux"
DONATE_URL = "https://link.mercadopago.com.br/xinux"
SUBSCRIBE_URL = "https://mpago.la/2kGPqnJ"

LOG_DIR = Path.home() / ".local" / "share" / "xinux" / "logs"
LOG_FILE = LOG_DIR / "xinux.log"

# --- Mapeamento de Ícones Reais do Sistema (IconTheme) + SVGs Vetoriais Gráficos ---
SYSTEM_ICON_NAMES: dict[str, list[str]] = {
    "chrome": ["google-chrome", "com.google.Chrome"],
    "chromium": ["chromium", "chromium-browser", "org.chromium.Chromium"],
    "firefox": ["firefox", "org.mozilla.firefox"],
    "thunderbird": ["thunderbird", "org.mozilla.Thunderbird"],
    "brave": ["brave-browser", "com.brave.Browser"],
    "edge": ["microsoft-edge", "com.microsoft.Edge"],
    "vivaldi": ["vivaldi", "com.vivaldi.Vivaldi"],
    "opera": ["opera", "com.opera.Opera"],
    "vlc": ["vlc", "org.videolan.VLC"],
    "gimp": ["gimp", "org.gimp.GIMP"],
    "inkscape": ["inkscape", "org.inkscape.Inkscape"],
    "kdenlive": ["kdenlive", "org.kde.kdenlive"],
    "audacity": ["audacity", "org.audacityteam.Audacity"],
    "audacious": ["audacious", "org.atheme.audacious"],
    "steam": ["steam", "com.valvesoftware.Steam"],
    "steam_cache": ["steam", "com.valvesoftware.Steam"],
    "heroic": ["heroic", "com.heroicgameslauncher.hgl"],
    "libreoffice": ["libreoffice-startcenter", "org.libreoffice.LibreOffice"],
    "onlyoffice": ["onlyoffice-desktopeditors", "org.onlyoffice.desktopeditors"],
    "bitwarden": ["bitwarden", "com.bitwarden.desktop"],
    "zapzap": ["com.rtosta.zapzap", "whatsapp"],
    "evolution": ["evolution", "org.gnome.Evolution"],
    "kmail": ["kmail", "org.kde.kmail2"],
    "vscode": ["visual-studio-code", "code", "com.visualstudio.code"],
    "github_desktop": ["github-desktop", "io.github.shiftey.Desktop"],
    "gparted": ["gparted"],
    "flameshot": ["flameshot", "org.flameshot.Flameshot"],
    "gnome_resources": ["net.nokyan.Resources", "utilities-system-monitor"],
    "gnome_disks": ["org.gnome.DiskUtility", "gnome-disks"],
    "kde_partitionmanager": ["partitionmanager"],
    "baobab": ["org.gnome.baobab", "baobab"],
    "filelight": ["org.kde.filelight", "filelight"],
    "nvidia": ["nvidia-settings", "nvidia"],
}

# SVGs vetoriais gráficos (formas reais de cada logo, sem letras genéricas)
VECTOR_LOGOS_SVG: dict[str, str] = {
    "grub": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
      <defs>
        <linearGradient id="g_grub" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#1E293B"/>
          <stop offset="100%" stop-color="#0F766E"/>
        </linearGradient>
      </defs>
      <rect x="4" y="4" width="56" height="56" rx="16" fill="url(#g_grub)"/>
      <rect x="12" y="15" width="40" height="34" rx="7" fill="#0F172A" stroke="#38BDF8" stroke-width="2.2"/>
      <path d="M19 27l6 5-6 5" fill="none" stroke="#34D399" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
      <line x1="29" y1="37" x2="43" y2="37" stroke="#E2E8F0" stroke-width="3" stroke-linecap="round"/>
    </svg>""",
    "gimp": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="5" fill="#5C5543"/>
      <ellipse cx="12" cy="13" rx="6.5" ry="5" fill="#8C8168"/>
      <circle cx="9.5" cy="11.5" r="1.7" fill="#FFFFFF"/><circle cx="9.8" cy="11.5" r="0.8" fill="#111827"/>
      <circle cx="14.5" cy="11.5" r="1.7" fill="#FFFFFF"/><circle cx="14.8" cy="11.5" r="0.8" fill="#111827"/>
      <path d="M4 17l5-3.5" stroke="#F59E0B" stroke-width="2" stroke-linecap="round"/>
    </svg>""",
    "photogimp": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="5" fill="#001E36"/>
      <path d="M7 17V7h4.2c2.1 0 3.5 1.2 3.5 3.1 0 1.9-1.4 3.1-3.5 3.1H9.3V17H7zm2.3-5.6h1.7c.9 0 1.4-.5 1.4-1.3s-.5-1.3-1.4-1.3H9.3v2.6z" fill="#31A8FF"/>
      <circle cx="17.5" cy="15.5" r="2.2" fill="#F59E0B"/>
    </svg>""",
    "inkscape": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <path d="M12 2.5L3 11.5c-1 1-.3 2.5 1.1 2.5h2.2l-1.3 2c-.7 1 .1 2.3 1.3 2.3h2.4l1.8 2.5c.8 1 2.2 1 3 0l1.8-2.5h2.4c1.2 0 2-1.3 1.3-2.3l-1.3-2h2.2c1.4 0 2.1-1.5 1.1-2.5L12 2.5z" fill="#18181B"/>
      <path d="M12 5l4.5 4.5-2.2 1-2.3-1.5-2.3 1.5-2.2-1L12 5z" fill="#FFFFFF"/>
    </svg>""",
    "kdenlive": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="5" fill="#1D4ED8"/>
      <line x1="12" y1="4" x2="12" y2="20" stroke="#F87171" stroke-width="1.8"/>
      <polygon points="10,4 14,4 12,7" fill="#F87171"/>
      <rect x="4" y="9" width="6" height="2.2" rx="1" fill="#38BDF8"/>
      <rect x="14" y="12.8" width="6" height="2.2" rx="1" fill="#34D399"/>
    </svg>""",
    "zapzap": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <circle cx="12" cy="12" r="10" fill="#25D366"/>
      <path d="M12 5.5a6.5 6.5 0 0 0-5.6 9.8L5.5 18.5l3.3-.9A6.5 6.5 0 1 0 12 5.5z" fill="none" stroke="#FFFFFF" stroke-width="1.8"/>
      <path d="M9.5 9.5c.4 1.8 2.2 3.6 4 4l1.2-1.2 1.8.8v1.4c0 .6-.5 1-1.1 1-3.6 0-6.9-3.3-6.9-6.9 0-.6.4-1.1 1-1.1h1.4l.8 1.8-1.2 1.2z" fill="#FFFFFF"/>
    </svg>""",
    "epic_games": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <path d="M4 3h16v13.5L12 21l-8-4.5V3z" fill="#1F2937" stroke="#9CA3AF" stroke-width="1.2"/>
      <path d="M8.5 7h7v2h-4.8v2h4.2v2h-4.2v2.2h4.8v2h-7V7z" fill="#FFFFFF"/>
    </svg>""",
    "onlyoffice": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="5" fill="#F3F4F6"/>
      <polygon points="12,4 20,8 12,12 4,8" fill="#EF4444"/>
      <polygon points="4,12 12,16 20,12 12,14" fill="#84CC16"/>
      <polygon points="4,15.5 12,19.5 20,15.5 12,17.5" fill="#3B82F6"/>
    </svg>""",
    "linuxtoys": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="5" fill="#0F766E"/>
      <rect x="6" y="8" width="12" height="9" rx="2" fill="#FACC15"/>
      <circle cx="9.5" cy="12" r="1.2" fill="#1E293B"/>
      <circle cx="14.5" cy="12" r="1.2" fill="#1E293B"/>
      <path d="M9 6h6v2H9z" fill="#22C55E"/>
    </svg>""",
    "fedy": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <circle cx="12" cy="12" r="10" fill="#294172"/>
      <path d="M13.5 6.5c-1.8 0-3 1.2-3 3v1.5H8.5v2h2V18h2.2v-5h2.3v-2h-2.3V9.6c0-.7.4-1.1 1.1-1.1h1.2v-2h-1.5z" fill="#FFFFFF"/>
    </svg>""",
    "kmail": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="4" width="20" height="16" rx="3.5" fill="#2563EB"/>
      <path d="M3.5 6.5L12 13l8.5-6.5" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linejoin="round"/>
    </svg>""",
    "vscode": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="5" fill="#1E1E1E"/>
      <path d="M16.5 4.5L9.5 11 6 8.2 4.5 9.5 8 12l-3.5 2.5L6 15.8 9.5 13l7 6.5 3-1.4V5.9l-3-1.4zm0 4.2v6.6L12.3 12l4.2-3.3z" fill="#007ACC"/>
    </svg>""",
    "flameshot": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <circle cx="12" cy="12" r="10" fill="#9333EA"/>
      <path d="M12 4.5c2.5 3 4.5 5.5 4.5 8.5a4.5 4.5 0 0 1-9 0c0-1.8.9-3.5 2.2-5 .2 1.3 1 2.2 2 2.2-.3-2 .1-4 .3-5.7z" fill="#F97316"/>
    </svg>""",
    "thunderbird": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <circle cx="12" cy="12" r="10" fill="#0284C7"/>
      <path d="M6 11c1.5-3.2 5-4.8 8.5-3.5 2.2.8 3.5 2.7 3.5 5 0 3.3-2.7 5.8-6 5.8-2.8 0-5-1.8-5.7-4.3l3.2.5 2.5-2-2.5-1.5H6z" fill="#FFFFFF"/>
      <rect x="9" y="11.5" width="6.5" height="4.2" rx="0.8" fill="#38BDF8"/>
    </svg>""",
    "zram": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="6" width="20" height="11" rx="2" fill="#1E293B"/>
      <rect x="4.5" y="8.5" width="4" height="4.5" rx="0.8" fill="#38BDF8"/>
      <rect x="10" y="8.5" width="4" height="4.5" rx="0.8" fill="#38BDF8"/>
      <rect x="15.5" y="8.5" width="4" height="4.5" rx="0.8" fill="#38BDF8"/>
      <rect x="4" y="15.5" width="6.5" height="2" fill="#F59E0B"/>
      <rect x="13.5" y="15.5" width="6.5" height="2" fill="#F59E0B"/>
    </svg>""",
    "chrome": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <circle cx="12" cy="12" r="10" fill="#FBBC05"/>
      <path d="M12 2a10 10 0 0 1 8.66 5H12a5 5 0 0 0-4.33 2.5L3.34 7A10 10 0 0 1 12 2z" fill="#EA4335"/>
      <path d="M3.34 7l4.33 7.5A5 5 0 0 0 12 17l-4.33 4.33A10 10 0 0 1 3.34 7z" fill="#34A853"/>
      <circle cx="12" cy="12" r="4.2" fill="#FFFFFF"/>
      <circle cx="12" cy="12" r="3.2" fill="#4285F4"/>
    </svg>""",
    "chromium": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <circle cx="12" cy="12" r="10" fill="#A6C8FF"/>
      <path d="M12 2a10 10 0 0 1 8.66 5H12a5 5 0 0 0-4.33 2.5L3.34 7A10 10 0 0 1 12 2z" fill="#3B82F6"/>
      <path d="M3.34 7l4.33 7.5A5 5 0 0 0 12 17l-4.33 4.33A10 10 0 0 1 3.34 7z" fill="#60A5FA"/>
      <circle cx="12" cy="12" r="4.2" fill="#FFFFFF"/>
      <circle cx="12" cy="12" r="3.2" fill="#2563EB"/>
    </svg>""",
    "firefox": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <circle cx="12" cy="12" r="10" fill="#20123A"/>
      <circle cx="12" cy="12" r="6.5" fill="#7542E5"/>
      <path d="M18.5 7.5c1.8 2.5 1.7 6.5-.5 9.2-2.4 3-7 3.5-10.2 1.2-3.2-2.3-4-6.8-1.8-10.1 1.2-1.8 3.2-2.8 5.2-2.8-1.5 1.2-2 3.2-1.2 4.8.7 1.4 2.4 2 3.8 1.4 1.3-.5 2-2 1.6-3.4 1.2.2 2.3.8 3.1 1.7z" fill="#FF7139"/>
      <path d="M15.5 6.2c2.2 1.4 3.4 4.1 2.8 6.8-.6 2.8-3.1 4.8-6 4.8 2.2-.8 3.5-3 3-5.2-.4-1.8-2-3.1-3.8-3.1 1.4-1.4 2.7-2.6 4-3.3z" fill="#FFBD4F"/>
    </svg>""",
    "brave": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <path d="M12 2L4 5.5v6.2c0 5.1 3.4 9.5 8 10.8 4.6-1.3 8-5.7 8-10.8V5.5L12 2z" fill="#FB542B"/>
      <path d="M12 4.5l5.5 2.4v4.6c0 3.7-2.3 7-5.5 8.1-3.2-1.1-5.5-4.4-5.5-8.1V6.9L12 4.5z" fill="#FFFFFF" opacity="0.22"/>
      <path d="M9 9.5l3-1.5 3 1.5-1 3.5-2 2.5-2-2.5-1-3.5z" fill="#FFFFFF"/>
    </svg>""",
    "edge": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <circle cx="12" cy="12" r="10" fill="#0078D4"/>
      <path d="M12 2c5.5 0 10 4.5 10 10 0 3.5-2.5 6-5.8 6-2.5 0-4.2-1.5-4.2-3.5 0-1.5 1-2.5 2.3-2.5.8 0 1.5.4 1.8 1 .4-2.5-1.5-5-4.5-5-3.2 0-5.8 2.6-5.8 5.8 0 3.6 2.9 6.2 6.5 6.2-5.7 0-10.3-4.5-10.3-10C2 6.5 6.5 2 12 2z" fill="#38BDF8"/>
      <path d="M5.8 14.2c0 4.3 3.5 7.8 7.8 7.8 3.2 0 6-1.8 7.3-4.5-1.5 1.3-3.5 2-5.7 2-4.8 0-8.6-3.2-9.4-5.3z" fill="#34D399"/>
    </svg>""",
    "steam": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <circle cx="12" cy="12" r="10" fill="#1B2838"/>
      <circle cx="15.5" cy="9" r="3.2" fill="none" stroke="#FFFFFF" stroke-width="1.8"/>
      <circle cx="15.5" cy="9" r="1.4" fill="#FFFFFF"/>
      <circle cx="8.5" cy="15.5" r="2.4" fill="none" stroke="#FFFFFF" stroke-width="1.6"/>
      <line x1="10.2" y1="13.8" x2="13.5" y2="10.8" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round"/>
      <line x1="3" y1="12.5" x2="7.2" y2="14.8" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round"/>
    </svg>""",
    "nvidia": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="5" fill="#76B900"/>
      <path d="M5 12c2.5-3.5 6-5 10-5 2 0 3.5.5 4.5 1.2-1.5 2.5-4.5 4.3-8.5 4.3-2.5 0-4.5-.8-6-2.5 1.5 2.8 4.2 4.5 7.8 4.5 2.8 0 5.2-1.1 6.7-2.8" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round"/>
      <circle cx="12.5" cy="10.5" r="1.6" fill="#FFFFFF"/>
    </svg>""",
    "amd": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="5" fill="#ED1C24"/>
      <path d="M7 7h10v10l-3.5-3.5V10.5H10.5L7 7zm0 4.5l3 3v3h3l3 3H7v-9z" fill="#FFFFFF"/>
    </svg>""",
    "intel": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="5" fill="#0068B5"/>
      <circle cx="12" cy="12" r="5.5" fill="none" stroke="#FFFFFF" stroke-width="2"/>
      <circle cx="16.5" cy="7.5" r="1.4" fill="#38BDF8"/>
    </svg>""",
    "ampere": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="5" fill="#111827"/>
      <polygon points="12,4 19,19 15.8,19 12,10.5 8.2,19 5,19" fill="#F97316"/>
      <polygon points="9.5,14.5 14.5,14.5 15.6,17 8.4,17" fill="#FB923C"/>
    </svg>""",
    "ollama": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="6" fill="#18181B"/>
      <path d="M8 6v4c-1.2.8-2 2.2-2 3.8V18h12v-4.2c0-1.6-.8-3-2-3.8V6l-2 2.5h-4L8 6z" fill="#FFFFFF"/>
      <circle cx="10.2" cy="13" r="1" fill="#18181B"/>
      <circle cx="13.8" cy="13" r="1" fill="#18181B"/>
    </svg>""",
    "lm_studio": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="6" fill="#6D28D9"/>
      <polygon points="12,5 19,9 12,13 5,9" fill="#C4B5FD"/>
      <polygon points="5,12 12,16 19,12 19,15 12,19 5,15" fill="#FFFFFF"/>
    </svg>""",
    "jan_ai": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="6" fill="#0D9488"/>
      <circle cx="12" cy="12" r="5" fill="none" stroke="#FFFFFF" stroke-width="2.2"/>
      <circle cx="12" cy="12" r="1.8" fill="#FFFFFF"/>
    </svg>""",
    "gpt4all": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="6" fill="#059669"/>
      <path d="M7 8h10v2H7zm0 3.5h10v2H7zm0 3.5h6v2H7z" fill="#FFFFFF"/>
    </svg>""",
    "myna_ai": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="6" fill="#E95420"/>
      <rect x="10" y="6" width="4" height="8" rx="2" fill="#FFFFFF"/>
      <path d="M7 12a5 5 0 0 0 10 0M12 17v2" fill="none" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round"/>
    </svg>""",
    "webapp_o365": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <rect x="2" y="2" width="20" height="20" rx="5" fill="#D83B01"/>
      <polygon points="14,5 7,8 7,16 10,15 10,9 14,8 14,17 7,16 14,19 18,17.5 18,6.5" fill="#FFFFFF"/>
    </svg>""",
}


def make_brand_badge(key: str, fallback_icon: str = "application-x-executable-symbolic", size: int = 22) -> Gtk.Widget:
    """Retorna o ícone real do tema ou SVG vetorial com tamanho pequeno e idêntico (22x22 px)."""
    k = key.lower()
    if k == "user_apps_cache":
        k = "steam"

    if k == "grub" and GRUB_LOGO.exists():
        return _make_image_from_file(GRUB_LOGO, max(size, 32))

    display = Gdk.Display.get_default()
    if display:
        theme = Gtk.IconTheme.get_for_display(display)
        for icon_name in SYSTEM_ICON_NAMES.get(k, [k]):
            if theme.has_icon(icon_name):
                img = Gtk.Image.new_from_icon_name(icon_name)
                img.set_pixel_size(size)
                img.set_size_request(size, size)
                img.set_halign(Gtk.Align.CENTER)
                img.set_valign(Gtk.Align.CENTER)
                return img

    svg_raw = VECTOR_LOGOS_SVG.get(k)
    if svg_raw:
        gbytes = GLib.Bytes.new(svg_raw.encode("utf-8"))
        tex = Gdk.Texture.new_from_bytes(gbytes)
        img = Gtk.Image.new_from_paintable(tex)
        img.set_pixel_size(size)
        img.set_size_request(size, size)
        img.set_halign(Gtk.Align.CENTER)
        img.set_valign(Gtk.Align.CENTER)
        return img

    semantic_fallbacks = {
        "cache": "user-trash-symbolic",
        "var_cache_pkg": "package-x-generic-symbolic",
        "journal": "text-x-generic-symbolic",
        "disk": "drive-harddisk-symbolic",
        "zram": "media-memory-symbolic",
        "btrfs": "drive-multidisk-symbolic",
        "grub": "system-run-symbolic",
    }
    img = Gtk.Image.new_from_icon_name(semantic_fallbacks.get(k, fallback_icon))
    img.set_pixel_size(size)
    img.set_size_request(size, size)
    img.set_halign(Gtk.Align.CENTER)
    img.set_valign(Gtk.Align.CENTER)
    return img


def _make_image_from_file(path: Path, size: int) -> Gtk.Widget:
    """Carrega PNG/SVG de arquivo com tamanho fixo; devolve None-safe (cai no ícone genérico)."""
    try:
        tex = Gdk.Texture.new_from_filename(str(path))
        img = Gtk.Image.new_from_paintable(tex)
    except GLib.Error:
        img = Gtk.Image.new_from_file(str(path))
    img.set_pixel_size(size)
    img.set_size_request(size, size)
    img.set_halign(Gtk.Align.CENTER)
    img.set_valign(Gtk.Align.CENTER)
    return img


def make_os_icon(title: str, size: int = 28) -> Gtk.Widget:
    """Ícone do sistema operacional de uma entrada do GRUB (Linux, Windows, firmware, memtest)."""
    icon_path = os_icon_path(title, ASSETS_DIR)
    if icon_path:
        return _make_image_from_file(icon_path, size)

    display = Gdk.Display.get_default()
    if display:
        theme = Gtk.IconTheme.get_for_display(display)
        for name in THEME_FALLBACKS.get(detect_os_key(title), []):
            if theme.has_icon(name):
                img = Gtk.Image.new_from_icon_name(name)
                img.set_pixel_size(size)
                img.set_size_request(size, size)
                return img

    img = Gtk.Image.new_from_icon_name("computer-symbolic")
    img.set_pixel_size(size)
    img.set_size_request(size, size)
    return img


def resolve_theme_icon(candidates: list[str], fallback: str = "dialog-information-symbolic", size: int = 20) -> Gtk.Image:
    """Devolve o primeiro ícone existente no tema GTK ativo, evitando o ícone vermelho de erro."""
    display = Gdk.Display.get_default()
    chosen = fallback
    if display:
        theme = Gtk.IconTheme.get_for_display(display)
        for name in candidates:
            if theme.has_icon(name):
                chosen = name
                break
    img = Gtk.Image.new_from_icon_name(chosen)
    img.set_pixel_size(size)
    img.set_size_request(size, size)
    return img


def make_report_section_icon(sec_title: str, cpu_vendor: str, gpu_vendors: list[str]) -> Gtk.Widget:
    """Ícone de cabeçalho para cada seção do Relatório."""
    t = sec_title.lower()
    if "processador" in t or "cpu" in t:
        return make_brand_badge(cpu_vendor, "utilities-system-monitor-symbolic")
    if "gpu" in t or "vídeo" in t or "video" in t or "gráfica" in t:
        vendor = gpu_vendors[0].lower() if gpu_vendors else "video-display-symbolic"
        return make_brand_badge(vendor, "video-display-symbolic")
    if "zram" in t or "memória" in t or "swap" in t:
        return make_brand_badge("zram")
    if "btrfs" in t:
        return make_brand_badge("btrfs")
    if "grub" in t or "boot" in t:
        return make_brand_badge("grub")
    if "rede" in t or "network" in t:
        return resolve_theme_icon(["network-wired-symbolic", "network-transmit-receive-symbolic"])
    if "disco" in t or "armazenamento" in t or "partiç" in t:
        return make_brand_badge("disk", "drive-harddisk-symbolic")
    if "navegador" in t or "cache" in t:
        return make_brand_badge("cache")
    if "pci" in t or "hardware" in t:
        return resolve_theme_icon(["computer-symbolic", "applications-system-symbolic"])
    return resolve_theme_icon(["document-properties-symbolic", "dialog-information-symbolic"])


def make_report_row_icon(key: str, val: str, cpu_vendor: str, gpu_vendors: list[str]) -> Gtk.Widget:
    """Ícone/logo contextual para cada linha de detalhe do Relatório."""
    kl = key.lower()
    vl = val.lower()

    if "distribuição" in kl or "sistema operacional" in kl or "distro" in kl:
        return make_os_icon(val, size=22)
    if "ambiente gráfico" in kl or "desktop" in kl:
        if "gnome" in vl or "ubuntu" in vl:
            return resolve_theme_icon(["desktop-environment-gnome", "preferences-desktop-wallpaper-symbolic"], size=22)
        if "kde" in vl or "plasma" in vl:
            return resolve_theme_icon(["kde", "preferences-desktop-wallpaper-symbolic"], size=22)
        return resolve_theme_icon(["preferences-desktop-wallpaper-symbolic", "video-display-symbolic"], size=22)

    if any(b in vl or b in kl for b in ("amd", "ryzen", "radeon")):
        return make_brand_badge("amd", size=22)
    if any(b in vl or b in kl for b in ("nvidia", "geforce", "rtx", "gtx", "cuda")):
        return make_brand_badge("nvidia", size=22)
    if any(b in vl or b in kl for b in ("intel", "core i", "arc ", "iris")):
        return make_brand_badge("intel", size=22)
    if "ampere" in vl or "ampere" in kl:
        return make_brand_badge("ampere", size=22)

    for app_key in ("chrome", "chromium", "firefox", "brave", "edge", "vivaldi", "opera", "steam", "vlc", "gimp", "vscode", "ollama"):
        if app_key in kl or app_key in vl:
            return make_brand_badge(app_key, size=22)

    if "data" in kl or "hora" in kl:
        return resolve_theme_icon(["x-office-calendar-symbolic", "preferences-system-time-symbolic"])
    if "kernel" in kl:
        return resolve_theme_icon(["system-run-symbolic", "applications-system-symbolic"])
    if "arquitetura" in kl or "fabricante" in kl or "processador" in kl or "cpu" in kl:
        return make_brand_badge(cpu_vendor, "computer-symbolic", size=22)
    if "núcleo" in kl or "thread" in kl:
        return resolve_theme_icon(["view-grid-symbolic", "applications-system-symbolic"])
    if "ram" in kl or "memória" in kl or "zram" in kl or "zswap" in kl or "swap" in kl:
        return make_brand_badge("zram", size=22)
    if "benchmark" in kl or "pontuação" in kl or "uso" in kl or "clock" in kl or "frequência" in kl:
        return resolve_theme_icon(["utilities-system-monitor-symbolic", "system-run-symbolic"])
    if "temperatura" in kl or "tdp" in kl or "tensão" in kl or "tensões" in kl or "sensor" in kl:
        return resolve_theme_icon(["weather-clear-symbolic", "utilities-system-monitor-symbolic", "dialog-information-symbolic"])
    if "segurança" in kl or "mitigaç" in kl:
        return resolve_theme_icon(["security-high-symbolic", "dialog-warning-symbolic"])
    if "pacote" in kl or "flatpak" in kl or "snap" in kl:
        return resolve_theme_icon(["system-software-install-symbolic", "package-x-generic-symbolic"])
    if "btrfs" in kl or "btrfs" in vl:
        return make_brand_badge("btrfs", size=22)
    if "grub" in kl or "boot" in kl:
        return make_brand_badge("grub", size=22)
    if "disco" in kl or "montagem" in kl or "partiç" in kl or "/" in kl:
        return make_brand_badge("disk", "drive-harddisk-symbolic", size=22)
    if "rede" in kl or "ip" in kl or "mac" in kl or "wifi" in kl or "wi-fi" in kl or "ethernet" in kl:
        return resolve_theme_icon(["network-wired-symbolic", "network-wireless-symbolic"])
    if "gpu" in kl or "vídeo" in kl or "video" in kl or "vram" in kl:
        v = gpu_vendors[0].lower() if gpu_vendors else "video-display-symbolic"
        return make_brand_badge(v, "video-display-symbolic", size=22)

    return resolve_theme_icon(["dialog-information-symbolic", "emblem-system-symbolic"])


def make_fixed_square_picture(image_path: Path, size: int = 64, fit: Gtk.ContentFit = Gtk.ContentFit.CONTAIN) -> Gtk.Widget:
    frame = Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL,
        halign=Gtk.Align.CENTER,
        valign=Gtk.Align.CENTER,
        hexpand=False,
        vexpand=False,
    )
    frame.set_size_request(size, size)

    pic = Gtk.Picture.new_for_filename(str(image_path))
    pic.set_can_shrink(True)
    pic.set_content_fit(fit)
    pic.set_size_request(size, size)
    pic.set_halign(Gtk.Align.CENTER)
    pic.set_valign(Gtk.Align.CENTER)
    pic.set_hexpand(False)
    pic.set_vexpand(False)

    clamp_w = Adw.Clamp(maximum_size=size, tightening_threshold=size)
    clamp_w.set_child(pic)
    frame.append(clamp_w)
    return frame


def style_wide_page(page: Adw.PreferencesPage) -> Adw.PreferencesPage:
    """Expande a largura dos cartões das abas para aproveitar telas >= 1366x768 sem sobras laterais."""
    page.set_margin_start(18)
    page.set_margin_end(18)
    scrolled = page.get_first_child()
    if scrolled and hasattr(scrolled, "get_child"):
        viewport = scrolled.get_child()
        if viewport and hasattr(viewport, "get_child"):
            clamp = viewport.get_child()
            if isinstance(clamp, Adw.Clamp):
                clamp.set_maximum_size(1320)
                clamp.set_tightening_threshold(1180)
    return page


class XinuxWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application) -> None:
        super().__init__(application=app)
        self.set_title(f"Xinux - Otimizações do Xavier para Linux ({APP_VERSION})")
        self.set_default_size(1366, 768)
        self.set_size_request(1180, 680)
        self.maximize()

        LOG_DIR.mkdir(parents=True, exist_ok=True)

        display = Gdk.Display.get_default()
        if display and ASSETS_DIR.exists():
            icon_theme = Gtk.IconTheme.get_for_display(display)
            icon_theme.add_search_path(str(ASSETS_DIR))
            self.set_icon_name("xinux_logo")

        self.profile = analyze_system()
        self.btrfs_mounts = scan_btrfs_mounts()
        self.grub_cfg = read_grub_config()
        self.cache_targets = []
        self.temp_trash_info = None
        self.env_status = scan_environment()
        self.last_bench_result: CpuBenchmarkResult | None = None
        self.report_sections = []
        self._monitor_refresh_busy = False

        self._build_layout()
        self._write_log("SISTEMA", f"Xinux ({APP_VERSION}) iniciado (1366x768+ maximizado). Log ativo em: {LOG_FILE}")

        self._reload_caches_page()
        self._reload_maint_page()
        GLib.timeout_add(1500, self._update_monitor)

    # --- SISTEMA GLOBAL DE LOG + TERMINAL EM TEMPO REAL ---
    def _write_log(self, source: str, message: str) -> None:
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] [{source}] {message.rstrip()}\n"
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            with LOG_FILE.open("a", encoding="utf-8") as fp:
                fp.write(line)
        except OSError:
            pass

        def _append_ui() -> bool:
            if hasattr(self, "terminal_buffer"):
                end_iter = self.terminal_buffer.get_end_iter()
                self.terminal_buffer.insert(end_iter, line)
                if hasattr(self, "terminal_view"):
                    mark = self.terminal_buffer.create_mark(None, self.terminal_buffer.get_end_iter(), False)
                    self.terminal_view.scroll_to_mark(mark, 0.0, False, 0.0, 0.0)
            return False

        GLib.idle_add(_append_ui)

    def _open_log_file(self) -> None:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        if not LOG_FILE.exists():
            LOG_FILE.write_text("", encoding="utf-8")
        webbrowser.open(LOG_FILE.as_uri())

    def _execute_privileged_stream(self, source_tab: str, payload_dict: dict) -> tuple[bool, str]:
        self._write_log(source_tab, f"Solicitando execução privilegiada: action={payload_dict.get('action')}")
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", prefix="xinux_", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            shutil.copyfile(BACKEND_SCRIPT, tmp_path)
            os.chmod(tmp_path, 0o755)
            proc = subprocess.Popen(
                ["pkexec", sys.executable, "-u", str(tmp_path), json.dumps(payload_dict)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            collected: list[str] = []
            if proc.stdout:
                for raw_line in proc.stdout:
                    clean = raw_line.rstrip("\n")
                    if clean:
                        collected.append(clean)
                        self._write_log(source_tab, clean)
            rc = proc.wait()
            full_out = "\n".join(collected).strip()
            if rc == 0:
                last_msg = collected[-1] if collected else "Operação concluída com sucesso."
                return True, full_out if payload_dict.get("action") in ("clean", "repair") else last_msg
            if rc in (126, 127):
                msg = "Autenticação cancelada ou pkexec indisponível."
                self._write_log(source_tab, f"AVISO: {msg}")
                return False, msg
            err_msg = full_out or "Erro ao aplicar configurações."
            self._write_log(source_tab, f"ERRO (código {rc}): {err_msg}")
            return False, err_msg
        finally:
            tmp_path.unlink(missing_ok=True)

    def _run_async(self, source_tab: str, payload: dict, on_done=None) -> None:
        if hasattr(self, "terminal_expander"):
            self.terminal_expander.set_expanded(True)

        def worker():
            try:
                ok, msg = self._execute_privileged_stream(source_tab, payload)
            except Exception as exc:
                ok, msg = False, f"Falha interna ao executar ação: {exc}"
                self._write_log(source_tab, msg)
            GLib.idle_add(self._on_async_done, ok, msg, on_done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_async_done(self, ok: bool, msg: str, on_done=None) -> None:
        if on_done:
            on_done(ok, msg)
        else:
            self._notify(msg if ok else f"Erro: {msg}")

    # --- LAYOUT PRINCIPAL ---
    def _build_layout(self) -> None:
        toolbar_view = Adw.ToolbarView()
        self.set_content(toolbar_view)

        header = Adw.HeaderBar()
        brand_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, margin_start=4)
        if LOGO_SVG.exists():
            logo_img = Gtk.Image.new_from_file(str(LOGO_SVG))
            logo_img.set_pixel_size(22)
            logo_img.set_size_request(22, 22)
            brand_box.append(logo_img)

        lbl_brand = Gtk.Label(label="Xinux")
        lbl_brand.add_css_class("heading")
        brand_box.append(lbl_brand)

        lbl_ver = Gtk.Label(label=APP_VERSION)
        lbl_ver.add_css_class("caption")
        lbl_ver.add_css_class("accent")
        brand_box.append(lbl_ver)
        header.pack_start(brand_box)

        btn_open_logs = Gtk.Button(label="Logs")
        btn_open_logs.set_icon_name("text-x-generic-symbolic")
        btn_open_logs.set_tooltip_text(f"Abrir arquivo de log completo ({LOG_FILE})")
        btn_open_logs.connect("clicked", lambda _: self._open_log_file())
        header.pack_end(btn_open_logs)

        self.view_stack = Adw.ViewStack()
        switcher = Adw.ViewSwitcher()
        switcher.set_stack(self.view_stack)
        switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(switcher)
        toolbar_view.add_top_bar(header)

        main_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        self.toast_overlay = Adw.ToastOverlay()
        self.toast_overlay.set_vexpand(True)
        self.toast_overlay.set_child(self.view_stack)
        main_vbox.append(self.toast_overlay)

        main_vbox.append(self._build_live_terminal_drawer())
        toolbar_view.set_content(main_vbox)

        self.caches_page_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.caches_page_container.append(self._build_caches_page())
        self.view_stack.add_titled_with_icon(
            self.caches_page_container, "caches", "Limpeza", "edit-clear-symbolic"
        )

        self.apps_page_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.apps_page_container.append(self._build_apps_page())
        self.view_stack.add_titled_with_icon(
            self.apps_page_container, "apps", "Apps", "system-software-install-symbolic"
        )

        self.ai_page_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.ai_page_container.append(self._build_ai_page())
        self.view_stack.add_titled_with_icon(
            self.ai_page_container, "ai", "IA", "applications-science-symbolic"
        )

        self.monitor_page_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.monitor_page_container.append(self._build_monitor_page())
        self.view_stack.add_titled_with_icon(
            self.monitor_page_container, "monitor", "Monitor", "utilities-system-monitor-symbolic"
        )

        self.maint_page_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.maint_page_container.append(self._build_maint_page())
        self.view_stack.add_titled_with_icon(
            self.maint_page_container, "maint", "Reparo", "edit-clear-all-symbolic"
        )

        self.view_stack.add_titled_with_icon(
            self._build_report_page(), "report", "Relatório", "document-properties-symbolic"
        )

        self.view_stack.add_titled_with_icon(
            self._build_zram_page(), "zram", "ZRAM", "drive-harddisk-symbolic"
        )

        self.view_stack.add_titled_with_icon(
            self._build_btrfs_page(), "btrfs", "BTRFS", "folder-saved-search-symbolic"
        )

        self.view_stack.add_titled_with_icon(
            self._build_grub_page(), "grub", "GRUB", "system-run-symbolic"
        )

        toolbar_view.add_bottom_bar(self._build_donation_footer())

    def _build_live_terminal_drawer(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=18, margin_end=18, margin_bottom=4)
        self.terminal_expander = Gtk.Expander(label="Terminal de Execução e Logs em Tempo Real")
        self.terminal_expander.set_expanded(False)

        term_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=4)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl_path = Gtk.Label(label=f"Arquivo: {LOG_FILE}", xalign=0, hexpand=True)
        lbl_path.add_css_class("dim-label")
        lbl_path.add_css_class("caption")

        btn_clear_term = Gtk.Button(label="Limpar Tela")
        btn_clear_term.add_css_class("flat")
        btn_clear_term.connect("clicked", lambda _: self.terminal_buffer.set_text(""))

        btn_open_log = Gtk.Button(label="Abrir Arquivo de Log")
        btn_open_log.add_css_class("flat")
        btn_open_log.connect("clicked", lambda _: self._open_log_file())

        bar.append(lbl_path)
        bar.append(btn_clear_term)
        bar.append(btn_open_log)
        term_inner.append(bar)

        self.terminal_buffer = Gtk.TextBuffer()
        self.terminal_view = Gtk.TextView(
            buffer=self.terminal_buffer,
            editable=False,
            cursor_visible=False,
            monospace=True,
            wrap_mode=Gtk.WrapMode.WORD_CHAR,
            top_margin=6,
            bottom_margin=6,
            left_margin=8,
            right_margin=8,
        )
        scrolled = Gtk.ScrolledWindow(min_content_height=120, max_content_height=165, hexpand=True)
        scrolled.add_css_class("card")
        scrolled.set_child(self.terminal_view)
        term_inner.append(scrolled)

        self.terminal_expander.set_child(term_inner)
        box.append(self.terminal_expander)
        return box

    def _add_doc_link(self, page: Adw.PreferencesPage, title: str, url: str) -> None:
        doc_group = Adw.PreferencesGroup()
        row = Adw.ActionRow(title=title, subtitle=url)
        row.add_prefix(Gtk.Image.new_from_icon_name("web-browser-symbolic"))
        btn_link = Gtk.LinkButton.new_with_label(url, "Abrir Documentação")
        btn_link.set_valign(Gtk.Align.CENTER)
        row.add_suffix(btn_link)
        doc_group.add(row)
        page.add(doc_group)

    def _notify(self, message: str) -> None:
        toast = Adw.Toast.new(message)
        toast.set_timeout(4)
        self.toast_overlay.add_toast(toast)

    # --- ABA: LIMPEZA (ASSÍNCRONA EM BAIXA PRIORIDADE) ---
    def _reload_caches_page(self) -> None:
        def worker():
            try:
                os.nice(15)
            except OSError:
                pass
            targets = scan_all_caches()

            def _apply():
                self.cache_targets = targets
                while child := self.caches_page_container.get_first_child():
                    self.caches_page_container.remove(child)
                self.caches_page_container.append(self._build_caches_page())
                return False

            GLib.idle_add(_apply)

        threading.Thread(target=worker, daemon=True).start()

    def _build_caches_page(self) -> Gtk.Widget:
        page = style_wide_page(Adw.PreferencesPage())
        total_cache_mb = round(sum(c.cache_size_mb for c in self.cache_targets), 2)
        status_title = (
            f"Limpeza de Caches (Total detectado: {total_cache_mb:.2f} MB)"
            if self.cache_targets
            else "Limpeza de Caches (Calculando em segundo plano...)"
        )

        top_group = Adw.PreferencesGroup(
            title=status_title,
            description="Avalia e limpa caches de Navegadores, Steam, Softwares do Usuário e /var/cache do Sistema.",
        )
        page.add(top_group)

        self.switch_clear_cookies = Adw.SwitchRow(
            title="Incluir Cookies e Sessões Ativas nos Navegadores (Desloga sites)",
            subtitle="Mantenha desativado para limpar apenas arquivos temporários e caches sem perder logins.",
        )
        self.switch_clear_cookies.add_prefix(make_brand_badge("cache"))
        top_group.add(self.switch_clear_cookies)

        row_actions = Adw.ActionRow(
            title="Ações Globais de Cache",
            subtitle="Atualize a leitura do disco ou limpe todos os caches listados abaixo de uma só vez.",
        )
        row_actions.add_prefix(make_brand_badge("cache"))
        btn_recalc = Gtk.Button(label="Recalcular Tamanhos", valign=Gtk.Align.CENTER)
        btn_recalc.connect(
            "clicked",
            lambda _: (
                self._write_log("Limpeza", "Recalculando tamanhos de cache em baixa prioridade..."),
                self._reload_caches_page(),
            ),
        )

        btn_clean_all_caches = Gtk.Button(
            label=f"Limpar Todos os Caches ({total_cache_mb:.1f} MB)",
            valign=Gtk.Align.CENTER,
        )
        btn_clean_all_caches.add_css_class("suggested-action")
        btn_clean_all_caches.connect("clicked", lambda _: self._clean_all_caches())

        row_actions.add_suffix(btn_recalc)
        row_actions.add_suffix(btn_clean_all_caches)
        top_group.add(row_actions)

        cat_titles = [
            ("browser", "Caches de Navegadores Detectados"),
            ("app", "Caches da Steam e Softwares do Usuário (~/.cache)"),
            ("system", "Caches de Pacotes e Softwares do Sistema (/var/cache)"),
        ]

        for cat_key, cat_label in cat_titles:
            cat_items = [c for c in self.cache_targets if c.category == cat_key]
            if not cat_items:
                continue
            grp = Adw.PreferencesGroup(title=cat_label)
            page.add(grp)

            for target in cat_items:
                row = Adw.ActionRow(
                    title=f"{target.name}  —  {target.cache_size_mb:.2f} MB",
                    subtitle=target.description,
                )
                row.add_prefix(make_brand_badge(target.key))
                btn = Gtk.Button(label=f"Limpar ({target.cache_size_mb:.1f} MB)", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _b, t=target: self._clean_single_cache_target(t))
                row.add_suffix(btn)
                grp.add(row)

        return page

    def _clean_single_cache_target(self, target: CacheTargetInfo) -> None:
        if target.requires_root:
            self._run_async(
                "Limpeza",
                {"action": "clean_var_cache"},
                on_done=lambda ok, msg: (self._reload_caches_page(), self._notify(msg if ok else f"Erro: {msg}")),
            )
            return

        self._write_log("Limpeza", f"Limpando {target.name} ({target.cache_size_mb:.2f} MB)...")
        for p in target.cache_paths:
            if p.exists():
                for child in p.iterdir() if p.is_dir() else [p]:
                    if child.is_dir():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink(missing_ok=True)

        if target.category == "browser" and self.switch_clear_cookies.get_active():
            for c in target.cookie_paths:
                c.unlink(missing_ok=True)

        self._write_log("Limpeza", f"Concluído: {target.name} ({target.cache_size_mb:.2f} MB liberados).")
        self._reload_caches_page()
        self._notify(f"Cache limpo: {target.name}!")

    def _clean_all_caches(self) -> None:
        self._write_log("Limpeza", "Iniciando limpeza completa de todos os caches...")
        has_system = False
        for target in self.cache_targets:
            if target.requires_root:
                has_system = True
                continue
            for p in target.cache_paths:
                if p.exists():
                    for child in p.iterdir() if p.is_dir() else [p]:
                        if child.is_dir():
                            shutil.rmtree(child, ignore_errors=True)
                        else:
                            child.unlink(missing_ok=True)
            if target.category == "browser" and self.switch_clear_cookies.get_active():
                for c in target.cookie_paths:
                    c.unlink(missing_ok=True)
            self._write_log("Limpeza", f"• {target.name}: {target.cache_size_mb:.2f} MB limpos.")

        if has_system:
            self._run_async(
                "Limpeza",
                {"action": "clean_var_cache"},
                on_done=lambda ok, msg: (self._reload_caches_page(), self._notify("Todos os caches foram limpos!")),
            )
        else:
            self._reload_caches_page()
            self._notify("Todos os caches do usuário foram limpos!")

    # --- ABA: APPS RECOMENDADOS ---
    def _reload_apps_page(self) -> None:
        self.env_status = scan_environment()
        while child := self.apps_page_container.get_first_child():
            self.apps_page_container.remove(child)
        self.apps_page_container.append(self._build_apps_page())

    def _build_apps_page(self) -> Gtk.Widget:
        page = style_wide_page(Adw.PreferencesPage())
        pm_label = self.env_status.pkg_manager.upper()

        compare_group = Adw.PreferencesGroup(
            title="Entenda os Formatos de Aplicativos no Linux",
            description="Escolha entre instalação Nativa ou Flatpak conforme a sua preferência de desempenho e isolamento.",
        )
        page.add(compare_group)

        row_native_info = Adw.ActionRow(
            title=f"★ Pacote Nativo ({pm_label}: DEB / RPM / AUR) — Menor Consumo de Recursos",
            subtitle="Compartilha as bibliotecas já instaladas no sistema: abre mais rápido, ocupa muito menos espaço em disco e consome menos memória RAM.",
        )
        row_native_info.add_prefix(Gtk.Image.new_from_icon_name("emblem-ok-symbolic"))
        compare_group.add(row_native_info)

        row_fp_info = Adw.ActionRow(
            title="Flatpak (Flathub) — Sandboxing e Versões Sempre Recentes",
            subtitle="Roda isolado do sistema com runtimes próprios. Ótimo para apps novos sem alterar dependências do sistema, porém ocupa mais espaço em disco e RAM.",
        )
        row_fp_info.add_prefix(Gtk.Image.new_from_icon_name("package-x-generic-symbolic"))
        compare_group.add(row_fp_info)

        row_snap_info = Adw.ActionRow(
            title="Snap (Canonical) — Contêineres Montados em Loop",
            subtitle="Pacotes autocontidos com atualização automática em segundo plano; costuma ter inicialização mais lenta e maior uso de armazenamento.",
        )
        row_snap_info.add_prefix(Gtk.Image.new_from_icon_name("dialog-information-symbolic"))
        compare_group.add(row_snap_info)

        ess_group = Adw.PreferencesGroup(
            title=f"Essenciais de Sistema ({self.env_status.distro_name} • Pacotes {pm_label})",
            description="Repositórios fundamentais, suporte universal a aplicativos e ferramentas do ambiente gráfico.",
        )
        page.add(ess_group)

        if self.env_status.pkg_manager == "rpm":
            rpmf_sub = (
                "RPM Fusion Free e Nonfree já estão ativos."
                if self.env_status.rpmfusion_installed
                else "Recomendado para Fedora/RPM: habilita codecs multimídia, drivers NVIDIA e Steam."
            )
            row_rpmf = Adw.ActionRow(title="Repositórios RPM Fusion (Free + Nonfree)", subtitle=rpmf_sub)
            row_rpmf.add_prefix(make_brand_badge("fedy"))
            btn_rpmf_inst = Gtk.Button(label="Instalar RPM Fusion", valign=Gtk.Align.CENTER)
            btn_rpmf_inst.add_css_class("suggested-action")
            btn_rpmf_inst.connect(
                "clicked",
                lambda _: self._run_async(
                    "Apps",
                    {"action": "ecosystem", "target": "rpmfusion", "mode": "install"},
                    on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
                ),
            )
            btn_rpmf_rem = Gtk.Button(label="Remover", valign=Gtk.Align.CENTER)
            btn_rpmf_rem.add_css_class("destructive-action")
            btn_rpmf_rem.set_visible(self.env_status.rpmfusion_installed)
            btn_rpmf_rem.connect(
                "clicked",
                lambda _: self._run_async(
                    "Apps",
                    {"action": "ecosystem", "target": "rpmfusion", "mode": "remove"},
                    on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
                ),
            )
            row_rpmf.add_suffix(btn_rpmf_inst)
            row_rpmf.add_suffix(btn_rpmf_rem)
            ess_group.add(row_rpmf)
        else:
            row_rpmf_na = Adw.ActionRow(
                title="Repositórios RPM Fusion",
                subtitle=f"Não aplicável: sua distribuição atual usa pacotes {pm_label} (exclusivo para sistemas RPM/Fedora).",
            )
            row_rpmf_na.add_prefix(Gtk.Image.new_from_icon_name("dialog-information-symbolic"))
            ess_group.add(row_rpmf_na)

        fp_status = (
            "Flatpak e repositório Flathub já estão ativos."
            if (self.env_status.flatpak_installed and self.env_status.flathub_configured)
            else "Instala o suporte Flatpak e ativa o catálogo oficial Flathub."
        )
        row_fp = Adw.ActionRow(title="Suporte a Flatpak + Flathub", subtitle=fp_status)
        row_fp.add_prefix(Gtk.Image.new_from_icon_name("package-x-generic-symbolic"))
        btn_fp_inst = Gtk.Button(label="Instalar / Ativar", valign=Gtk.Align.CENTER)
        btn_fp_inst.add_css_class("suggested-action")
        btn_fp_inst.connect(
            "clicked",
            lambda _: self._run_async(
                "Apps",
                {"action": "ecosystem", "target": "flatpak", "mode": "install"},
                on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
            ),
        )
        btn_fp_rem = Gtk.Button(label="Remover", valign=Gtk.Align.CENTER)
        btn_fp_rem.add_css_class("destructive-action")
        btn_fp_rem.set_visible(self.env_status.flatpak_installed)
        btn_fp_rem.connect(
            "clicked",
            lambda _: self._run_async(
                "Apps",
                {"action": "ecosystem", "target": "flatpak", "mode": "remove"},
                on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
            ),
        )
        row_fp.add_suffix(btn_fp_inst)
        row_fp.add_suffix(btn_fp_rem)
        ess_group.add(row_fp)

        snap_status = (
            "Snap (snapd) detectado e ativo."
            if self.env_status.snap_installed
            else "Snap não detectado (ou removido e bloqueado)."
        )
        row_snap = Adw.ActionRow(title="Suporte a Pacotes Snap (snapd)", subtitle=snap_status)
        row_snap.add_prefix(Gtk.Image.new_from_icon_name("system-software-install-symbolic"))
        btn_snap_inst = Gtk.Button(label="Instalar Snapd", valign=Gtk.Align.CENTER)
        btn_snap_inst.connect(
            "clicked",
            lambda _: self._run_async(
                "Apps",
                {"action": "ecosystem", "target": "snap", "mode": "install"},
                on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
            ),
        )
        btn_snap_rem = Gtk.Button(label="Remover 100%", valign=Gtk.Align.CENTER)
        btn_snap_rem.add_css_class("destructive-action")
        btn_snap_rem.set_visible(self.env_status.snap_installed)
        btn_snap_rem.connect(
            "clicked",
            lambda _: self._run_async(
                "Apps",
                {"action": "ecosystem", "target": "snap", "mode": "remove"},
                on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
            ),
        )
        row_snap.add_suffix(btn_snap_inst)
        row_snap.add_suffix(btn_snap_rem)
        ess_group.add(row_snap)

        if self.env_status.is_gnome:
            gnome_sub = (
                "Recomendado para GNOME: instala GNOME Tweaks, Loja GNOME Software e Extensões do Nautilus."
                if not (self.env_status.gnome_tweaks_installed and self.env_status.gnome_software_installed and self.env_status.nautilus_ext_installed)
                else "GNOME Tweaks, GNOME Software e Extensões do Nautilus já estão instalados."
            )
            row_gnome = Adw.ActionRow(
                title="Software GNOME &amp; Personalização (Tweaks + Loja GNOME + Nautilus)",
                subtitle=gnome_sub,
            )
            row_gnome.add_prefix(make_brand_badge("evolution"))
            btn_gnome = Gtk.Button(label="Instalar Ferramentas GNOME", valign=Gtk.Align.CENTER)
            btn_gnome.add_css_class("suggested-action")
            btn_gnome.connect(
                "clicked",
                lambda _: self._run_async(
                    "Apps",
                    {"action": "ecosystem", "target": "gnome_tools", "mode": "install"},
                    on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
                ),
            )
            row_gnome.add_suffix(btn_gnome)
            ess_group.add(row_gnome)

        categories_order = [
            "Navegadores",
            "Multimídia, Imagem e Vídeo",
            "Jogos",
            "Escritório e Produtividade",
            "Clientes de E-mail",
            "Desenvolvimento / Utilitários",
        ]

        user_home = str(Path.home())
        user_name = getpass.getuser()

        for cat_name in categories_order:
            cat_items = [i for i in self.env_status.apps_catalog if i.category == cat_name]
            if not cat_items:
                continue

            cat_desc = ""
            if cat_name == "Clientes de E-mail":
                if self.env_status.is_gnome:
                    cat_desc = f"Ambiente detectado: {self.env_status.desktop_env} — Evolution destacado como recomendado."
                elif self.env_status.is_kde:
                    cat_desc = f"Ambiente detectado: {self.env_status.desktop_env} — KMail destacado como recomendado."
                else:
                    cat_desc = f"Ambiente detectado: {self.env_status.desktop_env} (não é GNOME nem KDE) — escolha entre Thunderbird, Evolution ou KMail."

            grp = Adw.PreferencesGroup(title=cat_name, description=cat_desc)
            page.add(grp)

            for item in cat_items:
                badge = " ★ Recomendado" if item.recommended else ""
                installed_badges = []
                if item.installed_native:
                    installed_badges.append(f"Nativo ({item.native_source})")
                if item.installed_flatpak:
                    installed_badges.append("Flatpak")
                status_tag = f"  •  [Instalado: {' + '.join(installed_badges)}]" if installed_badges else ""
                sub_text = item.availability_note if not item.available else f"{item.description}{status_tag}"

                row = Adw.ActionRow(
                    title=f"{GLib.markup_escape_text(item.name)}{badge}",
                    subtitle=GLib.markup_escape_text(sub_text),
                )
                row.add_prefix(make_brand_badge(item.id))

                if item.info_url:
                    btn_doc = Gtk.LinkButton.new_with_label(item.info_url, "Site / Instruções")
                    btn_doc.set_valign(Gtk.Align.CENTER)
                    row.add_suffix(btn_doc)

                if item.extra_action_id:
                    btn_extra = Gtk.Button(label=item.extra_action_label, valign=Gtk.Align.CENTER)
                    btn_extra.connect(
                        "clicked",
                        lambda _b, aid=item.id: self._run_async(
                            "Apps",
                            {
                                "action": "catalog_app",
                                "app_id": aid,
                                "mode": "purge_snap_flatpak",
                                "user_home": user_home,
                                "user_name": user_name,
                            },
                            on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
                        ),
                    )
                    row.add_suffix(btn_extra)

                if item.available:
                    if item.installed_native:
                        btn_rem_nat = Gtk.Button(label=f"Remover ({pm_label})", valign=Gtk.Align.CENTER)
                        btn_rem_nat.add_css_class("destructive-action")
                        btn_rem_nat.connect(
                            "clicked",
                            lambda _b, aid=item.id: self._run_async(
                                "Apps",
                                {
                                    "action": "catalog_app",
                                    "app_id": aid,
                                    "mode": "remove",
                                    "user_home": user_home,
                                    "user_name": user_name,
                                },
                                on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
                            ),
                        )
                        row.add_suffix(btn_rem_nat)
                    else:
                        btn_inst_nat = Gtk.Button(label=f"Instalar ({pm_label})", valign=Gtk.Align.CENTER)
                        btn_inst_nat.add_css_class("suggested-action")
                        btn_inst_nat.connect(
                            "clicked",
                            lambda _b, aid=item.id: self._run_async(
                                "Apps",
                                {
                                    "action": "catalog_app",
                                    "app_id": aid,
                                    "mode": "install",
                                    "user_home": user_home,
                                    "user_name": user_name,
                                },
                                on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
                            ),
                        )
                        row.add_suffix(btn_inst_nat)

                    if item.flatpak_id:
                        if item.installed_flatpak:
                            btn_rem_fp = Gtk.Button(label="Remover Flatpak", valign=Gtk.Align.CENTER)
                            btn_rem_fp.add_css_class("destructive-action")
                            btn_rem_fp.connect(
                                "clicked",
                                lambda _b, aid=item.id, fpid=item.flatpak_id: self._run_async(
                                    "Apps",
                                    {
                                        "action": "catalog_app",
                                        "app_id": aid,
                                        "flatpak_id": fpid,
                                        "mode": "remove_flatpak",
                                        "user_home": user_home,
                                        "user_name": user_name,
                                    },
                                    on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
                                ),
                            )
                            row.add_suffix(btn_rem_fp)
                        else:
                            btn_inst_fp = Gtk.Button(label="Instalar Flatpak", valign=Gtk.Align.CENTER)
                            btn_inst_fp.connect(
                                "clicked",
                                lambda _b, aid=item.id, fpid=item.flatpak_id: self._run_async(
                                    "Apps",
                                    {
                                        "action": "catalog_app",
                                        "app_id": aid,
                                        "flatpak_id": fpid,
                                        "mode": "install_flatpak",
                                        "user_home": user_home,
                                        "user_name": user_name,
                                    },
                                    on_done=lambda ok, msg: (self._reload_apps_page(), self._notify(msg if ok else f"Erro: {msg}")),
                                ),
                            )
                            row.add_suffix(btn_inst_fp)

                grp.add(row)

        return page

    # --- ABA: IA (GPUs NVIDIA / AMD / INTEL + PLATAFORMAS E IAs LOCAIS) ---
    def _reload_ai_page(self) -> None:
        while child := self.ai_page_container.get_first_child():
            self.ai_page_container.remove(child)
        self.ai_page_container.append(self._build_ai_page())

    def _build_ai_page(self) -> Gtk.Widget:
        page = style_wide_page(Adw.PreferencesPage())
        gpus = detect_gpus()
        detected_vendors = {g.vendor for g in gpus}
        drivers_status = check_ai_drivers_status()
        distro_fam = detect_distro_family()
        distro_label_map = {
            "ubuntu": "Ubuntu / Debian",
            "fedora": "Fedora / Red Hat",
            "suse": "openSUSE / SUSE",
            "cachyos": "CachyOS",
            "arch": "Arch Linux",
            "unknown": "Linux",
        }
        distro_pretty = distro_label_map.get(distro_fam, "Linux")
        user_home = str(Path.home())
        user_name = getpass.getuser()

        gpu_group = Adw.PreferencesGroup(
            title=f"Aceleração de GPU para IA ({distro_pretty})",
            description="Detecta automaticamente placas NVIDIA, AMD e Intel e prepara drivers proprietários, CUDA Cores, ROCm ou Level Zero.",
        )
        page.add(gpu_group)

        for g in gpus:
            row_det = Adw.ActionRow(
                title=f"GPU Detectada [{g.vendor}]: {GLib.markup_escape_text(g.name)}",
                subtitle=GLib.markup_escape_text(g.vram_or_status),
            )
            row_det.add_prefix(make_brand_badge(g.vendor.lower(), "video-display-symbolic"))
            gpu_group.add(row_det)

        gpu_cards = [
            (
                "NVIDIA",
                "NVIDIA — CUDA Cores + Driver Proprietário",
                f"Avalia e instala driver proprietário NVIDIA e suporte CUDA otimizado para {distro_pretty}.",
                "https://developer.nvidia.com/cuda-downloads",
            ),
            (
                "AMD",
                "AMD Radeon — Stack ROCm / HIP",
                "Instala runtime ROCm/HIP e permissões render/video para acelerar inferência em GPUs AMD.",
                "https://rocm.docs.amd.com/projects/install-on-linux/en/latest/",
            ),
            (
                "INTEL",
                "Intel Arc / Iris — Drivers Proprietários & Compute Runtime",
                "Instala Intel Level Zero, OpenCL Compute Runtime e media driver para aceleração Intel.",
                "https://dgpu-docs.intel.com/driver/installation.html",
            ),
        ]

        for vendor_key, title, desc, doc_url in gpu_cards:
            is_present = vendor_key in detected_vendors
            drv_ok, drv_msg = drivers_status.get(vendor_key, (False, ""))
            badge = " ★ DETECTADA NO SEU PC" if is_present else " (Não detectada no PCI)"
            status_tag = " [Driver/Runtime Ativo]" if drv_ok else ""

            support_note = ""
            if vendor_key == "AMD":
                support_note = amd_rocm_support_note([g.name for g in gpus if g.vendor.upper() == "AMD"])
            note_line = f"\nAviso: {support_note}" if support_note else ""

            row = Adw.ActionRow(
                title=GLib.markup_escape_text(f"{title}{badge}"),
                subtitle=GLib.markup_escape_text(f"{desc}\nStatus: {drv_msg}{status_tag}{note_line}"),
            )
            row.add_prefix(make_brand_badge(vendor_key.lower(), "video-display-symbolic"))

            btn_doc = Gtk.LinkButton.new_with_label(doc_url, "Docs")
            btn_doc.set_valign(Gtk.Align.CENTER)
            row.add_suffix(btn_doc)

            if vendor_key == "AMD" and is_present:
                ovr_active, ovr_val = rocm_override_status()
                btn_ovr = Gtk.Button(
                    label=f"Remover Override ({ovr_val})" if ovr_active else "Ativar Override ROCm (10.3.0)",
                    valign=Gtk.Align.CENTER,
                )
                btn_ovr.add_css_class("destructive-action" if ovr_active else "suggested-action")
                btn_ovr.connect(
                    "clicked",
                    lambda _b, act=ovr_active: self._run_async(
                        "IA / GPU",
                        {"action": "rocm_override", "enable": not act, "gfx_version": "10.3.0"},
                        on_done=lambda ok, msg: (self._reload_ai_page(), self._notify(msg if ok else f"Erro: {msg}")),
                    ),
                )
                row.add_suffix(btn_ovr)

            btn_install_gpu = Gtk.Button(
                label=f"Instalar {vendor_key}" + (" (Recomendado)" if is_present and not support_note else ""),
                valign=Gtk.Align.CENTER,
            )
            if is_present and not support_note:
                btn_install_gpu.add_css_class("suggested-action")
            btn_install_gpu.connect(
                "clicked",
                lambda _b, v=vendor_key: self._run_async(
                    "IA / GPU",
                    {"action": "ai_driver", "vendor": v, "distro": distro_fam, "user_name": user_name},
                    on_done=lambda ok, msg: (self._reload_ai_page(), self._notify(msg if ok else f"Erro: {msg}")),
                ),
            )
            row.add_suffix(btn_install_gpu)
            gpu_group.add(row)

        ai_apps_group = Adw.PreferencesGroup(
            title="Plataformas de IA Local (Meta Llama, Qwen, Google Gemma, DeepSeek & Voz)",
            description="Execute modelos de inteligência artificial 100% no seu computador, com opção Local/Nativa e Flatpak/Snap.",
        )
        page.add(ai_apps_group)

        for item in build_ai_apps_catalog():
            installed_tags = []
            if item.installed_local:
                installed_tags.append("Local")
            if item.installed_flatpak:
                installed_tags.append("Flatpak")
            if item.installed_snap:
                installed_tags.append("Snap")
            st_str = f"  •  [Instalado: {' + '.join(installed_tags)}]" if installed_tags else ""

            row = Adw.ActionRow(
                title=f"{GLib.markup_escape_text(item.name)}{st_str}",
                subtitle=GLib.markup_escape_text(item.description),
            )

            row.add_prefix(make_brand_badge(item.id, "applications-science-symbolic"))

            btn_info = Gtk.LinkButton.new_with_label(item.info_url, "Site / Docs")
            btn_info.set_valign(Gtk.Align.CENTER)
            row.add_suffix(btn_info)

            if item.has_local:
                if item.installed_local:
                    btn_rem_loc = Gtk.Button(label="Remover Local", valign=Gtk.Align.CENTER)
                    btn_rem_loc.add_css_class("destructive-action")
                    btn_rem_loc.connect(
                        "clicked",
                        lambda _b, aid=item.id: self._run_async(
                            "IA",
                            {"action": "ai_app", "app_id": aid, "mode": "remove_local", "user_home": user_home, "user_name": user_name},
                            on_done=lambda ok, msg: (self._reload_ai_page(), self._notify(msg if ok else f"Erro: {msg}")),
                        ),
                    )
                    row.add_suffix(btn_rem_loc)
                else:
                    btn_inst_loc = Gtk.Button(label=item.local_label, valign=Gtk.Align.CENTER)
                    btn_inst_loc.add_css_class("suggested-action")
                    btn_inst_loc.connect(
                        "clicked",
                        lambda _b, aid=item.id: self._run_async(
                            "IA",
                            {"action": "ai_app", "app_id": aid, "mode": "install_local", "user_home": user_home, "user_name": user_name},
                            on_done=lambda ok, msg: (self._reload_ai_page(), self._notify(msg if ok else f"Erro: {msg}")),
                        ),
                    )
                    row.add_suffix(btn_inst_loc)

            if item.flatpak_id:
                if item.installed_flatpak:
                    btn_rem_fp = Gtk.Button(label="Remover Flatpak", valign=Gtk.Align.CENTER)
                    btn_rem_fp.add_css_class("destructive-action")
                    btn_rem_fp.connect(
                        "clicked",
                        lambda _b, aid=item.id, fpid=item.flatpak_id: self._run_async(
                            "IA",
                            {"action": "ai_app", "app_id": aid, "flatpak_id": fpid, "mode": "remove_flatpak"},
                            on_done=lambda ok, msg: (self._reload_ai_page(), self._notify(msg if ok else f"Erro: {msg}")),
                        ),
                    )
                    row.add_suffix(btn_rem_fp)
                else:
                    btn_inst_fp = Gtk.Button(label="Instalar Flatpak", valign=Gtk.Align.CENTER)
                    btn_inst_fp.connect(
                        "clicked",
                        lambda _b, aid=item.id, fpid=item.flatpak_id: self._run_async(
                            "IA",
                            {"action": "ai_app", "app_id": aid, "flatpak_id": fpid, "mode": "install_flatpak"},
                            on_done=lambda ok, msg: (self._reload_ai_page(), self._notify(msg if ok else f"Erro: {msg}")),
                        ),
                    )
                    row.add_suffix(btn_inst_fp)

            if item.snap_name:
                if item.installed_snap:
                    btn_rem_sn = Gtk.Button(label="Remover Snap", valign=Gtk.Align.CENTER)
                    btn_rem_sn.add_css_class("destructive-action")
                    btn_rem_sn.connect(
                        "clicked",
                        lambda _b, aid=item.id, sn=item.snap_name: self._run_async(
                            "IA",
                            {"action": "ai_app", "app_id": aid, "snap_name": sn, "mode": "remove_snap"},
                            on_done=lambda ok, msg: (self._reload_ai_page(), self._notify(msg if ok else f"Erro: {msg}")),
                        ),
                    )
                    row.add_suffix(btn_rem_sn)
                else:
                    btn_inst_sn = Gtk.Button(label="Instalar Snap", valign=Gtk.Align.CENTER)
                    btn_inst_sn.connect(
                        "clicked",
                        lambda _b, aid=item.id, sn=item.snap_name: self._run_async(
                            "IA",
                            {"action": "ai_app", "app_id": aid, "snap_name": sn, "mode": "install_snap"},
                            on_done=lambda ok, msg: (self._reload_ai_page(), self._notify(msg if ok else f"Erro: {msg}")),
                        ),
                    )
                    row.add_suffix(btn_inst_sn)

            ai_apps_group.add(row)

        return page

    # --- ABA: MONITOR (CPU + REDE + ZRAM + DISCOS MONTADOS + FERRAMENTAS KDE/GNOME + GPU + JOURNAL) ---
    def _reload_monitor_page(self) -> None:
        while child := self.monitor_page_container.get_first_child():
            self.monitor_page_container.remove(child)
        self.monitor_page_container.append(self._build_monitor_page())

    def _build_monitor_page(self) -> Gtk.Widget:
        page = style_wide_page(Adw.PreferencesPage())
        pm_label = self.env_status.pkg_manager.upper()
        self._monitor_refresh_busy = False

        cpu_snap = collect_cpu_monitor_snapshot()
        cores_txt = (
            f"{cpu_snap.physical_cores} físicos / {cpu_snap.logical_cpus} lógicos"
            if cpu_snap.physical_cores
            else f"{cpu_snap.logical_cpus} lógicos"
        )
        avx_txt = ", ".join(cpu_snap.avx_active) if cpu_snap.avx_active else "Nenhuma extensão AVX detectada"
        feat_txt = ", ".join(cpu_snap.cpu_features_active) if cpu_snap.cpu_features_active else "Padrão"
        mitig_txt = (
            f"{len(cpu_snap.active_mitigations)} ativas ({', '.join(cpu_snap.active_mitigations[:4])}{'...' if len(cpu_snap.active_mitigations) > 4 else ''})"
            if cpu_snap.active_mitigations
            else "Nenhuma mitigação ativa reportada"
        )

        cpu_group = Adw.PreferencesGroup(
            title="Processador (CPU) — Uso, Clock, Temperatura, TDP, Tensões e Recursos",
            description=f"{cpu_snap.model} ({cpu_snap.architecture} • {cores_txt})",
        )
        page.add(cpu_group)

        self.row_cpu_usage_clock = Adw.ActionRow(
            title="Uso Atual e Frequência (Clock)",
            subtitle="Coletando uso e frequência dos núcleos...",
        )
        self.row_cpu_usage_clock.add_prefix(make_brand_badge(cpu_snap.vendor, "utilities-system-monitor-symbolic"))
        cpu_group.add(self.row_cpu_usage_clock)

        self.progress_cpu = Gtk.ProgressBar(show_text=True, margin_top=6, margin_bottom=6)
        cpu_group.add(self.progress_cpu)

        self.row_cpu_thermal_power = Adw.ActionRow(
            title="Temperatura, TDP / Limite de Potência e Tensões",
            subtitle="Lendo sensores hwmon / powercap / lm-sensors...",
        )
        self.row_cpu_thermal_power.add_prefix(
            resolve_theme_icon(
                ["sensors-temperature-symbolic", "weather-clear-symbolic", "utilities-system-monitor-symbolic"],
                size=22,
            )
        )
        cpu_group.add(self.row_cpu_thermal_power)

        row_cpu_specs = Adw.ActionRow(
            title="Cache e Governor de Energia",
            subtitle=GLib.markup_escape_text(f"Cache: {cpu_snap.cache_summary}  •  Governor: {cpu_snap.governor}"),
        )
        row_cpu_specs.add_prefix(Gtk.Image.new_from_icon_name("dialog-information-symbolic"))
        cpu_group.add(row_cpu_specs)

        row_cpu_avx = Adw.ActionRow(
            title="Extensões Vetoriais e Recursos Técnicos Ativos",
            subtitle=GLib.markup_escape_text(f"Vetorial/IA: {avx_txt}\nInstruções/Virt: {feat_txt}"),
        )
        row_cpu_avx.add_prefix(Gtk.Image.new_from_icon_name("emblem-ok-symbolic"))
        cpu_group.add(row_cpu_avx)

        row_cpu_mitig = Adw.ActionRow(
            title="Mitigações de Segurança do Kernel",
            subtitle=GLib.markup_escape_text(mitig_txt),
        )
        row_cpu_mitig.add_prefix(Gtk.Image.new_from_icon_name("security-high-symbolic"))
        cpu_group.add(row_cpu_mitig)

        net_group = Adw.PreferencesGroup(
            title="Placas de Rede — Identificação, Link e Consumo em Tempo Real",
            description="Monitora interfaces Ethernet, Wi-Fi e virtuais com taxas instantâneas de download/upload.",
        )
        page.add(net_group)
        self.net_iface_rows: dict[str, Adw.ActionRow] = {}

        net_ifaces = collect_network_interfaces_snapshot()
        if not net_ifaces:
            row_no_net = Adw.ActionRow(
                title="Nenhuma interface de rede ativa detectada",
                subtitle="Verifique /sys/class/net.",
            )
            row_no_net.add_prefix(Gtk.Image.new_from_icon_name("network-offline-symbolic"))
            net_group.add(row_no_net)
        else:
            for nic in net_ifaces:
                ip_txt = ", ".join(nic.ipv4) if nic.ipv4 else (nic.ipv6[0] if nic.ipv6 else "Sem IP")
                speed_txt = f"{nic.link_speed_mbps} Mbps" if nic.link_speed_mbps else "N/D"
                row_n = Adw.ActionRow(
                    title=GLib.markup_escape_text(f"{nic.iface} ({nic.kind})  •  Estado: {nic.state.upper()}"),
                    subtitle=GLib.markup_escape_text(
                        f"Driver: {nic.driver} | MAC: {nic.mac} | IP: {ip_txt} | Link: {speed_txt}\n"
                        f"Tráfego: ↓ {nic.rx_mbs:.2f} MB/s ({nic.rx_mbps:.1f} Mbps)  |  ↑ {nic.tx_mbs:.2f} MB/s ({nic.tx_mbps:.1f} Mbps)"
                    ),
                )
                icon_name = "network-wireless-symbolic" if nic.kind == "Wi-Fi" else "network-wired-symbolic"
                row_n.add_prefix(Gtk.Image.new_from_icon_name(icon_name))
                net_group.add(row_n)
                self.net_iface_rows[nic.iface] = row_n

        group = Adw.PreferencesGroup(title="Monitoramento ZRAM em Tempo Real (/sys/block/zram0/mm_stat)")
        page.add(group)

        self.row_mon_status = Adw.ActionRow(title="Status do ZRAM", subtitle="Verificando...")
        self.row_mon_orig = Adw.ActionRow(title="Dados Originais (Descomprimidos)", subtitle="0.0 MB")
        self.row_mon_compr = Adw.ActionRow(title="Dados Comprimidos", subtitle="0.0 MB")
        self.row_mon_used = Adw.ActionRow(title="RAM Física Ocupada (c/ metadados)", subtitle="0.0 MB")
        self.row_mon_saved = Adw.ActionRow(title="Economia Real de Memória", subtitle="0.0 MB (0.0x)")

        for r in (self.row_mon_status, self.row_mon_orig, self.row_mon_compr, self.row_mon_used, self.row_mon_saved):
            r.add_prefix(make_brand_badge("zram"))
            group.add(r)

        self.progress_zram = Gtk.ProgressBar(show_text=True, margin_top=12)
        group.add(self.progress_zram)

        gpu_group = Adw.PreferencesGroup(title="Análise de Placa de Vídeo (GPU)")
        page.add(gpu_group)
        for gpu in detect_gpus():
            row_g = Adw.ActionRow(
                title=f"[{gpu.vendor}] {GLib.markup_escape_text(gpu.name)}",
                subtitle=GLib.markup_escape_text(gpu.vram_or_status),
            )
            row_g.add_prefix(make_brand_badge(gpu.vendor.lower(), "video-display-symbolic"))
            gpu_group.add(row_g)

        disks_group = Adw.PreferencesGroup(
            title="Discos e Partições Montadas (Espaço Livre em Cada Volume)",
            description="Leitura em tempo real dos sistemas de arquivos montados no sistema.",
        )
        page.add(disks_group)

        for d in get_mounted_disks():
            row_d = Adw.ActionRow(
                title=f"Ponto de Montagem: {GLib.markup_escape_text(d.mountpoint)}  ({GLib.markup_escape_text(d.device)} • {d.fstype})",
                subtitle=f"Espaço Livre: {d.free_gb:.2f} GB  |  Usado: {d.used_gb:.2f} GB de {d.total_gb:.2f} GB ({d.used_percent:.1f}%)",
            )
            row_d.add_prefix(make_brand_badge("disk", "drive-harddisk-symbolic"))
            pbar = Gtk.ProgressBar(fraction=min(1.0, d.used_percent / 100.0), valign=Gtk.Align.CENTER)
            pbar.set_size_request(140, -1)
            row_d.add_suffix(pbar)
            disks_group.add(row_d)

        tools_group = Adw.PreferencesGroup(
            title="Ferramentas KDE & GNOME de Avaliação de Disco e Recursos",
            description="Verifica GNOME Resources, GNOME Disks, KDE Partition Manager, Baobab e Filelight com instalação Nativa ou Flatpak.",
        )
        page.add(tools_group)

        for tool in scan_monitor_tools():
            st_list = []
            if tool.installed_native:
                st_list.append(f"Nativo ({pm_label})")
            if tool.installed_flatpak:
                st_list.append("Flatpak")
            st_txt = f"  •  [Instalado: {' + '.join(st_list)}]" if st_list else "  •  [Não instalado]"

            row_t = Adw.ActionRow(
                title=f"{GLib.markup_escape_text(tool.name)}{st_txt}",
                subtitle=GLib.markup_escape_text(tool.description),
            )
            row_t.add_prefix(make_brand_badge(tool.id, "utilities-system-monitor-symbolic"))

            if tool.launch_cmd:
                btn_open = Gtk.Button(label="Abrir", valign=Gtk.Align.CENTER)
                btn_open.connect(
                    "clicked",
                    lambda _b, cmd=tool.launch_cmd: (
                        self._write_log("Monitor", f"Abrindo ferramenta: {cmd}"),
                        subprocess.Popen(cmd.split()),
                    ),
                )
                row_t.add_suffix(btn_open)

            if not tool.installed_native:
                btn_nat = Gtk.Button(label=f"Instalar ({pm_label})", valign=Gtk.Align.CENTER)
                btn_nat.add_css_class("suggested-action")
                btn_nat.connect(
                    "clicked",
                    lambda _b, tid=tool.id: self._run_async(
                        "Monitor",
                        {"action": "monitor_tool", "tool_id": tid, "mode": "install"},
                        on_done=lambda ok, msg: (self._reload_monitor_page(), self._notify(msg if ok else f"Erro: {msg}")),
                    ),
                )
                row_t.add_suffix(btn_nat)

            if tool.flatpak_id:
                if tool.installed_flatpak:
                    btn_fp_rem = Gtk.Button(label="Remover Flatpak", valign=Gtk.Align.CENTER)
                    btn_fp_rem.add_css_class("destructive-action")
                    btn_fp_rem.connect(
                        "clicked",
                        lambda _b, tid=tool.id, fpid=tool.flatpak_id: self._run_async(
                            "Monitor",
                            {"action": "monitor_tool", "tool_id": tid, "flatpak_id": fpid, "mode": "remove_flatpak"},
                            on_done=lambda ok, msg: (self._reload_monitor_page(), self._notify(msg if ok else f"Erro: {msg}")),
                        ),
                    )
                    row_t.add_suffix(btn_fp_rem)
                elif not tool.installed_native:
                    btn_fp = Gtk.Button(label="Instalar Flatpak", valign=Gtk.Align.CENTER)
                    btn_fp.connect(
                        "clicked",
                        lambda _b, tid=tool.id, fpid=tool.flatpak_id: self._run_async(
                            "Monitor",
                            {"action": "monitor_tool", "tool_id": tid, "flatpak_id": fpid, "mode": "install_flatpak"},
                            on_done=lambda ok, msg: (self._reload_monitor_page(), self._notify(msg if ok else f"Erro: {msg}")),
                        ),
                    )
                    row_t.add_suffix(btn_fp)

            tools_group.add(row_t)

        journal_group = Adw.PreferencesGroup(title="Logs de Sistema do Journal (systemd-journald)")
        page.add(journal_group)

        j_usage = get_journal_disk_usage()
        row_j = Adw.ActionRow(
            title=f"Tamanho Atual dos Logs do Journal: {j_usage}",
            subtitle="Visualize os últimos eventos do kernel/sistema ou reduza o tamanho dos logs antigos.",
        )
        row_j.add_prefix(make_brand_badge("journal"))
        btn_view_j = Gtk.Button(label="Ver Logs do Journal", valign=Gtk.Align.CENTER)
        btn_view_j.connect("clicked", self._on_view_journal_logs)

        btn_clean_j = Gtk.Button(label="Limpar Antigos (>3d)", valign=Gtk.Align.CENTER)
        btn_clean_j.connect(
            "clicked",
            lambda _: self._run_async(
                "Monitor",
                {"action": "clean", "user_home": str(Path.home()), "clean_trash_and_tmp": False, "clean_pkg_and_logs": True},
                on_done=lambda ok, msg: (self._reload_monitor_page(), self._notify("Logs antigos do Journal limpos!")),
            ),
        )
        row_j.add_suffix(btn_view_j)
        row_j.add_suffix(btn_clean_j)
        journal_group.add(row_j)

        self._add_doc_link(page, "Referência Oficial mm_stat — Kernel Linux", "https://docs.kernel.org/admin-guide/blockdev/zram.html#stats")
        return page

    def _on_view_journal_logs(self, _btn) -> None:
        self._write_log("Monitor / Journal", "Carregando últimas 60 linhas do journalctl em baixa prioridade...")
        if hasattr(self, "terminal_expander"):
            self.terminal_expander.set_expanded(True)

        def worker():
            try:
                os.nice(15)
            except OSError:
                pass
            res = subprocess.run(["journalctl", "-n", "60", "--no-pager"], text=True, capture_output=True)
            for line in res.stdout.splitlines():
                self._write_log("Journal", line)

        threading.Thread(target=worker, daemon=True).start()

    def _update_monitor(self) -> bool:
        if getattr(self, "_monitor_refresh_busy", False):
            return True
        self._monitor_refresh_busy = True

        def worker():
            try:
                stats = get_zram_stats()
                cpu_snap = collect_cpu_monitor_snapshot()
                net_snaps = collect_network_interfaces_snapshot()
            except Exception:
                GLib.idle_add(self._finish_monitor_tick)
                return

            def _apply_ui() -> bool:
                try:
                    if not stats.active:
                        self.row_mon_status.set_subtitle("Inativo")
                        self.progress_zram.set_fraction(0.0)
                        self.progress_zram.set_text("0%")
                    else:
                        frac = min(1.0, stats.orig_data_mb / stats.disksize_mb) if stats.disksize_mb > 0 else 0.0
                        self.row_mon_status.set_subtitle(f"Ativo | Algoritmo: {stats.current_algo} | Disco: {stats.disksize_mb} MB")
                        self.row_mon_orig.set_subtitle(f"{stats.orig_data_mb} MB")
                        self.row_mon_compr.set_subtitle(f"{stats.compr_data_mb} MB")
                        self.row_mon_used.set_subtitle(f"{stats.mem_used_mb} MB")
                        self.row_mon_saved.set_subtitle(f"{stats.saved_mb} MB (Taxa: {stats.compression_ratio}x)")
                        self.progress_zram.set_fraction(frac)
                        self.progress_zram.set_text(f"{frac * 100:.1f}% utilizado")

                    if cpu_snap.current_clock_avg_mhz is not None:
                        clk_txt = (
                            f"Médio: {cpu_snap.current_clock_avg_mhz:.0f} MHz "
                            f"(Mín: {cpu_snap.current_clock_min_mhz:.0f} / Máx: {cpu_snap.current_clock_max_mhz:.0f} MHz)"
                        )
                    else:
                        clk_txt = "Clock N/D"

                    self.row_cpu_usage_clock.set_subtitle(
                        GLib.markup_escape_text(f"Uso: {cpu_snap.usage_percent:.1f}%  •  {clk_txt}")
                    )
                    self.progress_cpu.set_fraction(min(1.0, cpu_snap.usage_percent / 100.0))
                    self.progress_cpu.set_text(f"CPU: {cpu_snap.usage_percent:.1f}%")

                    temp_str = (
                        ", ".join(f"{lbl}: {val:.1f}°C" for lbl, val in cpu_snap.temperatures_c[:3])
                        if cpu_snap.temperatures_c
                        else "Temp: N/D"
                    )
                    tdp_str = (
                        ", ".join(f"{lbl}: {val:.1f}W" for lbl, val in cpu_snap.tdp_watts[:2])
                        if cpu_snap.tdp_watts
                        else "TDP: N/D"
                    )
                    volt_str = (
                        ", ".join(f"{lbl}: {val:.3f}V" for lbl, val in cpu_snap.voltages_v[:3])
                        if cpu_snap.voltages_v
                        else "Tensões: N/D"
                    )
                    self.row_cpu_thermal_power.set_subtitle(
                        GLib.markup_escape_text(f"{temp_str}\n{tdp_str}  •  {volt_str}")
                    )

                    for nic in net_snaps:
                        row_n = self.net_iface_rows.get(nic.iface)
                        if not row_n:
                            continue
                        ip_txt = ", ".join(nic.ipv4) if nic.ipv4 else (nic.ipv6[0] if nic.ipv6 else "Sem IP")
                        speed_txt = f"{nic.link_speed_mbps} Mbps" if nic.link_speed_mbps else "N/D"
                        sensor_extras = []
                        if nic.temperature_c is not None:
                            sensor_extras.append(f"Temp: {nic.temperature_c:.1f}°C")
                        if nic.voltage_v is not None:
                            sensor_extras.append(f"Tensão: {nic.voltage_v:.3f}V")
                        extra_str = f" | {' • '.join(sensor_extras)}" if sensor_extras else ""

                        row_n.set_title(
                            GLib.markup_escape_text(f"{nic.iface} ({nic.kind})  •  Estado: {nic.state.upper()}")
                        )
                        row_n.set_subtitle(
                            GLib.markup_escape_text(
                                f"Driver: {nic.driver} | MAC: {nic.mac} | IP: {ip_txt} | Link: {speed_txt}{extra_str}\n"
                                f"Tráfego: ↓ {nic.rx_mbs:.2f} MB/s ({nic.rx_mbps:.1f} Mbps)  |  ↑ {nic.tx_mbs:.2f} MB/s ({nic.tx_mbps:.1f} Mbps)"
                            )
                        )
                finally:
                    self._monitor_refresh_busy = False
                return False

            GLib.idle_add(_apply_ui)

        threading.Thread(target=worker, daemon=True).start()
        return True

    def _finish_monitor_tick(self) -> bool:
        self._monitor_refresh_busy = False
        return False

    # --- ABA: REPARO & LIMPEZA PROFUNDA (ASSÍNCRONA EM BAIXA PRIORIDADE) ---
    def _reload_maint_page(self) -> None:
        def worker():
            try:
                os.nice(15)
            except OSError:
                pass
            info = scan_temp_and_trash()

            def _apply():
                self.temp_trash_info = info
                while child := self.maint_page_container.get_first_child():
                    self.maint_page_container.remove(child)
                self.maint_page_container.append(self._build_maint_page())
                return False

            GLib.idle_add(_apply)

        threading.Thread(target=worker, daemon=True).start()

    def _build_maint_page(self) -> Gtk.Widget:
        page = style_wide_page(Adw.PreferencesPage())
        tt = self.temp_trash_info

        if tt is None:
            eval_group = Adw.PreferencesGroup(
                title="Avaliação de Temporários Gerais e Lixeiras (Calculando em baixa prioridade...)",
                description="Analisando lixeiras, /tmp, /var/tmp e logs do systemd sem travar o sistema.",
            )
            page.add(eval_group)
            return page

        eval_group = Adw.PreferencesGroup(
            title=f"Avaliação de Temporários Gerais e Lixeiras (Total estimado: {tt.total_mb:.2f} MB)",
            description="Analisa todas as lixeiras (usuário, root e partições montadas), arquivos em /tmp, /var/tmp e logs do sistema.",
        )
        page.add(eval_group)

        r_trash = Adw.ActionRow(
            title="Todas as Lixeiras (Usuário, Root e Discos Externos)",
            subtitle=f"Espaço ocupado atualmente: {tt.user_trash_mb:.2f} MB",
        )
        r_trash.add_prefix(make_brand_badge("cache"))
        eval_group.add(r_trash)

        r_tmp = Adw.ActionRow(
            title="Temporários Gerais do Sistema (/tmp e /var/tmp)",
            subtitle=f"Espaço ocupado atualmente: {tt.system_tmp_mb:.2f} MB",
        )
        r_tmp.add_prefix(make_brand_badge("var_cache_pkg"))
        eval_group.add(r_tmp)

        r_jrn = Adw.ActionRow(
            title="Logs Antigos do Systemd (journald)",
            subtitle=f"Espaço ocupado atualmente: {tt.journal_mb:.2f} MB",
        )
        r_jrn.add_prefix(make_brand_badge("journal"))
        eval_group.add(r_jrn)

        clean_group = Adw.PreferencesGroup(
            title="Ações de Limpeza e Manutenção",
            description="Execute cada etapa separadamente ou utilize 'Limpar Tudo' para acionar todas as limpezas da aba.",
        )
        page.add(clean_group)

        row_trash_tmp = Adw.ActionRow(
            title="Esvaziar Todas as Lixeiras e Temporários Gerais (/tmp e /var/tmp)",
            subtitle=f"Libera aproximadamente {tt.user_trash_mb + tt.system_tmp_mb:.2f} MB (pede confirmação antes de apagar).",
        )
        row_trash_tmp.add_prefix(make_brand_badge("cache"))
        btn_trash_tmp = Gtk.Button(label=f"Limpar Lixeiras & Temp ({tt.user_trash_mb + tt.system_tmp_mb:.1f} MB)", valign=Gtk.Align.CENTER)
        btn_trash_tmp.connect("clicked", lambda _: self._confirm_and_clean(clean_trash=True, clean_pkg=False))
        row_trash_tmp.add_suffix(btn_trash_tmp)
        clean_group.add(row_trash_tmp)

        row_pkg_logs = Adw.ActionRow(
            title="Limpar Pacotes Órfãos (autoremove), Caches de Pacotes e Logs (journald)",
            subtitle=f"Remove dependências não utilizadas e reduz logs antigos ({tt.journal_mb:.2f} MB).",
        )
        row_pkg_logs.add_prefix(make_brand_badge("journal"))
        btn_pkg_logs = Gtk.Button(label="Limpar Pacotes & Logs", valign=Gtk.Align.CENTER)
        btn_pkg_logs.connect("clicked", lambda _: self._confirm_and_clean(clean_trash=False, clean_pkg=True))
        row_pkg_logs.add_suffix(btn_pkg_logs)
        clean_group.add(row_pkg_logs)

        row_clean_all = Adw.ActionRow(
            title="Limpar Tudo (Executa Todas as Limpezas Acima)",
            subtitle=f"Esvazia todas as lixeiras, limpa /tmp, /var/tmp, caches de pacotes, pacotes órfãos e logs ({tt.total_mb:.2f} MB).",
        )
        row_clean_all.add_prefix(make_brand_badge("var_cache_pkg"))
        btn_reaval = Gtk.Button(label="Reavaliar", valign=Gtk.Align.CENTER)
        btn_reaval.connect("clicked", lambda _: (self._write_log("Reparo", "Reavaliando temporários e lixeiras em baixa prioridade..."), self._reload_maint_page()))

        btn_clean_all = Gtk.Button(label=f"Limpar Tudo ({tt.total_mb:.1f} MB)", valign=Gtk.Align.CENTER)
        btn_clean_all.add_css_class("suggested-action")
        btn_clean_all.connect("clicked", lambda _: self._confirm_and_clean(clean_trash=True, clean_pkg=True))

        row_clean_all.add_suffix(btn_reaval)
        row_clean_all.add_suffix(btn_clean_all)
        clean_group.add(row_clean_all)

        repair_group = Adw.PreferencesGroup(
            title="Reparo de Pacotes Quebrados (DEB / RPM / Arch)",
            description="Executa dpkg --configure -a, apt-get install -f, limpa travas órfãs ou reconstrói banco RPM.",
        )
        btn_repair = Gtk.Button(label="Corrigir Pacotes", valign=Gtk.Align.CENTER)
        btn_repair.connect("clicked", self._on_repair_clicked)
        row_repair = Adw.ActionRow(title="Diagnosticar e Reparar Gerenciador de Pacotes")
        row_repair.add_prefix(make_brand_badge("var_cache_pkg"))
        row_repair.add_suffix(btn_repair)
        repair_group.add(row_repair)
        page.add(repair_group)

        self._add_doc_link(page, "Manual Oficial Systemd — journalctl", "https://manpages.ubuntu.com/manpages/noble/man1/journalctl.1.html")
        return page

    def _confirm_and_clean(self, clean_trash: bool, clean_pkg: bool) -> None:
        tt = self.temp_trash_info or scan_temp_and_trash()
        items_desc = []
        if clean_trash:
            items_desc.append(f"• Todas as Lixeiras (Usuário, Root e Discos): {tt.user_trash_mb:.2f} MB")
            items_desc.append(f"• Temporários Gerais (/tmp e /var/tmp): {tt.system_tmp_mb:.2f} MB")
        if clean_pkg:
            items_desc.append(f"• Logs antigos do journald ({tt.journal_mb:.2f} MB), caches de pacotes e pacotes órfãos")

        dialog = Adw.MessageDialog(
            transient_for=self,
            heading="Confirmar Limpeza do Sistema?",
            body="Os seguintes itens serão removidos permanentemente:\n\n" + "\n".join(items_desc),
        )
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("confirm", "Confirmar e Limpar")
        dialog.set_response_appearance("confirm", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")

        def _on_resp(dlg, response: str) -> None:
            if response != "confirm":
                self._write_log("Reparo", "Limpeza cancelada pelo usuário na janela de confirmação.")
                return
            self._run_async(
                "Reparo",
                {
                    "action": "clean",
                    "user_home": str(Path.home()),
                    "clean_trash_and_tmp": clean_trash,
                    "clean_pkg_and_logs": clean_pkg,
                },
                on_done=lambda ok, msg: (
                    self._reload_maint_page(),
                    self._notify("Limpeza concluída com sucesso!" if ok else f"Erro: {msg}"),
                ),
            )

        dialog.connect("response", _on_resp)
        dialog.present()

    def _on_repair_clicked(self, btn: Gtk.Button) -> None:
        btn.set_sensitive(False)
        self._run_async(
            "Reparo",
            {"action": "repair"},
            on_done=lambda ok, msg: (
                btn.set_sensitive(True),
                self._notify("Reparo concluído!" if ok else f"Erro: {msg}"),
            ),
        )

    # --- ABA: RELATÓRIO COMPLETO + BENCHMARK 40s (PI + CRIPTOGRAFIA/COMPACTAÇÃO) + BOTÃO PARAR ---
    def _build_report_page(self) -> Gtk.Widget:
        page = style_wide_page(Adw.PreferencesPage())
        self.bench_stop_event = threading.Event()

        bench_group = Adw.PreferencesGroup(
            title="Avaliação de Desempenho de CPU (Padrão 40s: PI + Criptografia SHA-256/BLAKE2b + Compactação)",
            description="Ciclo padrão de 40s: 10s PI Single-Thread + 10s PI Multi-Thread + 10s Criptografia/Compactação Single + 10s Multi-Thread.",
        )
        page.add(bench_group)

        self.spin_bench_seconds = Adw.SpinRow.new_with_range(4, 160, 4)
        self.spin_bench_seconds.set_title("Duração Total do Teste (segundos)")
        self.spin_bench_seconds.set_subtitle("Padrão: 40 segundos (dividido igualmente entre as 4 etapas de CPU).")
        self.spin_bench_seconds.set_value(40)
        self.spin_bench_seconds.add_prefix(make_brand_badge("zram"))

        self.btn_run_default_bench = Gtk.Button(label="Executar Teste Padrão (40s)", valign=Gtk.Align.CENTER)
        self.btn_run_default_bench.add_css_class("suggested-action")
        self.btn_run_default_bench.connect("clicked", lambda _: self._on_run_cpu_benchmark(force_40s=True))

        self.btn_run_bench = Gtk.Button(label="Executar Personalizado", valign=Gtk.Align.CENTER)
        self.btn_run_bench.connect("clicked", lambda _: self._on_run_cpu_benchmark(force_40s=False))

        self.btn_stop_bench = Gtk.Button(label="Parar Teste", valign=Gtk.Align.CENTER)
        self.btn_stop_bench.add_css_class("destructive-action")
        self.btn_stop_bench.set_sensitive(False)
        self.btn_stop_bench.connect("clicked", self._on_stop_cpu_benchmark)

        self.spin_bench_seconds.add_suffix(self.btn_run_default_bench)
        self.spin_bench_seconds.add_suffix(self.btn_run_bench)
        self.spin_bench_seconds.add_suffix(self.btn_stop_bench)
        bench_group.add(self.spin_bench_seconds)

        self.row_bench_status = Adw.ActionRow(
            title="Resultado do Último Teste",
            subtitle="Nenhum teste executado ainda nesta sessão.",
        )
        self.row_bench_status.add_prefix(Gtk.Image.new_from_icon_name("utilities-system-monitor-symbolic"))
        bench_group.add(self.row_bench_status)

        export_group = Adw.PreferencesGroup(
            title="Exportação e Visualização do Relatório Completo",
            description="Salve o inventário completo (configurações, GPU, dispositivos PCI, discos e benchmark) em HTML interativo, TXT ou CSV.",
        )
        page.add(export_group)

        controls_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10, margin_top=4, margin_bottom=4)

        btn_refresh = Gtk.Button(label="Atualizar Dados")
        btn_refresh.connect("clicked", lambda _: self._refresh_report_sections())

        btn_expand_all = Gtk.Button(label="+ Expandir Tudo")
        btn_expand_all.connect("clicked", lambda _: self._set_report_expanders(True))

        btn_collapse_all = Gtk.Button(label="− Compactar Tudo")
        btn_collapse_all.connect("clicked", lambda _: self._set_report_expanders(False))

        btn_exp_html = Gtk.Button(label="Exportar HTML (c/ Logo e Filtro)")
        btn_exp_html.add_css_class("suggested-action")
        btn_exp_html.connect("clicked", lambda _: self._export_report_file("html"))

        btn_exp_txt = Gtk.Button(label="Exportar TXT")
        btn_exp_txt.connect("clicked", lambda _: self._export_report_file("txt"))

        btn_exp_csv = Gtk.Button(label="Exportar CSV")
        btn_exp_csv.connect("clicked", lambda _: self._export_report_file("csv"))

        for b in (btn_refresh, btn_expand_all, btn_collapse_all, Gtk.Box(hexpand=True), btn_exp_html, btn_exp_txt, btn_exp_csv):
            controls_box.append(b)
        export_group.add(controls_box)

        self.report_details_group = Adw.PreferencesGroup(
            title="Detalhamento do Sistema, Hardware PCI, GPU e Discos",
        )
        page.add(self.report_details_group)
        self.report_expander_rows: list[Adw.ExpanderRow] = []

        self._refresh_report_sections()
        return page

    def _on_run_cpu_benchmark(self, force_40s: bool = True) -> None:
        if force_40s:
            self.spin_bench_seconds.set_value(40)
        secs = 40 if force_40s else int(self.spin_bench_seconds.get_value())
        self.bench_stop_event.clear()
        self.btn_run_default_bench.set_sensitive(False)
        self.btn_run_bench.set_sensitive(False)
        self.btn_stop_bench.set_sensitive(True)
        self.row_bench_status.set_subtitle(f"Iniciando benchmark de CPU ({secs}s)... Aguarde.")
        self._write_log("Relatório / Benchmark", f"Iniciando benchmark de CPU ({secs}s: PI + Criptografia/Compactação)...")

        def _on_progress(step_msg: str) -> None:
            self._write_log("Benchmark", step_msg)
            GLib.idle_add(self.row_bench_status.set_subtitle, step_msg)

        def worker():
            res = run_cpu_pi_benchmark(secs, stop_event=self.bench_stop_event, progress_cb=_on_progress)
            GLib.idle_add(self._on_cpu_benchmark_done, res)

        threading.Thread(target=worker, daemon=True).start()

    def _on_stop_cpu_benchmark(self, _btn) -> None:
        self.bench_stop_event.set()
        self.btn_stop_bench.set_sensitive(False)
        self.row_bench_status.set_subtitle("Interrompendo benchmark de CPU...")
        self._write_log("Relatório / Benchmark", "Solicitação de parada enviada pelo usuário.")

    def _on_cpu_benchmark_done(self, res: CpuBenchmarkResult) -> None:
        self.last_bench_result = res
        self.btn_run_default_bench.set_sensitive(True)
        self.btn_run_bench.set_sensitive(True)
        self.btn_stop_bench.set_sensitive(False)

        if res.aborted:
            summary = f"Teste interrompido pelo usuário após {res.duration_seconds}s."
            self.row_bench_status.set_subtitle(summary)
            self._write_log("Relatório / Benchmark", summary)
            self._notify("Benchmark de CPU interrompido.")
            return

        summary = (
            f"Pontuação: {res.score_total} pts ({res.duration_seconds}s)  |  "
            f"PI Single: {res.pi_single_ops_sec:,.1f} ops/s  |  PI Multi ({res.cpu_cores}T): {res.pi_multi_ops_sec:,.1f} ops/s  |  "
            f"Cripto Single: {res.crypto_single_mb_sec:,.1f} MB/s  |  Cripto+Comp Multi: {res.crypto_comp_multi_mb_sec:,.1f} MB/s"
        )
        self.row_bench_status.set_subtitle(summary)
        self._write_log("Relatório / Benchmark", f"Concluído: {summary}")
        self._refresh_report_sections()
        self._notify(f"Benchmark concluído! Pontuação: {res.score_total} pts.")

    def _refresh_report_sections(self) -> None:
        self.profile = analyze_system()
        self.btrfs_mounts = scan_btrfs_mounts()
        self.grub_cfg = read_grub_config()
        self.env_status = scan_environment()

        browser_as_info = [c for c in self.cache_targets if c.category == "browser"]
        cpu_snap = collect_cpu_monitor_snapshot()
        gpu_vendors = [g.vendor for g in detect_gpus()]
        self.report_sections = build_full_report_sections(
            self.profile,
            self.btrfs_mounts,
            self.grub_cfg,
            browser_as_info,
            self.env_status,
            self.last_bench_result,
            cpu_monitor=cpu_snap,
            net_interfaces=collect_network_interfaces_snapshot(),
            zram_stats=get_zram_stats(),
            mounted_disks=get_mounted_disks(),
        )

        for exp in self.report_expander_rows:
            self.report_details_group.remove(exp)
        self.report_expander_rows.clear()

        for sec in self.report_sections:
            exp = Adw.ExpanderRow(
                title=GLib.markup_escape_text(sec.title),
                subtitle=f"{len(sec.rows)} registros detectados",
            )
            exp.add_prefix(make_report_section_icon(sec.title, cpu_snap.vendor, gpu_vendors))
            exp.set_expanded(True)
            for k, v in sec.rows:
                r = Adw.ActionRow(
                    title=GLib.markup_escape_text(k),
                    subtitle=GLib.markup_escape_text(v),
                )
                r.add_prefix(make_report_row_icon(k, v, cpu_snap.vendor, gpu_vendors))
                exp.add_row(r)
            self.report_details_group.add(exp)
            self.report_expander_rows.append(exp)

    def _set_report_expanders(self, expanded: bool) -> None:
        for exp in self.report_expander_rows:
            exp.set_expanded(expanded)

    def _export_report_file(self, fmt: str) -> None:
        self._refresh_report_sections()
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = Path.home() / "Documentos" if (Path.home() / "Documentos").exists() else Path.home()
        out_path = out_dir / f"relatorio_xinux_{ts}.{fmt}"

        if fmt == "html":
            content = export_report_html(self.report_sections, APP_VERSION, LOGO_SVG)
        elif fmt == "csv":
            content = export_report_csv(self.report_sections)
        else:
            content = export_report_txt(self.report_sections, APP_VERSION)

        out_path.write_text(content, encoding="utf-8")
        self._write_log("Relatório", f"Relatório exportado em {fmt.upper()}: {out_path}")
        self._notify(f"Relatório salvo em: {out_path}")
        if fmt == "html":
            webbrowser.open(out_path.as_uri())

    # --- ABA: ZRAM & SWAPFILE ---
    def _build_zram_page(self) -> Gtk.Widget:
        page = style_wide_page(Adw.PreferencesPage())

        hw_group = Adw.PreferencesGroup(title="Hardware Detectado")
        page.add(hw_group)

        r_cpu = Adw.ActionRow(title="Núcleos de Processamento (CPU)", subtitle=f"{self.profile.cpu_cores} núcleos lógicos")
        r_cpu.add_prefix(make_brand_badge("zram"))
        hw_group.add(r_cpu)

        r_ram = Adw.ActionRow(title="Memória RAM Total", subtitle=f"{self.profile.ram_total_gb} GB ({self.profile.ram_total_mb} MB)")
        r_ram.add_prefix(make_brand_badge("zram"))
        hw_group.add(r_ram)

        r_zswap = Adw.ActionRow(
            title="Zswap do Kernel",
            subtitle="Ativo (será desativado para evitar conflito com ZRAM)" if self.profile.zswap_enabled else "Inativo (ZRAM recomendado)",
        )
        r_zswap.add_prefix(make_brand_badge("zram"))
        hw_group.add(r_zswap)

        rec_group = Adw.PreferencesGroup(
            title="Configuração de Compactação ZRAM",
            description=f"Sugestão automática: {self.profile.reason}",
        )
        page.add(rec_group)

        self.zram_algo_list = list(self.profile.supported_algorithms)
        if self.profile.recommended_algo not in self.zram_algo_list:
            self.zram_algo_list.insert(0, self.profile.recommended_algo)

        display_labels = [
            f"{algo.upper()}  {'(Recomendado para seu hardware)' if algo == self.profile.recommended_algo else ''}".strip()
            for algo in self.zram_algo_list
        ]

        self.combo_zram_algo = Adw.ComboRow(
            title="Algoritmo de Compressão",
            subtitle=f"Tamanho ZRAM: {self.profile.recommended_zram_mb} MB | vm.swappiness={self.profile.recommended_swappiness}",
        )
        self.combo_zram_algo.add_prefix(make_brand_badge("zram"))
        self.combo_zram_algo.set_model(Gtk.StringList.new(display_labels))
        self.combo_zram_algo.set_selected(self.zram_algo_list.index(self.profile.recommended_algo))
        rec_group.add(self.combo_zram_algo)

        self.switch_swapfile = Adw.SwitchRow()
        self.switch_swapfile.add_prefix(make_brand_badge("disk"))
        self.btn_delete_swapfile = Gtk.Button(label="Deletar Swapfile", valign=Gtk.Align.CENTER)
        self.btn_delete_swapfile.add_css_class("destructive-action")
        self.btn_delete_swapfile.connect("clicked", self._on_delete_swapfile)
        self.switch_swapfile.add_suffix(self.btn_delete_swapfile)
        rec_group.add(self.switch_swapfile)

        self._refresh_swapfile_ui()

        action_group = Adw.PreferencesGroup()
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12, halign=Gtk.Align.END)

        btn_revert = Gtk.Button(label="Reverter Padrão")
        btn_revert.add_css_class("destructive-action")
        btn_revert.connect(
            "clicked",
            lambda _: self._run_async(
                "ZRAM",
                {"action": "revert-zram"},
                on_done=lambda ok, msg: (
                    self._refresh_swapfile_ui(),
                    self._notify(msg if ok else f"Erro: {msg}"),
                ),
            ),
        )

        btn_apply = Gtk.Button(label="Aplicar Otimização ZRAM")
        btn_apply.add_css_class("suggested-action")
        btn_apply.connect("clicked", self._on_apply_zram)

        btn_box.append(btn_revert)
        btn_box.append(btn_apply)
        action_group.add(btn_box)
        page.add(action_group)

        info_group = Adw.PreferencesGroup(
            title="Características dos Algoritmos de Compactação",
            description="Consulte o comportamento de cada opção antes de alterar a sugestão automática.",
        )
        page.add(info_group)

        for algo_key in self.zram_algo_list:
            desc = ZRAM_ALGO_DESCRIPTIONS.get(algo_key, "Algoritmo suportado pelo kernel atual.")
            is_rec = algo_key == self.profile.recommended_algo
            badge = " (Recomendado)" if is_rec else ""
            row_info = Adw.ActionRow(title=f"{algo_key.upper()}{badge}", subtitle=desc)
            icon = "emblem-ok-symbolic" if is_rec else "dialog-information-symbolic"
            row_info.add_prefix(Gtk.Image.new_from_icon_name(icon))
            info_group.add(row_info)

        self._add_doc_link(page, "Documentação Oficial do Kernel Linux — ZRAM", "https://docs.kernel.org/admin-guide/blockdev/zram.html")
        return page

    def _refresh_swapfile_ui(self) -> None:
        self.profile = analyze_system()
        if self.profile.disk_swapfile_active:
            size_info = f" ({self.profile.disk_swapfile_size_mb} MB)" if self.profile.disk_swapfile_size_mb > 0 else ""
            self.switch_swapfile.set_title("Manter Swapfile de Apoio em Disco (/swapfile_xinux)")
            self.switch_swapfile.set_subtitle(
                f"Detectado e ativo{size_info}. Deixe ativado para manter ou desative/clique em deletar para remover."
            )
            self.switch_swapfile.set_active(True)
            self.btn_delete_swapfile.set_visible(True)
        else:
            swap_subtitle = (
                f"Recomendado (&lt; 8 GB RAM): cria arquivo de {self.profile.recommended_swapfile_mb} MB como reserva."
                if self.profile.recommend_disk_swapfile
                else "Não detectado e não necessário (seu PC possui 8 GB ou mais de RAM)."
            )
            self.switch_swapfile.set_title("Criar Swapfile de Apoio em Disco (/swapfile_xinux)")
            self.switch_swapfile.set_subtitle(swap_subtitle)
            self.switch_swapfile.set_active(self.profile.recommend_disk_swapfile)
            self.btn_delete_swapfile.set_visible(False)

    def _on_delete_swapfile(self, _btn) -> None:
        self._run_async(
            "ZRAM",
            {"action": "remove-swapfile"},
            on_done=lambda ok, msg: (
                self._refresh_swapfile_ui(),
                self._notify(msg if ok else f"Erro: {msg}"),
            ),
        )

    def _on_apply_zram(self, _btn) -> None:
        selected_algo = self.zram_algo_list[self.combo_zram_algo.get_selected()]
        self._write_log("ZRAM", f"Aplicando ZRAM ({selected_algo.upper()}, {self.profile.recommended_zram_mb} MB)...")
        self._run_async(
            "ZRAM",
            {
                "action": "zram",
                "algo": selected_algo,
                "swappiness": self.profile.recommended_swappiness,
                "zram_mb": self.profile.recommended_zram_mb,
                "enable_swapfile": self.switch_swapfile.get_active(),
                "swapfile_mb": self.profile.recommended_swapfile_mb,
            },
            on_done=lambda ok, msg: (
                self._refresh_swapfile_ui(),
                self._notify(msg if ok else f"Erro: {msg}"),
            ),
        )

    # --- ABA: BTRFS ---
    def _build_btrfs_page(self) -> Gtk.Widget:
        page = style_wide_page(Adw.PreferencesPage())

        if not self.btrfs_mounts:
            page.add(
                Adw.PreferencesGroup(
                    title="Nenhuma partição BTRFS detectada",
                    description="Este sistema não possui volumes montados em BTRFS para ter atuação.",
                )
            )
            self._add_doc_link(page, "Documentação Oficial BTRFS — Compression", "https://btrfs.readthedocs.io/en/latest/Compression.html")
            return page

        mounts_group = Adw.PreferencesGroup(
            title="Volumes BTRFS Montados e Análise (compsize)",
            description="Avalie a compactação real dos blocos com compsize e aplique o perfil desejado (inclusive em /).",
        )
        page.add(mounts_group)

        algo_labels = [a.label for a in BTRFS_ALGORITHMS]
        algo_ids = [a.id for a in BTRFS_ALGORITHMS]

        for mount in self.btrfs_mounts:
            expander = Adw.ExpanderRow(
                title=f"Ponto de Montagem: {mount.mountpoint}  ({mount.device})",
                subtitle=f"Montagem atual: {mount.current_compression}  •  {mount.compsize_summary}",
            )
            expander.add_prefix(make_brand_badge("btrfs"))
            expander.set_expanded(True)

            combo_algo = Adw.ComboRow(title="Selecionar Algoritmo de Compactação")
            combo_algo.set_model(Gtk.StringList.new(algo_labels))
            default_idx = algo_ids.index(mount.recommended_compression) if mount.recommended_compression in algo_ids else 0
            combo_algo.set_selected(default_idx)

            btn_apply = Gtk.Button(label="Aplicar / Reaplicar", valign=Gtk.Align.CENTER)
            btn_apply.add_css_class("suggested-action")
            btn_apply.connect(
                "clicked",
                lambda _b, mp=mount.mountpoint, cb=combo_algo, exp=expander: self._run_async(
                    "BTRFS",
                    {"action": "btrfs", "mountpoint": mp, "algo": algo_ids[cb.get_selected()]},
                    on_done=lambda ok, msg, e=exp, a=algo_ids[cb.get_selected()]: (
                        e.set_subtitle(f"Montagem atual: compress={a}  •  Aplicado com sucesso!") if ok else None,
                        self._notify(msg if ok else f"Erro: {msg}"),
                    ),
                ),
            )
            combo_algo.add_suffix(btn_apply)
            expander.add_row(combo_algo)

            row_comp = Adw.ActionRow(title="Diagnóstico Real de Blocos (compsize)", subtitle=mount.compsize_summary)
            btn_compsize = Gtk.Button(label="Avaliar com compsize", valign=Gtk.Align.CENTER)
            btn_compsize.connect(
                "clicked",
                lambda _b, mp=mount.mountpoint, rc=row_comp, exp=expander, cur=mount.current_compression: self._run_async(
                    "BTRFS",
                    {"action": "compsize", "mountpoint": mp},
                    on_done=lambda ok, msg, r=rc, e=exp, c=cur: (
                        r.set_subtitle(msg) if ok else None,
                        e.set_subtitle(f"Montagem atual: {c}  •  {msg}") if ok else None,
                        self._notify(msg if ok else f"Erro: {msg}"),
                    ),
                ),
            )
            row_comp.add_suffix(btn_compsize)
            expander.add_row(row_comp)
            mounts_group.add(expander)

        guide_group = Adw.PreferencesGroup(title="Guia de Compactações BTRFS e Características")
        page.add(guide_group)

        for spec in BTRFS_ALGORITHMS:
            row = Adw.ActionRow(title=spec.label, subtitle=spec.description)
            icon_name = "emblem-ok-symbolic" if spec.recommended else "dialog-warning-symbolic"
            row.add_prefix(Gtk.Image.new_from_icon_name(icon_name))
            guide_group.add(row)

        self._add_doc_link(page, "Documentação Oficial BTRFS — Compression", "https://btrfs.readthedocs.io/en/latest/Compression.html")
        return page

    # --- ABA: EDITOR COMPLETO DO GRUB ---
    def _build_grub_page(self) -> Gtk.Widget:
        page = style_wide_page(Adw.PreferencesPage())
        if not self.grub_cfg.installed:
            page.add(Adw.PreferencesGroup(title="GRUB não detectado neste sistema."))
            return page

        if GRUB_LOGO.exists():
            banner_group = Adw.PreferencesGroup()
            banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16, margin_top=6, margin_bottom=6)
            banner.append(_make_image_from_file(GRUB_LOGO, 72))
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
            lbl_title = Gtk.Label(label="Gerenciador de Boot GRUB", xalign=0)
            lbl_title.add_css_class("title-2")
            lbl_sub = Gtk.Label(
                label="Defina o tempo de espera, resolução, cores, tema, parâmetros do kernel e ordem de boot.",
                xalign=0,
                wrap=True,
            )
            lbl_sub.add_css_class("dim-label")
            texts.append(lbl_title)
            texts.append(lbl_sub)
            banner.append(texts)
            banner_group.add(banner)
            page.add(banner_group)

        params_group = Adw.PreferencesGroup(title="Parâmetros Gerais (/etc/default/grub)")
        page.add(params_group)

        self.spin_grub_timeout = Adw.SpinRow.new_with_range(0, 60, 1)
        self.spin_grub_timeout.set_title("Tempo de Espera (GRUB_TIMEOUT em segundos)")
        self.spin_grub_timeout.add_prefix(make_brand_badge("grub"))
        self.spin_grub_timeout.set_value(self.grub_cfg.timeout)
        params_group.add(self.spin_grub_timeout)

        self.combo_grub_style = Adw.ComboRow(title="Estilo de Exibição (GRUB_TIMEOUT_STYLE)")
        self.combo_grub_style.add_prefix(make_brand_badge("grub"))
        self.combo_grub_style.set_model(Gtk.StringList.new(["menu", "hidden", "countdown"]))
        idx = (
            ["menu", "hidden", "countdown"].index(self.grub_cfg.timeout_style)
            if self.grub_cfg.timeout_style in ["menu", "hidden", "countdown"]
            else 0
        )
        self.combo_grub_style.set_selected(idx)
        params_group.add(self.combo_grub_style)

        self.combo_grub_res = Adw.ComboRow(title="Resolução do Menu (GRUB_GFXMODE)")
        self.combo_grub_res.add_prefix(make_brand_badge("grub"))
        res_options = list(GRUB_RESOLUTIONS)
        if self.grub_cfg.gfxmode and self.grub_cfg.gfxmode not in res_options:
            res_options.insert(0, self.grub_cfg.gfxmode)
        self.combo_grub_res.set_model(Gtk.StringList.new(res_options))
        self.combo_grub_res.set_selected(res_options.index(self.grub_cfg.gfxmode) if self.grub_cfg.gfxmode in res_options else 0)
        params_group.add(self.combo_grub_res)

        self.switch_grub_keep_payload = Adw.SwitchRow(
            title="Preservar resolução no boot (GRUB_GFXPAYLOAD_LINUX=keep)",
            subtitle="Mantém o modo gráfico configurado ao iniciar o kernel Linux.",
        )
        self.switch_grub_keep_payload.set_active(self.grub_cfg.gfxpayload_linux == "keep")
        params_group.add(self.switch_grub_keep_payload)

        color_labels = [label for label, _, _ in GRUB_COLOR_PRESETS]
        current_pair = (self.grub_cfg.color_normal, self.grub_cfg.color_highlight)
        matched_color_idx = next(
            (i for i, (_, n, h) in enumerate(GRUB_COLOR_PRESETS) if (n, h) == current_pair),
            0,
        )
        if matched_color_idx == 0 and current_pair != (GRUB_COLOR_PRESETS[0][1], GRUB_COLOR_PRESETS[0][2]):
            color_labels.insert(0, f"Atual ({self.grub_cfg.color_normal} · {self.grub_cfg.color_highlight})")
            GRUB_COLOR_PRESETS.insert(0, (color_labels[0], self.grub_cfg.color_normal, self.grub_cfg.color_highlight))
            matched_color_idx = 0

        self.combo_grub_colors = Adw.ComboRow(
            title="Cores do Menu Modo Console (GRUB_COLOR_NORMAL / HIGHLIGHT)"
        )
        self.combo_grub_colors.set_model(Gtk.StringList.new(color_labels))
        self.combo_grub_colors.set_selected(matched_color_idx)
        params_group.add(self.combo_grub_colors)

        self.entry_grub_theme = Adw.EntryRow(title="Tema GRUB (GRUB_THEME — caminho para theme.txt)")
        self.entry_grub_theme.set_text(self.grub_cfg.theme_path)
        params_group.add(self.entry_grub_theme)

        theme_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, margin_top=6, margin_bottom=4)
        for name, _desc, url in GRUB_THEME_SHORTCUTS:
            btn_t = Gtk.Button(label=name)
            btn_t.add_css_class("flat")
            btn_t.connect("clicked", lambda _, u=url: Gio.AppInfo.launch_default_for_uri(u, None))
            theme_box.append(btn_t)
        params_group.add(theme_box)

        self.combo_grub_kernel_preset = Adw.ComboRow(title="Atalho Rápido de Parâmetros do Kernel")
        self.combo_grub_kernel_preset.set_model(Gtk.StringList.new([lbl for lbl, _ in GRUB_KERNEL_PRESETS]))
        self.combo_grub_kernel_preset.connect("notify::selected", self._on_grub_kernel_preset_changed)
        params_group.add(self.combo_grub_kernel_preset)

        self.entry_grub_cmdline = Adw.EntryRow(title="Parâmetros do Kernel (GRUB_CMDLINE_LINUX_DEFAULT)")
        self.entry_grub_cmdline.set_text(self.grub_cfg.cmdline_default)
        params_group.add(self.entry_grub_cmdline)

        order_group = Adw.PreferencesGroup(
            title="Ordem dos Sistemas / Entradas de Boot",
            description="Mova o sistema desejado para o topo (#1) para defini-lo como boot padrão.",
        )
        page.add(order_group)

        self.grub_listbox = Gtk.ListBox()
        self.grub_listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.grub_listbox.add_css_class("boxed-list")
        order_group.add(self.grub_listbox)

        self.grub_entries_list = list(self.grub_cfg.entries)
        self._populate_grub_listbox()

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10, margin_top=12)
        btn_load_grub = Gtk.Button(label="Ler Entradas (Root)")
        btn_load_grub.connect("clicked", self._on_load_grub_entries)

        btn_up = Gtk.Button(label="↑ Subir")
        btn_up.connect("clicked", lambda _: self._move_grub_entry(-1))

        btn_down = Gtk.Button(label="↓ Descer")
        btn_down.connect("clicked", lambda _: self._move_grub_entry(1))

        btn_restore_grub = Gtk.Button(label="Restaurar Backup (/etc/default/grub.bak)")
        btn_restore_grub.set_sensitive(self.grub_cfg.backup_exists)
        btn_restore_grub.connect("clicked", self._on_restore_grub_backup)

        btn_save_grub = Gtk.Button(label="Salvar e Atualizar GRUB")
        btn_save_grub.add_css_class("suggested-action")
        btn_save_grub.connect("clicked", self._on_save_grub)

        controls.append(btn_load_grub)
        controls.append(btn_up)
        controls.append(btn_down)
        controls.append(btn_restore_grub)
        controls.append(Gtk.Box(hexpand=True))
        controls.append(btn_save_grub)
        order_group.add(controls)

        self._add_doc_link(page, "Manual Oficial GNU GRUB 2", "https://www.gnu.org/software/grub/manual/grub/grub.html")
        return page

    def _populate_grub_listbox(self) -> None:
        while child := self.grub_listbox.get_first_child():
            self.grub_listbox.remove(child)
        if not self.grub_entries_list:
            r = Adw.ActionRow(title="Clique em 'Ler Entradas (Root)' abaixo para carregar o menu.")
            r.add_prefix(make_brand_badge("grub"))
            self.grub_listbox.append(r)
            return
        for idx, title in enumerate(self.grub_entries_list, start=1):
            r = Adw.ActionRow(title=f"#{idx}  {GLib.markup_escape_text(title)}")
            r.add_prefix(make_os_icon(title))
            self.grub_listbox.append(r)

    def _on_load_grub_entries(self, _btn) -> None:
        self._write_log("GRUB", "Lendo entradas de boot do /boot/grub/grub.cfg...")

        def worker():
            entries = read_grub_entries_privileged(self.grub_cfg.grub_cfg_path)
            GLib.idle_add(self._on_grub_entries_loaded, entries)

        threading.Thread(target=worker, daemon=True).start()

    def _on_grub_entries_loaded(self, entries: list[str]) -> None:
        if not entries:
            self._write_log("GRUB", "Nenhuma entrada carregada ou autenticação cancelada.")
            self._notify("Não foi possível ler as entradas ou autenticação cancelada.")
            return
        self.grub_entries_list = entries
        self._populate_grub_listbox()
        self._write_log("GRUB", f"{len(entries)} entradas carregadas com sucesso.")
        self._notify(f"{len(entries)} entradas carregadas.")

    def _move_grub_entry(self, direction: int) -> None:
        row = self.grub_listbox.get_selected_row()
        if not row:
            return
        idx = row.get_index()
        new_idx = idx + direction
        if 0 <= new_idx < len(self.grub_entries_list):
            self.grub_entries_list[idx], self.grub_entries_list[new_idx] = (
                self.grub_entries_list[new_idx],
                self.grub_entries_list[idx],
            )
            self._populate_grub_listbox()
            target = self.grub_listbox.get_row_at_index(new_idx)
            if target:
                self.grub_listbox.select_row(target)
            self._write_log("GRUB", f"Reordenada entrada '{self.grub_entries_list[new_idx]}' para posição #{new_idx + 1}.")

    def _on_grub_kernel_preset_changed(self, combo, _pspec) -> None:
        idx = combo.get_selected()
        if 0 <= idx < len(GRUB_KERNEL_PRESETS):
            preset_val = GRUB_KERNEL_PRESETS[idx][1]
            if preset_val and hasattr(self, "entry_grub_cmdline"):
                self.entry_grub_cmdline.set_text(preset_val)

    def _on_restore_grub_backup(self, _btn) -> None:
        self._run_async("GRUB", {"action": "grub", "restore_backup": True})

    def _on_save_grub(self, _btn) -> None:
        style = ["menu", "hidden", "countdown"][self.combo_grub_style.get_selected()]
        res_model = self.combo_grub_res.get_model()
        res_idx = self.combo_grub_res.get_selected()
        gfxmode = res_model.get_string(res_idx) if res_model and res_idx >= 0 else "auto"
        keep_payload = bool(self.switch_grub_keep_payload.get_active())
        color_idx = self.combo_grub_colors.get_selected()
        _, color_normal, color_highlight = GRUB_COLOR_PRESETS[color_idx] if 0 <= color_idx < len(GRUB_COLOR_PRESETS) else GRUB_COLOR_PRESETS[0]
        theme_path = self.entry_grub_theme.get_text().strip()

        self._run_async(
            "GRUB",
            {
                "action": "grub",
                "timeout": int(self.spin_grub_timeout.get_value()),
                "timeout_style": style,
                "gfxmode": gfxmode,
                "keep_payload": keep_payload,
                "gfxpayload_linux": "keep" if keep_payload else "auto",
                "color_normal": color_normal,
                "color_highlight": color_highlight,
                "theme_path": theme_path,
                "cmdline": self.entry_grub_cmdline.get_text(),
                "entries": self.grub_entries_list,
            },
        )

    def _build_donation_footer(self) -> Gtk.Widget:
        footer = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=16,
            margin_start=18,
            margin_end=18,
            margin_top=6,
            margin_bottom=6,
            vexpand=False,
            valign=Gtk.Align.CENTER,
        )
        footer.add_css_class("toolbar")

        author_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10, valign=Gtk.Align.CENTER)
        if AVATAR_IMAGE.exists():
            avatar_widget = make_fixed_square_picture(AVATAR_IMAGE, size=64, fit=Gtk.ContentFit.COVER)
            author_box.append(avatar_widget)

        credits_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=2)
        lbl_app = Gtk.Label(label=f"Xinux ({APP_VERSION})", xalign=0)
        lbl_app.add_css_class("heading")
        lbl_dev = Gtk.Label(label="Por Xavier", xalign=0)
        lbl_dev.add_css_class("dim-label")
        btn_gh = Gtk.LinkButton.new_with_label(GITHUB_URL, "GitHub")
        btn_gh.set_halign(Gtk.Align.START)

        btn_readme = Gtk.Button(label="README.md")
        btn_readme.add_css_class("flat")
        btn_readme.set_halign(Gtk.Align.START)
        btn_readme.set_tooltip_text("Abrir documentação README.md")
        btn_readme.connect("clicked", lambda *_: webbrowser.open(README_FILE.as_uri()))

        credits_box.append(lbl_app)
        credits_box.append(lbl_dev)
        credits_box.append(btn_gh)
        credits_box.append(btn_readme)
        author_box.append(credits_box)
        footer.append(author_box)

        footer.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

        donate_block = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=10,
            valign=Gtk.Align.CENTER,
            hexpand=True,
            halign=Gtk.Align.CENTER,
        )
        if DONATE_QR_IMAGE.exists():
            qr_donate = make_fixed_square_picture(DONATE_QR_IMAGE, size=64, fit=Gtk.ContentFit.CONTAIN)
        else:
            qr_donate = Gtk.DrawingArea()
            qr_donate.set_size_request(64, 64)
            qr_donate.set_valign(Gtk.Align.CENTER)
            qr_donate.set_draw_func(self._draw_qr_placeholder)

        click_donate = Gtk.GestureClick()
        click_donate.connect("released", lambda *_: webbrowser.open(DONATE_URL))
        qr_donate.add_controller(click_donate)
        qr_donate.set_tooltip_text(f"Escaneie ou clique para doar: {DONATE_URL}")
        donate_block.append(qr_donate)

        donate_info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=2)
        lbl_don_title = Gtk.Label(label="Doação Única (Qualquer Valor)", xalign=0)
        lbl_don_title.add_css_class("heading")
        lbl_don_sub = Gtk.Label(label="Apoio pontual via PIX ou Cartão", xalign=0)
        lbl_don_sub.add_css_class("dim-label")
        btn_donate = Gtk.LinkButton.new_with_label(DONATE_URL, "Doar Agora ♥")
        btn_donate.set_halign(Gtk.Align.START)
        donate_info.append(lbl_don_title)
        donate_info.append(lbl_don_sub)
        donate_info.append(btn_donate)
        donate_block.append(donate_info)

        footer.append(donate_block)
        footer.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

        sub_block = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=10,
            valign=Gtk.Align.CENTER,
            hexpand=True,
            halign=Gtk.Align.CENTER,
        )
        if SUBSCRIBE_QR_IMAGE.exists():
            qr_sub = make_fixed_square_picture(SUBSCRIBE_QR_IMAGE, size=64, fit=Gtk.ContentFit.CONTAIN)
        else:
            qr_sub = Gtk.DrawingArea()
            qr_sub.set_size_request(64, 64)
            qr_sub.set_valign(Gtk.Align.CENTER)
            qr_sub.set_draw_func(self._draw_qr_placeholder)

        click_sub = Gtk.GestureClick()
        click_sub.connect("released", lambda *_: webbrowser.open(SUBSCRIBE_URL))
        qr_sub.add_controller(click_sub)
        qr_sub.set_tooltip_text(f"Escaneie ou clique para assinar: {SUBSCRIBE_URL}")
        sub_block.append(qr_sub)

        sub_info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=2)
        lbl_sub_title = Gtk.Label(label="Assinar Projeto (Qualquer Valor)", xalign=0)
        lbl_sub_title.add_css_class("heading")
        lbl_sub_sub = Gtk.Label(label="Contribuição mensal recorrente", xalign=0)
        lbl_sub_sub.add_css_class("dim-label")
        btn_sub = Gtk.LinkButton.new_with_label(SUBSCRIBE_URL, "Assinar Projeto ★")
        btn_sub.set_halign(Gtk.Align.START)
        sub_info.append(lbl_sub_title)
        sub_info.append(lbl_sub_sub)
        sub_info.append(btn_sub)
        sub_block.append(sub_info)

        footer.append(sub_block)
        return footer

    @staticmethod
    def _draw_qr_placeholder(_area, cr, width, height) -> None:
        cr.set_source_rgb(1, 1, 1)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        cr.set_source_rgb(0.12, 0.12, 0.14)
        pattern = [
            "1111101011111",
            "1000100110001",
            "1010101010101",
            "1000101110001",
            "1111101011111",
            "0000001100000",
            "1011010110110",
            "0100101001011",
            "1111101101010",
            "1000100010111",
            "1010101110100",
            "1000101001011",
            "1111100111101",
        ]
        cell = width / len(pattern)
        for r, row in enumerate(pattern):
            for c, val in enumerate(row):
                if val == "1":
                    cr.rectangle(c * cell, r * cell, cell, cell)
                    cr.fill()


class XinuxApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id="br.com.xinux.optimizer")

    def do_activate(self) -> None:
        win = XinuxWindow(self)
        win.present()


def run_app() -> None:
    app = XinuxApplication()
    app.run(sys.argv)
