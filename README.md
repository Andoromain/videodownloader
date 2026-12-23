# VideoDownloader

Gestionnaire de téléchargements libre : fichiers, vidéos et torrents. Il comprend une application de bureau pour Linux et Windows, une page web pour macOS, et une extension pour le navigateur.

**[Télécharger la dernière version](https://github.com/Andoromain/videodownloader/releases/latest)**

## Fonctionnalités

| Fonctionnalité | Application (Linux, Windows) | Page web (macOS, Linux) |
|---|---|---|
| Téléchargement en plusieurs connexions, pause et reprise | ✅ | ✅ |
| Adresses HTTP, HTTPS, FTP et SFTP | ✅ | ✅ |
| Torrents et liens magnet, avec choix des fichiers | ✅ | ✅ |
| Vidéos de YouTube et d'autres sites | ✅ | ❌ (moteur vidéo non installable depuis la page) |
| Catégories, limite de vitesse, téléchargements planifiés | ✅ | ✅ |
| Aspirateur de site (profondeur limitée) | ✅ | ✅ |
| Liste conservée après fermeture, bouton **Réessayer** | ✅ | ✅ |
| Analyse antivirus avec ClamAV | ✅ | ✅ (essayée sous Linux seulement) |
| Thèmes clair et sombre | ✅ | ✅ |
| Recherche, filtres et colonnes réglables | ✅ | ❌ |
| Démarrage avec l'ordinateur | ✅ | ❌ |
| Mise à jour depuis l'application | ✅ | ❌ |

## Installation

### Linux (Ubuntu, Debian)

Téléchargez le fichier `.deb` de la [dernière version](https://github.com/Andoromain/videodownloader/releases/latest), puis :

```bash
sudo apt install ./videodownloader_1.7_amd64.deb
```

L'icône **VideoDownloader** apparaît dans le menu des applications. Les fichiers vont dans `~/downloads`.

Compléments facultatifs :

- `ffmpeg` : nécessaire pour les hautes qualités vidéo.
- `clamav` et `clamav-freshclam` : nécessaires pour l'analyse antivirus.

### Windows (10 et 11, 64 bits)

Téléchargez `videodownloader-…-windows-setup.exe` de la [dernière version](https://github.com/Andoromain/videodownloader/releases/latest), puis lancez-le. `aria2` est inclus, et aucun droit d'administrateur n'est demandé.

L'installateur n'est pas signé : Windows peut afficher un avertissement « éditeur inconnu ». Ne continuez que si le fichier vient de la page ci-dessus.

Pour les hautes qualités vidéo, installez `ffmpeg` : `winget install Gyan.FFmpeg`.

### macOS (puce Apple)

1. Installez [aria2](https://aria2.github.io/) : `brew install aria2`.
2. Téléchargez le fichier macOS (`.tar.gz`) de la dernière version, décompressez-le, puis lancez le programme.
3. Ouvrez `http://127.0.0.1:8090` et collez le code de connexion. Il se trouve dans le fichier `api-token`, dont le programme affiche l'emplacement.

### Depuis le code source

Il faut Python 3 et `aria2`, sans aucun `pip install` :

```bash
git clone https://github.com/Andoromain/videodownloader.git
cd videodownloader
bash run.sh
```

La page web s'ouvre, et le code de connexion s'affiche dans le terminal.

## Installer l'extension

L'extension a besoin que VideoDownloader soit ouvert ou en arrière-plan.

**Chrome sous Linux** : le paquet `.deb` déclare l'extension. Fermez Chrome, rouvrez-le, puis cliquez sur **Activer** s'il le demande.

**Windows** : ouvrez **Outils → Extension du navigateur…**. L'application indique le dossier à choisir dans Chrome ou Edge.

**Edge sous Linux, ou Chrome sous macOS** : décompressez `videodownloader-extension-….zip` de la dernière version. Ouvrez `chrome://extensions`, activez le **Mode développeur**, cliquez sur **Charger l'extension non empaquetée** et choisissez le dossier.

**Firefox** : la version normale n'accepte que les extensions signées par Mozilla, et celle-ci ne l'est pas encore. `about:debugging#/runtime/this-firefox` permet un essai jusqu'à la fermeture du navigateur.

Ensuite, dans l'application, ouvrez **Outils → Extension du navigateur…**, copiez le code et collez-le dans la page **Connexion à l'application** de l'extension. Avec la page web, utilisez le code du fichier `api-token`.

## Utilisation

### Vidéos

- **YouTube et autres sites** : installez une fois le moteur [yt-dlp](https://github.com/yt-dlp/yt-dlp) par **Outils → Moteur vidéo…**. Si un site cesse de fonctionner, mettez le moteur à jour au même endroit.
- **Depuis le navigateur** : survolez une vidéo et cliquez sur **Télécharger**, ou cliquez sur l'icône de l'extension pour choisir parmi les vidéos de la page. Un clic droit fonctionne aussi sur un lien ou un média.
- **Lecteurs intégrés** : l'extension retient, en mémoire et par onglet, les flux chargés par la page. Si le site n'est pas reconnu, l'application essaie ces flux. Lancez la lecture avant de cliquer sur **Télécharger**. Rien n'est envoyé avant votre clic.

Ne téléchargez que les contenus que vous avez le droit de copier.

### Torrents

Dans **Ajouter**, collez un lien `magnet:` ou choisissez **Ouvrir un fichier torrent…**. Si le torrent contient plusieurs fichiers, l'application demande lesquels prendre. Le choix reste modifiable par un clic droit, **Choisir les fichiers…**.

Pour ouvrir VideoDownloader en cliquant sur un lien magnet, utilisez **Outils → Ouvrir les liens magnet avec VideoDownloader**. Sous Windows, les réglages s'ouvrent alors : choisissez-y VideoDownloader.

Pendant le téléchargement, votre adresse IP est visible des autres participants et des morceaux leur sont envoyés. L'envoi s'arrête une fois le téléchargement terminé.

### Antivirus

Si [ClamAV](https://www.clamav.net) est installé, chaque fichier est analysé à la fin du téléchargement. L'analyse se fait sur votre ordinateur : aucun fichier n'est envoyé. Sous Windows, ClamAV est facultatif : le système a déjà son propre antivirus.

Sous Linux :

```bash
sudo apt install clamav clamav-freshclam
```

```bash
sudo systemctl enable --now clamav-freshclam
```

La seconde commande garde la base de virus à jour. L'application avertit si la base a plus de 7 jours.

| État affiché | Signification |
|---|---|
| `Analyse…` | Analyse en attente ou en cours |
| `Sain` | Aucune menace connue trouvée |
| `Menace` | Menace trouvée : l'application demande s'il faut supprimer ou garder le fichier |
| `Non analysé` | Fichier trop gros (plus de 2 Go), trop complexe ou illisible |

« Sain » ne veut pas dire « sans danger » : restez prudent avec les programmes venant de sites inconnus. Une analyse prend au moins une dizaine de secondes et environ 1 Go de mémoire. Pour la couper, ouvrez **Outils → Antivirus…**. Pour analyser un fichier plus ancien, faites un clic droit, puis **Analyser avec l'antivirus**.

### Fermeture et démarrage

- Si des téléchargements sont en cours à la fermeture, l'application propose de les laisser continuer en arrière-plan. Sinon, ils reprennent à la prochaine ouverture.
- **Outils → Démarrer avec l'ordinateur** ouvre l'application en arrière-plan, sans fenêtre. Cette option est désactivée au départ.
- L'application demande à GitHub, au démarrage puis chaque jour, si une nouvelle version existe. Elle n'envoie aucune donnée sur vos téléchargements.
- **Mise à jour** : cliquez sur **Installer la version…** en bas de la fenêtre. L'application télécharge le fichier, contrôle son empreinte, l'installe, puis se rouvre. Sous Linux, le système demande votre mot de passe. Rien ne s'installe sans votre accord.

## Limites connues

- Les vidéos protégées contre la copie (DRM) et celles qui demandent un compte ne sont pas prises en charge.
- Les téléchargements planifiés sont oubliés à la fermeture.
- Les torrents ont été essayés sur un réseau local, pas avec un torrent public.
- Sous macOS, les nouveautés depuis la 1.3 n'ont pas été essayées.

## Sécurité

- Le backend écoute sur `127.0.0.1` et exige un code (`Authorization: Bearer …`) pour toute l'API, sauf `/api/version`. Le code est créé au premier lancement dans `~/.config/videodownloader/api-token` (Windows : `%APPDATA%\videodownloader`), lisible par vous seul.
- Les requêtes venant d'un site web (`Origin`) ou d'un nom d'hôte inconnu (`Host`) sont refusées. `BACKEND_ALLOWED_HOSTS` permet d'ajouter des noms.
- Interface web : la page demande le code. `run.sh` l'affiche dans le terminal ; sinon, lisez le fichier `api-token`. Il est oublié à la fermeture de l'onglet.
- L'application et l'extension vérifient l'identité du serveur (HMAC) avant de lui envoyer le code.
- L'extension Chrome est signée à l'installation avec une clé créée sur la machine, lisible par root seul (`/var/lib/videodownloader`).
- Les catégories ne peuvent viser qu'un sous-dossier non caché du dossier personnel ou d'un disque externe. Sous Windows, `AppData` est refusé. `DOWNLOAD_ROOTS` permet d'ajouter des dossiers.
- `aria2c` est lancé sur un port libre, avec un nouveau secret RPC à chaque démarrage.

## Réglages avancés

Variables d'environnement, à définir avant le lancement :

| Variable | Rôle | Valeur par défaut |
|---|---|---|
| `DOWNLOAD_DIR` | Dossier des téléchargements | `~/downloads` (application), `./downloads` (serveur seul) |
| `BACKEND_PORT` | Port du serveur local | `8090` |
| `ARIA2_BIN` | Emplacement d'`aria2c` | `aria2c` |
| `DOWNLOAD_ROOTS` | Dossiers autorisés en plus pour les catégories | aucun |
| `BACKEND_ALLOWED_HOSTS` | Noms d'hôte autorisés en plus | aucun |
| `VIDEODOWNLOADER_NO_UPDATE_CHECK` | `1` coupe la recherche de nouvelle version | non défini |

L'extension utilise le port `8090`.

## Développement

```
Extension (Manifest V3)   Application Qt 5   Page web
            └──────────────────┼───────────────┘
                 127.0.0.1:8090 (REST, avec code)
                      Serveur Python
            ┌──────────────────┼───────────────┐
         aria2c              yt-dlp         clamscan
   fichiers et torrents      vidéos         antivirus
```

| Dossier | Contenu |
|---|---|
| `backend/` | Serveur local, en Python sans dépendance |
| `desktop/` | Application de bureau PyQt5 |
| `frontend/` | Page web |
| `extension/` | Extension pour navigateur |
| `scripts/` | Construction du paquet `.deb` et de l'installateur Windows |
| `tests/` | Tests automatiques |

Lancer les tests (PyQt5 est nécessaire) :

```bash
python3 -m unittest discover -s tests
```

Construire le paquet Linux :

```bash
bash scripts/build_deb.sh 1.7
```

Construire l'installateur Windows, sur Windows, avec Python 3.12, Inno Setup 6 et `choco install aria2` :

```powershell
pip install -r scripts/windows/requirements.txt
powershell scripts/windows/build.ps1 -Version 1.7
```

GitHub Actions construit les fichiers Linux, Windows et macOS à chaque envoi sur `main`, et les joint à chaque version publiée.

### Signer l'extension pour Firefox

1. Créez l'archive : `cd extension && zip -r ../dist/videodownloader-firefox.zip . -x '*.svg'`
2. Sur <https://addons.mozilla.org/developers/>, envoyez-la en choisissant la distribution **On your own** (hors catalogue).
3. Enregistrez le fichier signé sous `extension-signed/videodownloader.xpi`, puis reconstruisez le paquet `.deb`.

Chaque nouvelle version de l'extension doit être signée à nouveau.

## Licence

Copyright (C) 2026 Ando RAZAFINANDRASANA

VideoDownloader est un logiciel libre, distribué sous la [licence publique générale GNU, version 3](LICENSE) ou, à votre choix, toute version ultérieure. Il est fourni sans aucune garantie.

`aria2`, `yt-dlp`, `ffmpeg`, ClamAV et PyQt5 sont des logiciels séparés, sous leurs propres licences.
