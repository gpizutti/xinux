import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class CacheTargetInfo:
    key: str
    name: str
    category: str  # "browser", "app", "system"
    cache_paths: list[Path]
    cookie_paths: list[Path]
    cache_size_mb: float
    installed: bool
    requires_root: bool = False
    description: str = ""


@dataclass
class TempAndTrashSummary:
    user_trash_mb: float
    system_tmp_mb: float
    journal_mb: float
    total_mb: float
    trash_paths: list[Path] = field(default_factory=list)


@dataclass
class AppCatalogItem:
    id: str
    name: str
    category: str
    description: str
    installed_native: bool
    native_source: str = ""
    flatpak_id: str = ""
    installed_flatpak: bool = False
    available: bool = True
    availability_note: str = ""
    recommended: bool = False
    info_url: str = ""
    extra_action_id: str = ""
    extra_action_label: str = ""


@dataclass
class EnvironmentStatus:
    pkg_manager: str  # "deb", "rpm", "arch", "unknown"
    distro_name: str
    is_gnome: bool
    is_kde: bool
    desktop_env: str
    flatpak_installed: bool
    flathub_configured: bool
    snap_installed: bool
    gnome_tweaks_installed: bool
    gnome_software_installed: bool
    nautilus_ext_installed: bool
    rpmfusion_installed: bool
    apps_catalog: list[AppCatalogItem] = field(default_factory=list)


def detect_pkg_manager() -> str:
    if shutil.which("apt-get"):
        return "deb"
    if shutil.which("dnf"):
        return "rpm"
    if shutil.which("pacman"):
        return "arch"
    return "unknown"


def _get_distro_name() -> str:
    os_rel = Path("/etc/os-release")
    if os_rel.exists():
        for line in os_rel.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    return "Linux"


def dir_size_mb(paths: list[Path]) -> float:
    """Calcula tamanho de pastas em baixa prioridade de I/O (ionice Idle + nice 19) sem travar a UI."""
    existing = [str(p) for p in paths if p.exists()]
    if not existing:
        return 0.0

    if shutil.which("du"):
        cmd = ["du", "-sb", "--one-file-system", *existing]
        if shutil.which("ionice"):
            cmd = ["ionice", "-c", "3", *cmd]
        if shutil.which("nice"):
            cmd = ["nice", "-n", "19", *cmd]
        try:
            res = subprocess.run(cmd, text=True, capture_output=True, timeout=3.0)
            total_b = 0
            for line in res.stdout.splitlines():
                parts = line.split()
                if parts and parts[0].isdigit():
                    total_b += int(parts[0])
            return round(total_b / (1024 * 1024), 2)
        except subprocess.TimeoutExpired:
            return 0.0

    total = 0
    for p_str in existing:
        p = Path(p_str)
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
        elif p.is_dir():
            for root, _dirs, files in os.walk(p):
                for f in files:
                    try:
                        total += (Path(root) / f).stat().st_size
                    except OSError:
                        pass
    return round(total / (1024 * 1024), 2)


def _check_deb_installed(pkg: str) -> bool:
    if not shutil.which("dpkg-query"):
        return False
    res = subprocess.run(["dpkg-query", "-W", "-f=${Status}", pkg], text=True, capture_output=True)
    return res.returncode == 0 and "install ok installed" in res.stdout


def _check_rpm_installed(pkg: str) -> bool:
    if not shutil.which("rpm"):
        return False
    return subprocess.run(["rpm", "-q", pkg], capture_output=True).returncode == 0


def _check_arch_installed(pkg: str) -> bool:
    if not shutil.which("pacman"):
        return False
    return subprocess.run(["pacman", "-Qi", pkg], capture_output=True).returncode == 0


def _check_snap_installed(snap_name: str) -> bool:
    if not shutil.which("snap"):
        return False
    return subprocess.run(["snap", "list", snap_name], capture_output=True).returncode == 0


def _check_flatpak_installed(app_id: str) -> bool:
    if not app_id or not shutil.which("flatpak"):
        return False
    return subprocess.run(["flatpak", "info", app_id], capture_output=True).returncode == 0


