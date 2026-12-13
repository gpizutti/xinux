#!/usr/bin/env bash
set -e

APP_NAME="xinux"
VERSION="0.8.0-beta"
ARCH_DEB="all"
MAINTAINER="https://github.com/gpizutti"
DESC="Xinux (Beta 0.8) - Otimizações do Xavier para Linux (ZRAM, BTRFS, GRUB e Manutenção)"

rm -rf build_root dist_packages Xinux.AppDir

# Limpeza de temporários Python (__pycache__, *.pyc, *.pyo, caches de ferramentas)
cleanup_python_temps() {
  local target_dir="${1:-.}"
  [ -d "$target_dir" ] || return 0
  find "$target_dir" \
    \( -name "__pycache__" -o -name ".pytest_cache" -o -name ".ruff_cache" -o -name ".mypy_cache" -o -name ".cache" \) \
    -prune -exec rm -rf {} + 2>/dev/null || true
  find "$target_dir" -type f \( -name "*.pyc" -o -name "*.pyo" \) -delete 2>/dev/null || true
}

cleanup_python_temps "."
mkdir -p build_root/opt/xinux
mkdir -p build_root/usr/bin
mkdir -p build_root/usr/share/applications
mkdir -p build_root/usr/share/icons/hicolor/scalable/apps
mkdir -p build_root/usr/share/metainfo
mkdir -p dist_packages

# 1. Copiar código-fonte e assets do projeto
cp -r main.py core gui backend assets build_root/opt/xinux/
cleanup_python_temps "build_root"

# 2. Criar executável wrapper em /usr/bin/xinux
cat << 'EOF' > build_root/usr/bin/xinux
#!/usr/bin/env bash
exec python3 /opt/xinux/main.py "$@"
EOF
chmod +x build_root/usr/bin/xinux

# 3. Garantir arquivos .desktop alinhados ao ID do AppStream (br.com.xinux.optimizer)
cat << 'EOF' > br.com.xinux.optimizer.desktop
[Desktop Entry]
Name=Xinux
Comment=Otimizador de ZRAM, BTRFS, GRUB, Navegadores e Manutenção do Xavier
Exec=xinux
Icon=xinux
Terminal=false
Type=Application
Categories=System;Monitor;
Keywords=zram;swap;btrfs;grub;limpeza;xinux;
StartupWMClass=br.com.xinux.optimizer
EOF
cp br.com.xinux.optimizer.desktop xinux.desktop

# 4. Gerar metadados AppStream (.metainfo.xml) com versão 0.8.0-beta
cat << 'EOF' > br.com.xinux.optimizer.metainfo.xml
<?xml version="1.0" encoding="UTF-8"?>
<component type="desktop-application">
  <id>br.com.xinux.optimizer</id>
  <metadata_license>CC0-1.0</metadata_license>
  <project_license>GPL-3.0-or-later</project_license>
  <name>Xinux</name>
  <summary>Otimizador completo de ZRAM, BTRFS, GRUB, Navegadores e Manutenção do Sistema</summary>

  <description>
    <p>
      O Xinux é uma ferramenta gráfica moderna em GTK4 e Libadwaita desenvolvida por Xavier para extrair o máximo de desempenho e estabilidade do seu sistema Linux.
    </p>
    <p>Principais recursos incluídos:</p>
    <ul>
      <li>Configuração inteligente de ZRAM e Swapfile de apoio conforme o hardware detectado</li>
      <li>Monitoramento em tempo real da compressão de memória (mm_stat)</li>
      <li>Análise de blocos (compsize) e compressão transparente para partições BTRFS</li>
      <li>Editor visual do menu e parâmetros do GRUB</li>
      <li>Limpeza segura de cache de navegadores, pacotes órfãos e reparo do APT/DNF/Pacman</li>
    </ul>
  </description>

  <launchable type="desktop-id">br.com.xinux.optimizer.desktop</launchable>

  <url type="homepage">https://github.com/gpizutti/xinux</url>
  <url type="bugtracker">https://github.com/gpizutti/xinux/issues</url>
  <url type="donation">https://link.mercadopago.com.br/xinux</url>
  <developer id="io.github.gpizutti">
    <name>Xavier (gpizutti)</name>
  </developer>

  <releases>
    <release version="0.8.0-beta" date="2026-12-12">
      <description>
        <p>Versão Beta 0.8 do Xinux com suporte a ZRAM, Monitor, BTRFS, GRUB e Manutenção.</p>
      </description>
    </release>
  </releases>

  <content_rating type="oars-1.1" />
