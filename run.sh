#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"

BACKEND_DIR="backend"
DOWNLOAD_DIR="downloads"

echo "=== VideoDownloader — Setup ==="

if ! command -v aria2c &>/dev/null; then
  echo "aria2c n'est pas installé."
  echo "  Ubuntu/Debian: sudo apt install aria2"
  echo "  macOS:         brew install aria2"
  echo "  Windows:       scoop install aria2  ou  choco install aria2"
  read -p "Continuer sans aria2c ? (o/N) " -n 1 -r
  echo
  if [[ ! $REPLY =~ ^[Oo]$ ]]; then exit 1; fi
fi

mkdir -p "$DOWNLOAD_DIR"
echo "Démarrage du backend Python sur http://localhost:8090..."
python3 "$BACKEND_DIR/main.py" &
BACKEND_PID=$!
echo "Backend PID: $BACKEND_PID"

for i in $(seq 1 20); do
  if curl -s http://localhost:8090/api/version >/dev/null 2>&1; then
    echo "Backend prêt."
    break
  fi
  sleep 0.5
done

TOKEN="$(python3 -c "import sys; sys.path.insert(0, '$BACKEND_DIR'); import security; print(security.api_token())")"
UI_URL="http://localhost:8090/#token=$TOKEN"

if command -v xdg-open &>/dev/null; then
  xdg-open "$UI_URL" &
elif command -v open &>/dev/null; then
  open "$UI_URL" &
fi

echo ""
echo "=== Installation de l'extension navigateur ==="
echo "1. Ouvrez chrome://extensions ou about:addons"
echo "2. Activez le « Mode développeur »"
echo "3. Cliquez sur « Charger l'extension non empaquetée »"
echo "4. Sélectionnez le dossier : $(pwd)/extension"
echo ""
echo "=== Fonctionnalités ==="
echo "- Téléchargement multi-connexion avec reprise (via aria2c)"
echo "- Catégories avec dossiers dédiés et limite de bande passante par catégorie"
echo "- Téléchargements planifiés (date/heure de démarrage)"
echo "- Options par téléchargement : connexions, split, essais, limite bande passante"
echo "- Sélection des fichiers dans un téléchargement multi-fichier"
echo "- Aspirateur de site récursif (profondeur limitée, ressources CSS/JS/images)"
echo "- Menu contextuel clic-droit sur tout lien/média"
echo ""
echo "=== Utilisation ==="
echo "- Interface web : http://localhost:8090"
echo "- Extension : clic sur l'icône ou clic-droit sur un lien/média"
echo ""
echo "Appuyez sur Ctrl+C pour arrêter le backend."
wait $BACKEND_PID
