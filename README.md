# VideoDownloader

Gestionnaire de téléchargements multiplateforme inspiré d'IDM, basé sur **aria2** avec un **détecteur de vidéo** pour navigateur.

## Fonctionnalités (v2.0)

| Fonctionnalité | IDM | VideoDownloader |
|---|---|---|
| Téléchargement multi-connexion (segmentation) | ✅ | ✅ |
| Reprise de téléchargement interrompu | ✅ | ✅ |
| Détection vidéo sur page web (extension) | ✅ | ✅ |
| Menu contextuel clic-droit (liens, média) | ✅ | ✅ |
| Interface de gestion des téléchargements | ✅ | ✅ |
| Pause / reprise / suppression | ✅ | ✅ |
| Multiplateforme (Win/Linux/macOS) | ❌ Windows seulement | ✅ |
| Catégories avec dossiers dédiés | ✅ | ✅ |
| Limite de bande passante (globale + par téléchargement) | ✅ | ✅ |
| Téléchargements planifiés | ✅ | ✅ |
| Sélection individuelle des fichiers (multi-fichier) | ✅ | Partielle* |
| Aspirateur de site (capture de site entier) | ✅ | ✅ (récursif, profondeur limitée) |
| Support FTP, HTTPS, torrents, metalink | ✅ | ✅ (via aria2) |
| Limite d'essais, split, connexions par serveur | ✅ | ✅ |
| Antivirus intégré après téléchargement | ✅ | ❌ |

\* aria2 ne propose pas d'API native de sélection de fichiers par index ; l'interface affiche la liste mais la désélection nécessite l'arrêt du téléchargement.

## Application de bureau (Linux)

Interface native Qt 5, sans navigateur : liste des téléchargements avec progression, vitesse et temps restant, filtres par état, recherche, thèmes clair et sombre.

```bash
bash scripts/build_deb.sh 0.9
sudo apt install ./dist/videodownloader_0.9_amd64.deb
```

Tests : `python3 -m unittest discover -s tests`

## Nouveautés v2.1

- **Thème sombre / clair** — bascule depuis l'interface (mémorisé dans `localStorage`)
- **Notifications desktop** — notification à la fin de chaque téléchargement terminé (requiert l'autorisation du navigateur)
- **Limite de bande passante globale dynamique** — ajustable à chaud via l'API (`/api/global-option`) sans redémarrer le backend
- **Limite de bande passante par catégorie** — chaque catégorie peut avoir sa propre limite

## Architecture

```
┌─────────────────────────────────────┐
│  Extension Chrome / Firefox         │
│  Détecte .m3u8, .mp4, .mpd, .webm   │
│  Menu contextuel clic-droit         │
└──────────┬──────────────────────────┘
           │ localhost:8090 (REST)
┌──────────▼──────────────────────────┐
│  Backend Python                     │
│  Pilotage d'aria2 via JSON-RPC      │
│  Catégories, planification, grabber │
└──────────┬──────────────────────────┘
           │ RPC JSON-RPC
┌──────────▼──────────────────────────┐
│  aria2c (moteur multi-connexion)    │
└─────────────────────────────────────┘
```

## Prérequis

- Python 3 (stdlib uniquement, aucun `pip install`)
- [aria2](https://aria2.github.io/) (`aria2c`) — moteur de téléchargement multi-connexion
- Navigateur Chrome/Edge ou Firefox pour l'extension

### Installer aria2

```bash
# Ubuntu / Debian
sudo apt install aria2

# macOS
brew install aria2

# Windows (Scoop)
scoop install aria2
# ou
choco install aria2
```

## Lancement

```bash
git clone <ce-repo>   # ou copiez les fichiers
cd videodownloader
chmod +x run.sh
./run.sh
```

Le backend démarre sur `http://127.0.0.1:8090`. L'interface web s'ouvre automatiquement.

Avec le paquet `.deb`, l'icône **VideoDownloader** ouvre une application de bureau native (Qt 5), sans navigateur. La fermer arrête le backend ; si des téléchargements sont en cours, elle propose de les laisser continuer en arrière-plan. L'extension navigateur a besoin que l'application soit ouverte ou en arrière-plan.

## Charger l'extension

1. Ouvrez `chrome://extensions` (Chrome/Edge) ou `about:addons` → Extensions (Firefox)
2. Activez le **Mode développeur**
3. Cliquez **Charger l'extension non empaquetée**
4. Sélectionnez le dossier `extension/`
5. Dans l'application, ouvrez **Outils → Connecter l'extension…**, copiez le code et collez-le dans les options de l'extension

## Sécurité

- Le backend écoute sur `127.0.0.1` et exige un code (`Authorization: Bearer …`) pour toute l'API, sauf `/api/version`. Le code est créé au premier lancement dans `~/.config/videodownloader/api-token` (Windows : `%APPDATA%\videodownloader`), lisible par vous seul.
- Les requêtes venant d'un site web (`Origin`) ou d'un nom d'hôte inconnu (`Host`) sont refusées. `BACKEND_ALLOWED_HOSTS` permet d'ajouter des noms.
- Interface web : la page demande le code. `run.sh` l'affiche dans le terminal ; sinon, lisez le fichier `api-token`. Il est oublié à la fermeture de l'onglet.
- L'application et l'extension vérifient l'identité du serveur (HMAC) avant de lui envoyer le code.
- Les catégories ne peuvent viser qu'un sous-dossier non caché du dossier personnel ou d'un disque externe. `DOWNLOAD_ROOTS` permet d'ajouter des dossiers.
- `aria2c` est lancé sur un port libre, avec un nouveau secret RPC à chaque démarrage.

## Utilisation

- **Interface web** : collez une ou plusieurs URL, configurez catégorie, connexions, split, limite bande passante, planification
- **Extension** : clic sur l'icône pour analyser la page, ou clic-droit sur un lien/média → "Télécharger avec VideoDownloader"
- **Catégories** : créez des catégories avec dossiers dédiés et limite de bande passante
- **Aspirateur de site** : saisissez une URL, profondeur et nombre max de fichiers, le site est aspiré récursivement

## Multiplateforme

Le backend est en Python pur (stdlib). `aria2c` est disponible sur Windows, Linux et macOS. L'extension est un WebExtension standard (Manifest V3).

### Build d'un binaire standalone (optionnel)

Pour distribuer sans installer Python, vous pouvez figer le backend avec PyInstaller ou Nuitka :

```bash
pip install pyinstaller
cd backend
pyinstaller --onefile main.py
```

Le binaire résultant fonctionne sur la plateforme de build. Pour du vrai multiplateforme sans dépendance système, envisagez de réécrire le backend en Go (binaires statiques natifs pour Windows/Linux/macOS).

## Licence

Ce projet est un logiciel original. `aria2` reste sous sa licence d'origine (GPLv2).