def _detect_native_status(
    pm: str,
    bins: list[str] | None = None,
    deb_pkgs: list[str] | None = None,
    rpm_pkgs: list[str] | None = None,
    arch_pkgs: list[str] | None = None,
    snap_name: str = "",
    desktop_paths: list[Path] | None = None,
) -> tuple[bool, str]:
    if snap_name and _check_snap_installed(snap_name):
        return True, "Snap"
    if pm == "deb" and deb_pkgs and any(_check_deb_installed(p) for p in deb_pkgs):
        return True, "DEB"
    if pm == "rpm" and rpm_pkgs and any(_check_rpm_installed(p) for p in rpm_pkgs):
        return True, "RPM"
    if pm == "arch" and arch_pkgs and any(_check_arch_installed(p) for p in arch_pkgs):
        return True, "AUR/Pacman"
    if desktop_paths and any(p.exists() for p in desktop_paths):
        return True, "Local/WebApp"
    if bins and any(shutil.which(b) or Path(b).exists() for b in bins):
        return True, pm.upper() if pm != "unknown" else "Nativo"
    return False, ""


def scan_all_caches() -> list[CacheTargetInfo]:
    """Detecta caches de Navegadores, Steam, Softwares do Usuário e /var/cache do Sistema."""
    home = Path.home()
    cache_home = home / ".cache"
    config_home = home / ".config"

    specs = [
        (
            "chrome",
            "Google Chrome",
            "browser",
            [cache_home / "google-chrome", home / ".var/app/com.google.Chrome/cache"],
            [config_home / "google-chrome/Default/Cookies", config_home / "google-chrome/Default/Network/Cookies"],
            [config_home / "google-chrome", home / ".var/app/com.google.Chrome"],
            False,
            "Cache de navegação e mídia do Google Chrome.",
        ),
        (
            "chromium",
            "Chromium",
            "browser",
            [cache_home / "chromium", home / "snap/chromium/common/.cache/chromium"],
            [config_home / "chromium/Default/Cookies", home / "snap/chromium/common/chromium/Default/Cookies"],
            [config_home / "chromium", home / "snap/chromium"],
            False,
            "Cache de navegação do Chromium.",
        ),
        (
            "firefox",
            "Mozilla Firefox",
            "browser",
            [cache_home / "mozilla/firefox", home / ".var/app/org.mozilla.firefox/cache", home / "snap/firefox/common/.cache/mozilla/firefox"],
            list((home / ".mozilla/firefox").glob("*/cookies.sqlite")) + list((home / "snap/firefox/common/.mozilla/firefox").glob("*/cookies.sqlite")),
            [home / ".mozilla/firefox", home / ".var/app/org.mozilla.firefox", home / "snap/firefox"],
            False,
            "Cache de disco do Mozilla Firefox.",
        ),
        (
            "brave",
            "Brave Browser",
            "browser",
            [cache_home / "BraveSoftware", home / ".var/app/com.brave.Browser/cache", home / "snap/brave/common/.cache"],
            [config_home / "BraveSoftware/Brave-Browser/Default/Cookies"],
            [config_home / "BraveSoftware", home / ".var/app/com.brave.Browser", home / "snap/brave"],
            False,
            "Cache de navegação do Brave Browser.",
        ),
        (
            "edge",
            "Microsoft Edge",
            "browser",
            [cache_home / "microsoft-edge", home / ".var/app/com.microsoft.Edge/cache"],
            [config_home / "microsoft-edge/Default/Cookies"],
            [config_home / "microsoft-edge", home / ".var/app/com.microsoft.Edge"],
            False,
            "Cache de navegação do Microsoft Edge.",
        ),
        (
            "vivaldi",
            "Vivaldi",
            "browser",
            [cache_home / "vivaldi"],
            [config_home / "vivaldi/Default/Cookies"],
            [config_home / "vivaldi"],
            False,
            "Cache de navegação do Vivaldi.",
        ),
        (
            "steam_cache",
            "Steam (Cache HTTP, Logs e Shaders temporários)",
            "app",
            [
                home / ".local/share/Steam/appcache/httpcache",
                home / ".local/share/Steam/logs",
                home / ".local/share/Steam/steamapps/temp",
                home / ".var/app/com.valvesoftware.Steam/.local/share/Steam/appcache/httpcache",
                home / ".var/app/com.valvesoftware.Steam/.local/share/Steam/logs",
            ],
            [],
            [home / ".local/share/Steam", home / ".var/app/com.valvesoftware.Steam"],
            False,
            "Remove arquivos temporários de download e cache web da Steam sem apagar seus jogos.",
        ),
        (
            "user_apps_cache",
            "Caches Gerais de Softwares e Miniaturas (~/.cache)",
            "app",
            [
                cache_home / "thumbnails",
                cache_home / "mesa_shader_cache",
                cache_home / "pip",
                cache_home / "fontconfig",
                cache_home / "vlc",
                cache_home / "gimp",
                cache_home / "kdenlive",
            ],
            [],
            [cache_home],
            False,
            "Miniaturas, cache de shaders Mesa, pip, VLC e editores multimídia.",
        ),
        (
            "var_cache_pkg",
            "Cache de Pacotes e Softwares do Sistema (/var/cache)",
            "system",
            [
                Path("/var/cache/apt/archives"),
                Path("/var/cache/dnf"),
                Path("/var/cache/pacman/pkg"),
                Path("/var/cache/PackageKit"),
                Path("/var/cache/fontconfig"),
            ],
            [],
            [Path("/var/cache")],
            True,
            "Pacotes baixados armazenados em /var/cache/apt, /var/cache/dnf, /var/cache/pacman e PackageKit.",
        ),
    ]

    results: list[CacheTargetInfo] = []
    for key, name, cat, caches, cookies, presence_dirs, req_root, desc in specs:
        installed = any(d.exists() for d in presence_dirs) or bool(shutil.which(key))
        if not installed:
            continue
        size_mb = dir_size_mb(caches)
        results.append(
            CacheTargetInfo(
                key=key,
                name=name,
                category=cat,
                cache_paths=caches,
                cookie_paths=cookies,
                cache_size_mb=size_mb,
                installed=True,
                requires_root=req_root,
                description=desc,
            )
        )

    return results


