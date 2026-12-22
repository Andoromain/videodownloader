#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"

BACKEND_DIR="backend"
# Même port que le backend. Jamais « localhost » : en IPv6, un autre programme
# pourrait y répondre.
UI_URL="http://127.0.0.1:${BACKEND_PORT:-8090}"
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
echo "Démarrage du backend Python sur $UI_URL..."
python3 "$BACKEND_DIR/main.py" &
BACKEND_PID=$!
echo "Backend PID: $BACKEND_PID"

# Vérifie que c'est bien notre backend qui répond, et non un autre programme.
backend_ready() {
  python3 -c "import sys; sys.path.insert(0, 'desktop'); import backend_process as b; sys.exit(not b.is_ready())"
}

READY=""
for _ in $(seq 1 30); do
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then break; fi
  if backend_ready; then READY=1; break; fi
  sleep 0.5
done
if [[ -z "$READY" ]]; then
  echo "Le backend n'a pas démarré. Le port ${BACKEND_PORT:-8090} est peut-être déjà utilisé." >&2
  kill "$BACKEND_PID" 2>/dev/null || true
  exit 1
fi
echo "Backend prêt."

# Le code n'est jamais passé au navigateur en argument : ps le montrerait à tous.
echo ""
echo "Code de connexion à coller dans la page :"
python3 -c "import sys; sys.path.insert(0, '$BACKEND_DIR'); import security; print('  ' + security.api_token())"

if command -v xdg-open &>/dev/null; then
  xdg-open "$UI_URL" &
elif command -v open &>/dev/null; then
  open "$UI_URL" &
fi

echo ""
echo "=== Installation de l'extension navigateur ==="
echo "(Firefox : voir le README.)"
echo "1. Ouvrez chrome://extensions"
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
echo "- Interface web : $UI_URL"
echo "- Extension : clic sur l'icône ou clic-droit sur un lien/média"
echo ""
echo "Appuyez sur Ctrl+C pour arrêter le backend."
wait $BACKEND_PID
