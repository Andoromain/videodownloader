"""Validation des données reçues par l'API."""
import base64
import binascii
import os
import re
import string
from datetime import datetime
from urllib.parse import urlparse, urlsplit

import system

DOWNLOAD_SCHEMES = ("http", "https", "ftp", "sftp", "magnet")
SITE_SCHEMES = ("http", "https")
GLOBAL_OPTIONS = ("max-overall-download-limit",)
SHARED_ROOTS = ("/media", "/mnt", "/run/media", "/Volumes")
# Windows : le dossier Démarrage s'y trouve, et ses fichiers s'exécutent.
PRIVATE_WINDOWS_FOLDER = "appdata"
MAX_URLS = 100
MAX_URL_LENGTH = 8192
MAX_NAME_LENGTH = 200
MAX_CATEGORY_LENGTH = 64
MAX_TITLE_BYTES = 150
MAX_STREAMS = 5
MAX_AGENT_LENGTH = 400
MAX_CONNECTIONS = 16
MAX_TRIES = 100
MAX_GRAB_DEPTH = 5
MAX_GRAB_FILES = 1000
MAX_TORRENT_FILES = 100_000
MAX_TORRENT_BYTES = 10 * 1024 * 1024
_LIMIT = re.compile(r"[0-9]{1,12}[KM]?")
_GID = re.compile(r"[0-9a-fA-F]{1,16}")
_VIDEO_ID = re.compile(r"v[0-9a-f]{15}")
_CHALLENGE = re.compile(r"[0-9A-Za-z_-]{16,128}")
_CONTROL = re.compile(r"[\x00-\x20\x7f]")
_AGENT = re.compile(r"[\x20-\x7e]+")
# « $ » et « ~ » : yt-dlp les remplacerait par des chemins.
_UNSAFE_TITLE = re.compile(r'[/\\:*?"<>|$~\x00-\x1f\x7f]+')
_FORBIDDEN = re.compile(r'[/\\:*?"<>|\x00-\x1f\x7f]' if system.WINDOWS
                        else r'[/\\\x00-\x1f\x7f]')


class InvalidInput(ValueError):
    """Donnée refusée ; le message est destiné à l'utilisateur."""


def url(value, schemes=DOWNLOAD_SCHEMES):
    # Un retour à la ligne permettrait d'ajouter des en-têtes HTTP.
    if (not isinstance(value, str) or len(value) > MAX_URL_LENGTH
            or _CONTROL.search(value)):
        raise InvalidInput("adresse invalide")
    try:
        parsed = urlparse(value)
    except ValueError as err:
        raise InvalidInput("adresse invalide") from err
    if parsed.scheme.lower() not in schemes:
        raise InvalidInput("type d'adresse non pris en charge")
    if parsed.scheme.lower() != "magnet" and not parsed.netloc:
        raise InvalidInput("adresse invalide")
    return value


def urls(value):
    if not isinstance(value, list) or not 0 < len(value) <= MAX_URLS:
        raise InvalidInput(f"entre 1 et {MAX_URLS} adresses requises")
    return [url(item) for item in value]


def torrent(value):
    """Fichier .torrent en base 64, contrôlé puis rendu tel quel."""
    if not isinstance(value, str) or len(value) > MAX_TORRENT_BYTES * 4 // 3 + 4:
        raise InvalidInput("fichier torrent invalide ou trop volumineux")
    try:
        content = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as err:
        raise InvalidInput("fichier torrent invalide") from err
    if not content.startswith(b"d") or b"4:infod" not in content:
        raise InvalidInput("ce fichier n'est pas un torrent")
    return value


def referer(value):
    """Site d'origine, ou "" s'il n'est pas connu.

    Jamais l'adresse complète : l'en-tête part aussi vers les autres serveurs
    du flux, et une page peut contenir un jeton d'accès.
    """
    if not value:
        return ""
    parts = urlsplit(url(value, SITE_SCHEMES))
    return f"{parts.scheme}://{parts.netloc.rpartition('@')[2]}/"


def user_agent(value):
    if not value:
        return ""
    if (not isinstance(value, str) or len(value) > MAX_AGENT_LENGTH
            or not _AGENT.fullmatch(value)):
        raise InvalidInput("navigateur invalide")
    return value


def streams(value):
    """Flux repérés par le navigateur : [(adresse, page d'origine)]."""
    if not value:
        return []
    if not isinstance(value, list) or len(value) > MAX_STREAMS:
        raise InvalidInput("flux invalides")
    if not all(isinstance(item, dict) for item in value):
        raise InvalidInput("flux invalides")
    return [(url(item.get("url"), SITE_SCHEMES), referer(item.get("referer")))
            for item in value]


def title(value):
    """Titre de page rendu utilisable comme nom de fichier."""
    if not isinstance(value, str):
        return ""
    text = " ".join(_UNSAFE_TITLE.sub(" ", value).split()).lstrip(".- ")
    return text.encode("utf-8")[:MAX_TITLE_BYTES].decode(
        "utf-8", "ignore").strip()


