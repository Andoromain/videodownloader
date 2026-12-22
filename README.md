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
| Sélection individuelle des fichiers (multi-fichier) | ✅ | ✅ (torrents) |
| Aspirateur de site (capture de site entier) | ✅ | ✅ (récursif, profondeur limitée) |
| Support FTP, HTTPS, torrents, metalink | ✅ | ✅ (via aria2) |
| Limite d'essais, split, connexions par serveur | ✅ | ✅ |
| Antivirus après téléchargement | ✅ | ✅ (avec ClamAV) |

## Application de bureau (Linux)

Interface native Qt 5, sans navigateur : liste des téléchargements avec progression, vitesse et temps restant, filtres par état, recherche, thèmes clair et sombre.

```bash
bash scripts/build_deb.sh 1.5
sudo apt install ./dist/videodownloader_1.5_amd64.deb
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

Avec le paquet `.deb`, l'icône **VideoDownloader** ouvre une application de bureau native (Qt 5), sans navigateur. La fermer arrête le backend ; si des téléchargements sont en cours, elle propose de les laisser continuer en arrière-plan. Sinon, ils reprennent à la prochaine ouverture, sauf les téléchargements planifiés. Une ligne en erreur se relance avec **Réessayer**.

**Torrents** : dans **Ajouter**, collez un lien `magnet:` ou choisissez **Ouvrir un fichier torrent…**. Pendant le téléchargement, votre adresse IP est visible des autres participants et des morceaux leur sont envoyés. L'envoi s'arrête une fois le téléchargement terminé.

Si le torrent contient plusieurs fichiers, l'application demande lesquels prendre. Le choix reste modifiable par un clic droit, **Choisir les fichiers…**. Pour ouvrir VideoDownloader en cliquant sur un lien magnet, utilisez **Outils → Ouvrir les liens magnet avec VideoDownloader**.

**Antivirus** : si [ClamAV](https://www.clamav.net) est installé (`sudo apt install clamav clamav-freshclam`), chaque fichier est analysé sur votre ordinateur à la fin du téléchargement. En cas de menace, l'application demande s'il faut supprimer ou garder le fichier. Une analyse utilise environ 1 Go de mémoire. Les fichiers de plus de 2 Go ne sont pas analysés. Réglage : **Outils → Antivirus…**.

**Démarrer avec l'ordinateur** : option du menu **Outils**, désactivée au départ. L'application s'ouvre alors en arrière-plan, sans fenêtre.

L'application demande à GitHub, au démarrage puis chaque jour, si une nouvelle version existe. Elle n'installe rien et n'envoie aucune donnée sur vos téléchargements. Pour désactiver cette recherche, définissez `VIDEODOWNLOADER_NO_UPDATE_CHECK=1`.

L'extension navigateur a besoin que l'application soit ouverte ou en arrière-plan.

## Installer l'extension

**Chrome sous Linux** : le paquet `.deb` déclare l'extension. Fermez Chrome, rouvrez-le, puis cliquez sur **Activer** s'il le demande.

**Firefox** : la version normale n'accepte que les extensions signées par Mozilla. Si le paquet contient la version signée, ouvrez **Outils → Extension du navigateur… → Installer dans Firefox**.

**Autres cas** (Edge, Windows, macOS) : ouvrez `chrome://extensions`, activez le **Mode développeur**, cliquez sur **Charger l'extension non empaquetée** et choisissez le dossier `extension/`. Dans Firefox, `about:debugging#/runtime/this-firefox` permet un essai jusqu'à la fermeture du navigateur.

Ensuite, dans l'application, ouvrez **Outils → Extension du navigateur…**, copiez le code et collez-le dans la page **Connexion à l'application** de l'extension.

### Signer l'extension pour Firefox

1. Créez l'archive : `cd extension && zip -r ../dist/videodownloader-firefox.zip . -x '*.svg'`
2. Sur <https://addons.mozilla.org/developers/>, envoyez-la en choisissant la distribution **On your own** (hors catalogue).
3. Enregistrez le fichier signé sous `extension-signed/videodownloader.xpi`, puis reconstruisez le paquet `.deb`.

Chaque nouvelle version de l'extension doit être signée à nouveau.

## Sécurité

- Le backend écoute sur `127.0.0.1` et exige un code (`Authorization: Bearer …`) pour toute l'API, sauf `/api/version`. Le code est créé au premier lancement dans `~/.config/videodownloader/api-token` (Windows : `%APPDATA%\videodownloader`), lisible par vous seul.
- Les requêtes venant d'un site web (`Origin`) ou d'un nom d'hôte inconnu (`Host`) sont refusées. `BACKEND_ALLOWED_HOSTS` permet d'ajouter des noms.
- Interface web : la page demande le code. `run.sh` l'affiche dans le terminal ; sinon, lisez le fichier `api-token`. Il est oublié à la fermeture de l'onglet.
- L'application et l'extension vérifient l'identité du serveur (HMAC) avant de lui envoyer le code.
- L'extension Chrome est signée à l'installation avec une clé créée sur la machine, lisible par root seul (`/var/lib/videodownloader`).
- Les catégories ne peuvent viser qu'un sous-dossier non caché du dossier personnel ou d'un disque externe. `DOWNLOAD_ROOTS` permet d'ajouter des dossiers.
- `aria2c` est lancé sur un port libre, avec un nouveau secret RPC à chaque démarrage.

## Utilisation

- **Interface web** : collez une ou plusieurs URL, configurez catégorie, connexions, split, limite bande passante, planification
- **Extension** : survolez une vidéo et cliquez sur **Télécharger**, ou cliquez sur l'icône de l'extension pour choisir parmi les vidéos de la page. Un clic droit fonctionne aussi sur un lien ou un média.
- **Lecteurs intégrés** : l'extension retient, en mémoire et par onglet, les flux chargés par la page. Si le site n'est pas reconnu, l'application essaie ces flux. Lancez la lecture avant de cliquer sur **Télécharger**. Rien n'est envoyé avant votre clic.
- **Non pris en charge** : vidéos protégées contre la copie (DRM) et vidéos qui demandent un compte.
- **YouTube et autres sites** : installez une fois le moteur [yt-dlp](https://github.com/yt-dlp/yt-dlp) par **Outils → Moteur vidéo…**. `ffmpeg` est nécessaire pour les hautes qualités. Ne téléchargez que les vidéos que vous avez le droit de copier.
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

Le binaire résultant fonctionne sur la plateforme de build.

## Licence

Copyright (C) 2026 Ando RAZAFINANDRASANA

VideoDownloader est un logiciel libre, distribué sous la [licence publique générale GNU, version 3](LICENSE) ou, à votre choix, toute version ultérieure. Il est fourni sans aucune garantie.

`aria2`, `yt-dlp`, `ffmpeg` et PyQt5 sont des logiciels séparés, sous leurs propres licences.
