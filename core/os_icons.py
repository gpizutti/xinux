"""Detecta o sistema operacional de cada entrada do GRUB e devolve o ícone correspondente.

Os ícones ficam em assets/os_icons/<chave>.svg (logos de distros via Simple Icons, CC0,
mais Windows/Firmware/Memtest desenhados à mão). Marcas e logos pertencem aos seus donos.
"""
import re
from pathlib import Path

# Ordem importa: o primeiro padrão que casar vence (derivados antes das bases).
OS_PATTERNS: list[tuple[str, str]] = [
    (r"windows|microsoft", "windows"),
    (r"uefi firmware|firmware setup|system setup|bios setup", "firmware"),
    (r"memtest|memory test", "memtest"),
    (r"linux mint|\bmint\b", "mint"),
    (r"pop!?_?os|pop os", "pop"),
    (r"kubuntu", "kubuntu"),
    (r"xubuntu", "xubuntu"),
    (r"lubuntu", "lubuntu"),
    (r"zorin", "zorin"),
    (r"elementary", "elementary"),
    (r"endeavour", "endeavouros"),
    (r"garuda", "garuda"),
    (r"manjaro", "manjaro"),
    (r"artix", "artix"),
    (r"\barch\b|archlinux|cachyos|arcolinux", "arch"),
    (r"\bkali", "kali"),
    (r"parrot", "parrot"),
    (r"\btails\b", "tails"),
    (r"qubes", "qubes"),
    (r"mx[ -]?linux", "mx"),
    (r"deepin", "deepin"),
    (r"raspbian|raspberry", "raspberrypi"),
    (r"steamos|steam deck|bazzite|\bholo\b", "steamdeck"),
    (r"rocky", "rocky"),
    (r"\balma", "alma"),
    (r"centos", "centos"),
    (r"red ?hat|rhel", "redhat"),
    (r"nobara|fedora", "fedora"),
    (r"opensuse|suse", "opensuse"),
    (r"nixos", "nixos"),
    (r"\bvoid\b", "void"),
    (r"gentoo", "gentoo"),
    (r"slackware", "slackware"),
    (r"alpine", "alpine"),
    (r"freebsd", "freebsd"),
    (r"openbsd", "openbsd"),
    (r"mac ?os|darwin|\bapple\b", "macos"),
    (r"ubuntu", "ubuntu"),
    (r"debian", "debian"),
    (r"linux|gnu", "linux"),
]

_COMPILED = [(re.compile(p, re.IGNORECASE), key) for p, key in OS_PATTERNS]

# Nomes do tema de ícones (fallback caso o SVG embutido não exista)
THEME_FALLBACKS: dict[str, list[str]] = {
    "windows": ["distributor-logo-windows"],
    "ubuntu": ["distributor-logo-ubuntu", "ubuntu-logo-icon"],
    "debian": ["distributor-logo-debian"],
    "fedora": ["distributor-logo-fedora", "fedora-logo-icon"],
    "arch": ["distributor-logo-archlinux"],
    "mint": ["distributor-logo-linuxmint"],
    "opensuse": ["distributor-logo-opensuse"],
    "linux": ["distributor-logo", "tux"],
}


def detect_os_key(title: str) -> str:
    """Devolve a chave do ícone para o título de uma entrada do GRUB."""
    for rx, key in _COMPILED:
        if rx.search(title):
            return key
    return "linux"


def os_icon_path(title: str, assets_dir: Path) -> Path | None:
    path = assets_dir / "os_icons" / f"{detect_os_key(title)}.svg"
    return path if path.exists() else None