def scan_temp_and_trash() -> TempAndTrashSummary:
    """Avalia o tamanho de todas as lixeiras, temporários (/tmp, /var/tmp) e logs do journald."""
    home = Path.home()
    trash_candidates: list[Path] = [
        home / ".local/share/Trash/files",
        home / ".local/share/Trash/info",
        Path("/root/.local/share/Trash/files"),
    ]
    uid = os.getuid()
    for base in (Path("/media"), Path("/mnt"), Path("/run/media")):
        if base.exists():
            for p in base.glob(f"**/.Trash-{uid}/files"):
                trash_candidates.append(p)

    trash_mb = dir_size_mb(trash_candidates)
    tmp_mb = dir_size_mb([Path("/tmp"), Path("/var/tmp")])

    journal_mb = 0.0
    if shutil.which("journalctl"):
        res = subprocess.run(["journalctl", "--disk-usage"], text=True, capture_output=True)
        for token in res.stdout.split():
            if token.endswith("M"):
                try:
                    journal_mb = float(token[:-1].replace(",", "."))
                except ValueError:
                    pass
            elif token.endswith("G"):
                try:
                    journal_mb = round(float(token[:-1].replace(",", ".")) * 1024, 1)
                except ValueError:
                    pass

    total = round(trash_mb + tmp_mb + journal_mb, 2)
    return TempAndTrashSummary(
        user_trash_mb=trash_mb,
        system_tmp_mb=tmp_mb,
        journal_mb=journal_mb,
        total_mb=total,
        trash_paths=trash_candidates,
    )