</component>
EOF

# 5. Instalar ícone, .desktop e .metainfo.xml no build_root
cp assets/xinux_logo.svg build_root/usr/share/icons/hicolor/scalable/apps/xinux.svg
cp br.com.xinux.optimizer.desktop build_root/usr/share/applications/br.com.xinux.optimizer.desktop
cp xinux.desktop build_root/usr/share/applications/xinux.desktop
rm -f build_root/usr/share/metainfo/xinux.appdata.xml
cp br.com.xinux.optimizer.metainfo.xml build_root/usr/share/metainfo/

# ==========================================
# GERAR PACOTE .DEB (Ubuntu / Debian / Mint)
# ==========================================
fpm -s dir -t deb \
  -n "$APP_NAME" \
  -v "$VERSION" \
  -a "$ARCH_DEB" \
  -m "$MAINTAINER" \
  --license "GPL-3.0" \
  --url "https://github.com/gpizutti/xinux" \
  --description "$DESC" \
  -d "python3" \
  -d "python3-gi" \
  -d "gir1.2-gtk-4.0" \
  -d "gir1.2-adw-1" \
  -d "policykit-1 | pkexec" \
  -C build_root \
  -p "dist_packages/${APP_NAME}_${VERSION}_${ARCH_DEB}.deb" \
  opt usr

# ==========================================
# GERAR PACOTE .RPM (via conversão limpa do .DEB)
# ==========================================
cd dist_packages
fakeroot alien --to-rpm --scripts --keep-version "${APP_NAME}_${VERSION}_${ARCH_DEB}.deb"
cd ..

# ==========================================
# GERAR .APPIMAGE (Portátil Universal)
# ==========================================
mkdir -p Xinux.AppDir/usr/bin
mkdir -p Xinux.AppDir/opt/xinux
mkdir -p Xinux.AppDir/usr/share/applications
mkdir -p Xinux.AppDir/usr/share/icons/hicolor/scalable/apps
mkdir -p Xinux.AppDir/usr/share/metainfo
cp -r build_root/opt/xinux/* Xinux.AppDir/opt/xinux/
cp assets/xinux_logo.svg Xinux.AppDir/xinux.svg
cp assets/xinux_logo.svg Xinux.AppDir/usr/share/icons/hicolor/scalable/apps/xinux.svg
cp br.com.xinux.optimizer.desktop Xinux.AppDir/br.com.xinux.optimizer.desktop
cp br.com.xinux.optimizer.desktop Xinux.AppDir/usr/share/applications/br.com.xinux.optimizer.desktop
cp xinux.desktop Xinux.AppDir/xinux.desktop
cp xinux.desktop Xinux.AppDir/usr/share/applications/xinux.desktop
rm -f Xinux.AppDir/usr/share/metainfo/xinux.appdata.xml
cp br.com.xinux.optimizer.metainfo.xml Xinux.AppDir/usr/share/metainfo/

cat << 'EOF' > Xinux.AppDir/AppRun
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "${0}")")"
exec /usr/bin/python3 "${HERE}/opt/xinux/main.py" "$@"
EOF
chmod +x Xinux.AppDir/AppRun

cleanup_python_temps "Xinux.AppDir"
cleanup_python_temps "."
ARCH=x86_64 ./appimagetool Xinux.AppDir "dist_packages/Xinux-${VERSION}-x86_64.AppImage"

echo "----------------------------------------------------"
echo "Pacotes gerados com sucesso em ./dist_packages/:"
ls -lh dist_packages/
