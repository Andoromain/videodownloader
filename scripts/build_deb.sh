#!/bin/bash
# scripts/build_deb.sh — Construit un paquet .deb pour Debian/Ubuntu
set -euo pipefail

VERSION="${1:-2.1.0}"
# Une version Debian doit commencer par un chiffre (ex. "v2.1.0" -> "2.1.0")
VERSION="${VERSION#v}"
VERSION="$(printf '%s' "$VERSION" | tr -c 'A-Za-z0-9.+~\n' '.')"
if ! [[ "$VERSION" =~ ^[0-9] ]]; then
  echo "Version invalide pour un paquet .deb : '$1' (elle doit commencer par un chiffre)" >&2
  exit 1
fi
PKG_NAME="videodownloader"
DEB_DIR="dist/deb"
PKG_DIR="$DEB_DIR/${PKG_NAME}_${VERSION}_amd64"

rm -rf "$DEB_DIR"
mkdir -p "$PKG_DIR/DEBIAN"
mkdir -p "$PKG_DIR/usr/local/bin"
mkdir -p "$PKG_DIR/usr/lib/videodownloader"
mkdir -p "$PKG_DIR/usr/share/applications"

# Contrôle .deb
cat > "$PKG_DIR/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: net
Priority: optional
Architecture: amd64
Depends: python3, aria2, python3-pyqt5, libqt5svg5, libglib2.0-bin, openssl
Recommends: ffmpeg, pkexec | policykit-1
Suggests: nodejs, clamav, clamav-freshclam
Maintainer: Ando RAZAFINANDRASANA <45089281+Andoromain@users.noreply.github.com>
Description: Gestionnaire de téléchargements multiplateforme inspiré d'IDM.
 Téléchargement multi-connexion avec reprise, détection de vidéo via extension
 navigateur, catégories, planification et limite de bande passante.
 Homepage: https://github.com/Andoromain/videodownloader
EOF

# Copie des fichiers
cp -r backend desktop extension README.md "$PKG_DIR/usr/lib/videodownloader/"

# Extension Firefox : présente seulement une fois signée par Mozilla.
if [[ -f extension-signed/videodownloader.xpi ]]; then
  cp -r extension-signed "$PKG_DIR/usr/lib/videodownloader/"
fi

find "$PKG_DIR/usr/lib/videodownloader" -name __pycache__ -type d -prune -exec rm -rf {} +

# Licence, au format Debian
mkdir -p "$PKG_DIR/usr/share/doc/videodownloader"
cat > "$PKG_DIR/usr/share/doc/videodownloader/copyright" <<EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: VideoDownloader
Source: https://github.com/Andoromain/videodownloader

Files: *
Copyright: 2026 Ando RAZAFINANDRASANA
License: GPL-3+
 Logiciel libre, distribué sous la licence publique générale GNU, version 3
 ou, à votre choix, toute version ultérieure. Aucune garantie.
 .
 Texte complet : /usr/share/common-licenses/GPL-3
EOF

# Icône du menu
install -D -m 644 desktop/icons/videodownloader.svg \
  "$PKG_DIR/usr/share/icons/hicolor/scalable/apps/videodownloader.svg"

# Lanceur
install -m 755 scripts/videodownloader "$PKG_DIR/usr/local/bin/videodownloader"

# Entrée menu
cat > "$PKG_DIR/usr/share/applications/videodownloader.desktop" <<EOF
[Desktop Entry]
Name=VideoDownloader
Comment=Gestionnaire de téléchargements inspiré d'IDM
Exec=videodownloader %U
MimeType=x-scheme-handler/magnet;application/x-bittorrent;
Icon=videodownloader
Terminal=false
StartupWMClass=videodownloader
Type=Application
Categories=Network;FileTransfer;
EOF

# Déclaration de l'extension à Chrome, signée avec une clé propre à la machine
install -m 755 scripts/deb/postinst scripts/deb/prerm scripts/deb/postrm "$PKG_DIR/DEBIAN/"

# Permissions DEBIAN
chmod 755 "$PKG_DIR" "$PKG_DIR/DEBIAN"

# root exécute des fichiers du paquet : lui seul doit pouvoir les modifier.
chmod -R u=rwX,go=rX "$PKG_DIR/usr"

# Construction du .deb
dpkg-deb --root-owner-group --build "$PKG_DIR" "dist/${PKG_NAME}_${VERSION}_amd64.deb"
echo "Paquet .deb créé: dist/${PKG_NAME}_${VERSION}_amd64.deb"