def build_apps_catalog(pm: str, is_gnome: bool, is_kde: bool) -> list[AppCatalogItem]:
    home = Path.home()
    items: list[AppCatalogItem] = []

    def add_item(
        app_id: str,
        name: str,
        category: str,
        description: str,
        bins: list[str] | None = None,
        deb_pkgs: list[str] | None = None,
        rpm_pkgs: list[str] | None = None,
        arch_pkgs: list[str] | None = None,
        snap_name: str = "",
        flatpak_id: str = "",
        desktop_paths: list[Path] | None = None,
        available: bool = True,
        availability_note: str = "",
        recommended: bool = False,
        info_url: str = "",
        extra_action_id: str = "",
        extra_action_label: str = "",
    ) -> None:
        nat_inst, nat_src = _detect_native_status(
            pm,
            bins=bins,
            deb_pkgs=deb_pkgs,
            rpm_pkgs=rpm_pkgs,
            arch_pkgs=arch_pkgs,
            snap_name=snap_name,
            desktop_paths=desktop_paths,
        )
        fp_inst = _check_flatpak_installed(flatpak_id) if flatpak_id else False
        items.append(
            AppCatalogItem(
                id=app_id,
                name=name,
                category=category,
                description=description,
                installed_native=nat_inst,
                native_source=nat_src,
                flatpak_id=flatpak_id,
                installed_flatpak=fp_inst,
                available=available,
                availability_note=availability_note,
                recommended=recommended,
                info_url=info_url,
                extra_action_id=extra_action_id,
                extra_action_label=extra_action_label,
            )
        )

    # 1. NAVEGADORES
    add_item(
        "firefox",
        "Mozilla",
        "Navegadores",
        "Navegador oficial da Mozilla.",
        bins=["firefox"],
        deb_pkgs=["firefox"],
        rpm_pkgs=["firefox"],
        arch_pkgs=["firefox"],
        snap_name="firefox",
        flatpak_id="org.mozilla.firefox",
        recommended=True,
        extra_action_id="purge_firefox_snap_flatpak" if pm == "deb" else "",
        extra_action_label="Remover Snap/Flatpak" if pm == "deb" else "",
    )
    add_item(
        "chrome",
        "Google Chrome",
        "Navegadores",
        "Navegador oficial do Google.",
        bins=["google-chrome", "google-chrome-stable"],
        deb_pkgs=["google-chrome-stable"],
        rpm_pkgs=["google-chrome-stable"],
        arch_pkgs=["google-chrome"],
        flatpak_id="com.google.Chrome",
    )
    add_item(
        "brave",
        "Brave Browser",
        "Navegadores",
        "Navegador focado em privacidade com bloqueador nativo de anúncios e rastreadores.",
        bins=["brave-browser", "brave"],
        deb_pkgs=["brave-browser"],
        rpm_pkgs=["brave-browser"],
        arch_pkgs=["brave-bin", "brave"],
        snap_name="brave",
        flatpak_id="com.brave.Browser",
    )
    add_item(
        "edge",
        "Microsoft Edge",
        "Navegadores",
        "Navegador oficial da Microsoft com integração Copilot e WebApps.",
        bins=["microsoft-edge", "microsoft-edge-stable"],
        deb_pkgs=["microsoft-edge-stable"],
        rpm_pkgs=["microsoft-edge-stable"],
        arch_pkgs=["microsoft-edge-stable-bin"],
        flatpak_id="com.microsoft.Edge",
    )

    # 2. MULTIMÍDIA, IMAGEM E VÍDEO
    add_item(
        "vlc",
        "VLC Media Player + Codecs",
        "Multimídia, Imagem e Vídeo",
        "Reprodutor universal + pacotes completos de codecs de áudio e vídeo.",
        bins=["vlc"],
        deb_pkgs=["vlc"],
        rpm_pkgs=["vlc"],
        arch_pkgs=["vlc"],
        flatpak_id="org.videolan.VLC",
        recommended=True,
    )
    add_item(
        "gimp",
        "GIMP (Editor de Imagem / Photoshop)",
        "Multimídia, Imagem e Vídeo",
        "Editor profissional de imagens e manipulação fotográfica.",
        bins=["gimp"],
        deb_pkgs=["gimp"],
        rpm_pkgs=["gimp"],
        arch_pkgs=["gimp"],
        flatpak_id="org.gimp.GIMP",
    )
    add_item(
        "photogimp",
        "PhotoGIMP (Patch Photoshop para GIMP — Diolinux)",
        "Multimídia, Imagem e Vídeo",
        "Transforma a interface, atalhos e layout do GIMP para o padrão do Adobe Photoshop (requer GIMP instalado).",
        desktop_paths=[
            home / ".config/GIMP/2.10/sessionrc",
            home / ".config/GIMP/3.0/sessionrc",
            home / ".var/app/org.gimp.GIMP/config/GIMP/2.10/sessionrc",
            home / ".var/app/org.gimp.GIMP/config/GIMP/3.0/sessionrc",
        ],
        info_url="https://github.com/Diolinux/PhotoGIMP",
    )
    add_item(
        "inkscape",
        "Inkscape (Gráficos Vetoriais)",
        "Multimídia, Imagem e Vídeo",
        "Editor profissional de ilustrações vetoriais SVG.",
        bins=["inkscape"],
        deb_pkgs=["inkscape"],
        rpm_pkgs=["inkscape"],
        arch_pkgs=["inkscape"],
        flatpak_id="org.inkscape.Inkscape",
    )
    add_item(
        "kdenlive",
        "Kdenlive (Editor de Vídeo)",
        "Multimídia, Imagem e Vídeo",
        "Editor de vídeo não-linear avançado com suporte a aceleração por GPU.",
        bins=["kdenlive"],
        deb_pkgs=["kdenlive"],
        rpm_pkgs=["kdenlive"],
        arch_pkgs=["kdenlive"],
        flatpak_id="org.kde.kdenlive",
    )
    add_item(
        "audacity",
        "Audacity (Editor de Áudio)",
        "Multimídia, Imagem e Vídeo",
        "Gravador e editor multipista de áudio.",
        bins=["audacity"],
        deb_pkgs=["audacity"],
        rpm_pkgs=["audacity"],
        arch_pkgs=["audacity"],
        flatpak_id="org.audacityteam.Audacity",
    )
    add_item(
        "audacious",
        "Audacious (Estilo Winamp)",
        "Multimídia, Imagem e Vídeo",
        "Reprodutor de áudio leve e clássico compatível com skins do Winamp.",
        bins=["audacious"],
        deb_pkgs=["audacious"],
        rpm_pkgs=["audacious"],
        arch_pkgs=["audacious"],
        flatpak_id="org.atheme.audacious",
    )

    # 3. JOGOS
    add_item(
        "steam",
        "Steam",
        "Jogos",
        "Plataforma oficial da Valve com Proton para rodar jogos Windows no Linux.",
        bins=["steam"],
        deb_pkgs=["steam-installer", "steam"],
        rpm_pkgs=["steam"],
        arch_pkgs=["steam"],
        flatpak_id="com.valvesoftware.Steam",
        recommended=True,
    )
    add_item(
        "heroic",
        "Heroic Games Launcher",
        "Jogos",
        "Launcher aberto para bibliotecas Epic Games, GOG e Amazon Prime Gaming.",
        bins=["heroic"],
        deb_pkgs=["heroic"],
        rpm_pkgs=["heroic-games-launcher-bin"],
        arch_pkgs=["heroic-games-launcher-bin"],
        flatpak_id="com.heroicgameslauncher.hgl",
    )
    add_item(
        "epic_games",
        "Epic Games Launcher (Preview Linux)",
        "Jogos",
        "Instala o pacote .deb oficial Preview (em distros DEB) ou AppImage portátil (RPM/AUR) para rodar jogos Epic Games e Fortnite nativamente no Linux.",
        bins=[
            "epicgameslauncher",
            "epic-games-launcher",
            "/opt/EpicGamesLauncher/EpicGamesLauncher",
            "/usr/bin/epicgameslauncher",
        ],
        deb_pkgs=["epicgameslauncher", "epic-games-launcher", "epicgames-launcher"],
        desktop_paths=[
            home / ".local/bin/EpicGamesLauncher.AppImage",
            home / ".local/share/applications/epic-games-launcher.desktop",
            Path("/usr/share/applications/epicgameslauncher.desktop"),
            Path("/usr/share/applications/epic-games-launcher.desktop"),
        ],
        info_url="https://launcher.epicgames.com/",
    )

    # 4. ESCRITÓRIO E PRODUTIVIDADE
    add_item(
        "libreoffice",
        "LibreOffice",
        "Escritório e Produtividade",
        "Suíte de escritório livre completa (Writer, Calc, Impress).",
        bins=["libreoffice"],
        deb_pkgs=["libreoffice"],
        rpm_pkgs=["libreoffice"],
        arch_pkgs=["libreoffice-fresh", "libreoffice-still"],
        flatpak_id="org.libreoffice.LibreOffice",
    )
    add_item(
        "onlyoffice",
        "OnlyOffice Desktop Editors",
        "Escritório e Produtividade",
        "Suíte de escritório com alta compatibilidade nativa com DOCX, XLSX e PPTX.",
        bins=["onlyoffice-desktopeditors"],
        deb_pkgs=["onlyoffice-desktopeditors"],
        rpm_pkgs=["onlyoffice-desktopeditors"],
        arch_pkgs=["onlyoffice-bin"],
        flatpak_id="org.onlyoffice.desktopeditors",
    )
    add_item(
        "bitwarden",
        "Bitwarden",
        "Escritório e Produtividade",
        "Cofre de senhas multiplataforma de código aberto e criptografado.",
        bins=["bitwarden"],
        deb_pkgs=["bitwarden"],
        rpm_pkgs=["bitwarden"],
        arch_pkgs=["bitwarden"],
        snap_name="bitwarden",
        flatpak_id="com.bitwarden.desktop",
    )
    add_item(
        "webapp_o365",
        "WebApps Microsoft 365 (Word, Excel, PowerPoint, Outlook, OneNote, OneDrive, Teams)",
        "Escritório e Produtividade",
        "Cria atalhos dedicados no menu para cada app do Office web (cloud.microsoft) em janela própria via Chromium; instala o Chromium automaticamente se nenhum navegador Chromium existir.",
        desktop_paths=[
            home / ".local/share/applications/xinux-office-word.desktop",
            home / ".local/share/applications/xinux-office-excel.desktop",
            home / ".local/share/applications/xinux-office-powerpoint.desktop",
            home / ".local/share/applications/xinux-o365.desktop",
        ],
    )
    add_item(
        "zapzap",
        "ZapZap (WhatsApp Desktop)",
        "Escritório e Produtividade",
        "Cliente desktop dedicado para WhatsApp com integração nativa ao sistema.",
        bins=["zapzap"],
        deb_pkgs=["zapzap"],
        rpm_pkgs=["zapzap"],
        arch_pkgs=["zapzap"],
        flatpak_id="com.rtosta.zapzap",
    )
    add_item(
        "linuxtoys",
        "Linux Toys (Utilitário Brasileiro)",
        "Escritório e Produtividade",
        "Coleção brasileira de ferramentas e ajustes rápidos para Linux (via instalador oficial linux.toys).",
        bins=["linuxtoys", "linux-toys"],
        desktop_paths=[
            home / ".local/bin/linuxtoys",
            home / ".local/share/linuxtoys",
            home / ".local/share/applications/linuxtoys.desktop",
        ],
        info_url="https://linux.toys/index.pt-BR.html",
    )
    is_fedora = Path("/etc/fedora-release").exists()
    add_item(
        "fedy",
        "Fedy (Tweaks exclusivo para Fedora)",
        "Escritório e Produtividade",
        "Painel de pós-instalação e codecs exclusivo para Fedora Linux.",
        bins=["fedy"],
        rpm_pkgs=["fedy"],
        available=is_fedora,
        availability_note="" if is_fedora else "Exclusivo para Fedora (RPM) — não aplicável nesta distribuição.",
    )

    # 5. CLIENTES DE E-MAIL
    add_item(
        "thunderbird",
        "Mozilla Thunderbird",
        "Clientes de E-mail",
        "Cliente de e-mail oficial da Mozilla.",
        bins=["thunderbird"],
        deb_pkgs=["thunderbird"],
        rpm_pkgs=["thunderbird"],
        arch_pkgs=["thunderbird"],
        snap_name="thunderbird",
        flatpak_id="org.mozilla.Thunderbird",
        recommended=(not is_gnome and not is_kde),
        extra_action_id="purge_thunderbird_snap_flatpak" if pm == "deb" else "",
        extra_action_label="Remover Snap/Flatpak" if pm == "deb" else "",
    )
    add_item(
        "evolution",
        "Evolution (GNOME)",
        "Clientes de E-mail",
        "Recomendado para o seu ambiente GNOME atual (integração nativa com Contas Online)."
        if is_gnome
        else ("Ambiente atual não é GNOME/KDE — disponível como opção GTK." if not is_kde else "Cliente oficial do ambiente GNOME."),
        bins=["evolution"],
        deb_pkgs=["evolution"],
        rpm_pkgs=["evolution"],
        arch_pkgs=["evolution"],
        flatpak_id="org.gnome.Evolution",
        recommended=is_gnome,
    )
    add_item(
        "kmail",
        "KMail (KDE Plasma)",
        "Clientes de E-mail",
        "Recomendado para o seu ambiente KDE Plasma atual (integração nativa com Kontact/KWallet)."
        if is_kde
        else ("Ambiente atual não é GNOME/KDE — disponível como opção Qt/KDE." if not is_gnome else "Cliente oficial do ambiente KDE Plasma."),
        bins=["kmail"],
        deb_pkgs=["kmail"],
        rpm_pkgs=["kmail"],
        arch_pkgs=["kmail"],
        flatpak_id="org.kde.kmail2",
        recommended=is_kde,
    )

    # 6. DESENVOLVIMENTO / UTILITÁRIOS
    add_item(
        "vscode",
        "Visual Studio Code",
        "Desenvolvimento / Utilitários",
        "Editor de código oficial da Microsoft.",
        bins=["code"],
        deb_pkgs=["code"],
        rpm_pkgs=["code"],
        arch_pkgs=["visual-studio-code-bin", "code"],
        snap_name="code",
        flatpak_id="com.visualstudio.code",
        recommended=True,
    )
    add_item(
        "github_desktop",
        "GitHub Desktop",
        "Desenvolvimento / Utilitários",
        "Cliente visual para gerenciar repositórios, branches e commits Git.",
        bins=["github-desktop"],
        deb_pkgs=["github-desktop"],
        rpm_pkgs=["github-desktop"],
        arch_pkgs=["github-desktop-bin"],
        flatpak_id="io.github.shiftey.Desktop",
    )
    add_item(
        "gparted",
        "GParted",
        "Desenvolvimento / Utilitários",
        "Editor gráfico de partições (EXT4, BTRFS, NTFS, FAT32).",
        bins=["gparted"],
        deb_pkgs=["gparted"],
        rpm_pkgs=["gparted"],
        arch_pkgs=["gparted"],
    )
    add_item(
        "flameshot",
        "Flameshot",
        "Desenvolvimento / Utilitários",
        "Ferramenta avançada de captura de tela com anotações, setas e desfoque.",
        bins=["flameshot"],
        deb_pkgs=["flameshot"],
        rpm_pkgs=["flameshot"],
        arch_pkgs=["flameshot"],
        flatpak_id="org.flameshot.Flameshot",
    )

    return items


