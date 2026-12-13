#!/usr/bin/env python3
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path


def detect_distro_family() -> str:
    os_release = Path("/etc/os-release")
    content = os_release.read_text(encoding="utf-8", errors="ignore").lower() if os_release.exists() else ""

    if any(k in content for k in ("id=ubuntu", "id=debian", "id_like=debian", "id_like=ubuntu")):
        return "deb"
    if any(k in content for k in ("id=fedora", "id=rhel", "id=centos", "id_like=fedora")):
        return "rpm"
    if any(k in content for k in ("id=arch", "id=manjaro", "id=endeavouros", "id_like=arch")):
        return "arch"

    if shutil.which("apt-get"):
        return "deb"
    if shutil.which("dnf"):
        return "rpm"
    if shutil.which("pacman"):
        return "arch"
    return "unknown"


def check_gtk4_available() -> bool:
    if importlib.util.find_spec("gi") is None:
        return False
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Gtk, Adw  # noqa: F401
        return True
    except (ValueError, ImportError):
        return False


def install_dependencies() -> bool:
    family = detect_distro_family()
    packages: list[str] = []

    if not check_gtk4_available():
        if family == "deb":
            packages.extend(["python3-gi", "python3-gi-cairo", "gir1.2-gtk-4.0", "gir1.2-adw-1"])
        elif family == "rpm":
            packages.extend(["python3-gobject", "gtk4", "libadwaita"])
        elif family == "arch":
            packages.extend(["python-gobject", "gtk4", "libadwaita"])

    if not shutil.which("pkexec") and family in ("deb", "rpm", "arch"):
        packages.append("polkit")

    if not packages:
        return True

    if family == "deb":
        cmd = ["bash", "-c", f"apt-get update && apt-get install -y {' '.join(packages)}"]
    elif family == "rpm":
        cmd = ["dnf", "install", "-y", *packages]
    elif family == "arch":
        cmd = ["pacman", "-Sy", "--noconfirm", *packages]
    else:
        print(f"Instale manualmente: {', '.join(packages)}", file=sys.stderr)
        return False

    print(f"[Setup] Instalando dependências GTK4/Libadwaita para '{family.upper()}': {', '.join(packages)}")
    elevator = ["pkexec"] if shutil.which("pkexec") else ["sudo"]
    return subprocess.run([*elevator, *cmd]).returncode == 0


def bootstrap() -> None:
    root = Path(__file__).resolve().parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    if not check_gtk4_available() or not shutil.which("pkexec"):
        if not install_dependencies():
            sys.exit(1)

    from gui.main_window import run_app
    run_app()


if __name__ == "__main__":
    bootstrap()