def file_name(value, max_length=MAX_NAME_LENGTH, label="nom de fichier"):
    """Un simple nom : ni dossier, ni fichier caché."""
    if (not isinstance(value, str) or not value.strip()
            or len(value) > max_length or value.startswith(".")
            or _FORBIDDEN.search(value)):
        raise InvalidInput(f"{label} invalide")
    return value


def category_name(value):
    return file_name(value, MAX_CATEGORY_LENGTH, "nom de catégorie")


def integer(value, label, minimum, maximum):
    try:
        number = int(value)
    except (TypeError, ValueError) as err:
        raise InvalidInput(f"{label} : nombre requis") from err
    if isinstance(value, bool) or not minimum <= number <= maximum:
        raise InvalidInput(f"{label} : entre {minimum} et {maximum}")
    return number


def limit(value):
    text = str(value)
    if not _LIMIT.fullmatch(text):
        raise InvalidInput("limite de vitesse invalide")
    return text


def file_indexes(value):
    """Numéros des fichiers choisis dans un torrent."""
    if not isinstance(value, list) or not 0 < len(value) <= MAX_TORRENT_FILES:
        raise InvalidInput("choisissez au moins un fichier")
    return sorted({integer(item, "fichier", 1, MAX_TORRENT_FILES)
                   for item in value})


def schedule(value):
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError) as err:
        raise InvalidInput("date de démarrage invalide") from err
    if moment.tzinfo is not None:
        moment = moment.astimezone().replace(tzinfo=None)
    return moment.isoformat()


def gid(value):
    if not _GID.fullmatch(value):
        raise InvalidInput("identifiant invalide")
    return value


def is_video_id(value):
    return bool(_VIDEO_ID.fullmatch(value))


def any_id(value):
    """Identifiant d'un téléchargement, vidéo ou fichier."""
    text = str(value or "")
    return text if is_video_id(text) else gid(text)


def boolean(value):
    if not isinstance(value, bool):
        raise InvalidInput("vrai ou faux attendu")
    return value


def choice(value, choices, label):
    if value not in choices:
        raise InvalidInput(f"{label} : valeur inconnue")
    return value


def challenge(value):
    if not _CHALLENGE.fullmatch(value):
        raise InvalidInput("défi invalide")
    return value


def global_option(key, value):
    if key not in GLOBAL_OPTIONS:
        raise InvalidInput("réglage non modifiable")
    return key, limit(value)


def _allowed_roots():
    extra = os.environ.get("DOWNLOAD_ROOTS", "").split(os.pathsep)
    return [os.path.expanduser("~"), *_shared_roots(), *filter(None, extra)]


def _shared_roots():
    if not system.WINDOWS:
        return SHARED_ROOTS
    main_drive = os.environ.get("SystemDrive", "C:").upper()
    return [f"{letter}:\\" for letter in string.ascii_uppercase
            if f"{letter}:" != main_drive]


def _is_private(part):
    """Dossier caché, ou réservé aux programmes sous Windows."""
    return part.startswith(".") or (
        system.WINDOWS
        and part.rstrip(". ").lower() == PRIVATE_WINDOWS_FOLDER)


def _is_inside(path, root):
    """Windows ne distingue pas les majuscules dans les noms."""
    return os.path.normcase(path).startswith(
        os.path.normcase(root.rstrip(os.sep) + os.sep))


def folder(value, download_dir):
    """Dossier de catégorie, liens symboliques résolus.

    Accepté : dans le dossier de téléchargement, ou dans un sous-dossier non
    caché du dossier personnel ou d'un disque externe. Le dossier personnel
    lui-même est refusé : un fichier .profile y serait exécuté.
    """
    if not isinstance(value, str) or "\x00" in value:
        raise InvalidInput("dossier invalide")
    path = os.path.realpath(os.path.expanduser(value))
    base = os.path.realpath(download_dir)
    if path == base or _is_inside(path, base):
        return path
    for root in _allowed_roots():
        real_root = os.path.realpath(root)
        if not _is_inside(path, real_root):
            continue
        parts = os.path.relpath(path, real_root).split(os.sep)
        if not any(_is_private(part) for part in parts):
            return path
    raise InvalidInput("dossier non autorisé")


def download_options(data):
    """Traduit la requête en options aria2, sans laisser passer les autres."""
    options = {}
    if data.get("referer"):
        options["referer"] = referer(data["referer"])
    if data.get("user_agent"):
        options["user-agent"] = user_agent(data["user_agent"])
    if data.get("out"):
        options["out"] = file_name(data["out"])
    for key, option in (("max_connections", "max-connection-per-server"),
                        ("split", "split")):
        if data.get(key):
            options[option] = str(integer(data[key], key, 1, MAX_CONNECTIONS))
    if data.get("max_tries"):
        options["max-tries"] = str(
            integer(data["max_tries"], "max_tries", 1, MAX_TRIES))
    if data.get("min_split_size"):
        options["min-split-size"] = limit(data["min_split_size"])
    if data.get("continue") is not None:
        options["continue"] = "true" if data["continue"] else "false"
    if data.get("bandwidth_limit"):
        speed = limit(data["bandwidth_limit"])
        if speed != "0":
            options["max-download-limit"] = speed
    return options
