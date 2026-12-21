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
mkdir -p "$PKG_DIR/usr/local/share/videodownloader"
mkdir -p "$PKG_DIR/usr/share/applications"
mkdir -p "$PKG_DIR/usr/share/pixmaps"

# Contrôle .deb
cat > "$PKG_DIR/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: net
Priority: optional
Architecture: amd64
Depends: python3, aria2
Maintainer: Ando RAZAFINANDRASANA <45089281+Andoromain@users.noreply.github.com>
Description: Gestionnaire de téléchargements multiplateforme inspiré d'IDM.
 Téléchargement multi-connexion avec reprise, détection de vidéo via extension
 navigateur, catégories, planification et limite de bande passante.
 Homepage: https://github.com/Andoromain/videodownloader
EOF

# Copie des fichiers
cp -r backend frontend extension README.md run.sh setup.py "$PKG_DIR/usr/local/share/videodownloader/"

# Icône du menu
cp extension/icons/icon-128.png "$PKG_DIR/usr/share/pixmaps/videodownloader.png"

# Lanceur
cat > "$PKG_DIR/usr/local/bin/videodownloader" <<'EOF'
#!/bin/bash
exec python3 /usr/local/share/videodownloader/backend/main.py "$@"
EOF
chmod +x "$PKG_DIR/usr/local/bin/videodownloader"

# Entrée menu
cat > "$PKG_DIR/usr/share/applications/videodownloader.desktop" <<EOF
[Desktop Entry]
Name=VideoDownloader
Comment=Gestionnaire de téléchargements inspiré d'IDM
Exec=videodownloader
Icon=videodownloader
Terminal=false
Type=Application
Categories=Network;FileTransfer;
EOF

# Permissions DEBIAN
chmod 755 "$PKG_DIR/DEBIAN"

# Construction du .deb
dpkg-deb --build "$PKG_DIR" "dist/${PKG_NAME}_${VERSION}_amd64.deb"
echo "Paquet .deb créé: dist/${PKG_NAME}_${VERSION}_amd64.deb"