def scan_environment() -> EnvironmentStatus:
    pm = detect_pkg_manager()
    distro_name = _get_distro_name()
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "Desconhecido")
    is_gnome = "gnome" in desktop.lower()
    is_kde = "kde" in desktop.lower() or "plasma" in desktop.lower()

    flatpak_ok = bool(shutil.which("flatpak"))
    flathub_ok = False
    if flatpak_ok:
        res = subprocess.run(["flatpak", "remotes"], text=True, capture_output=True)
        flathub_ok = "flathub" in res.stdout.lower()

    snap_ok = bool(shutil.which("snap")) and (Path("/run/snapd.socket").exists() or bool(shutil.which("snapd")))
    tweaks_ok = bool(shutil.which("gnome-tweaks"))
    gsoftware_ok = bool(shutil.which("gnome-software"))

    rpmfusion_ok = False
    if pm == "rpm":
        rpmfusion_ok = _check_rpm_installed("rpmfusion-free-release") or _check_rpm_installed("rpmfusion-nonfree-release")

    nautilus_ext_paths = [
        Path("/usr/share/nautilus-python/extensions"),
        Path("/usr/lib/x86_64-linux-gnu/nautilus/extensions-4"),
        Path("/usr/lib64/nautilus/extensions-4"),
    ]
    nautilus_ok = any(p.exists() and any(p.iterdir()) for p in nautilus_ext_paths)

    catalog = build_apps_catalog(pm, is_gnome, is_kde)

    return EnvironmentStatus(
        pkg_manager=pm,
        distro_name=distro_name,
        is_gnome=is_gnome,
        is_kde=is_kde,
        desktop_env=desktop,
        flatpak_installed=flatpak_ok,
        flathub_configured=flathub_ok,
        snap_installed=snap_ok,
        gnome_tweaks_installed=tweaks_ok,
        gnome_software_installed=gsoftware_ok,
        nautilus_ext_installed=nautilus_ok,
        rpmfusion_installed=rpmfusion_ok,
        apps_catalog=catalog,
    )

