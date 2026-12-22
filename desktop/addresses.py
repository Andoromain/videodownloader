"""Adresses reçues du bureau : clic sur un lien magnet ou un .torrent."""
import json
import os
import shutil
import subprocess
from urllib.parse import urlsplit
from urllib.request import url2pathname

import api
import windows

MAX_MESSAGE_BYTES = 256 * 1024
MAX_ADDRESSES = 50
DESKTOP_FILE = "videodownloader.desktop"
TORRENT_TYPES = ("x-scheme-handler/magnet", "application/x-bittorrent")
COMMAND_TIMEOUT_S = 10
DEFAULT_MESSAGE = (
    "Windows ouvre ses réglages. Choisissez VideoDownloader pour « magnet » "
    "et pour « .torrent »." if windows.ACTIVE else
    "Les liens magnet et les fichiers torrent s'ouvriront avec "
    "VideoDownloader.")


def clean(values):
    """Ne garde que les liens magnet et les chemins de fichiers .torrent."""
    result = []
    for value in values[:MAX_ADDRESSES]:
        if not isinstance(value, str) or not value.isprintable():
            continue
        if value.lower().startswith("file://"):
            value = url2pathname(urlsplit(value).path)
        elif not value.lower().startswith("magnet:"):
            value = os.path.abspath(value)
        if value.lower().startswith("magnet:") or api.is_torrent_file(value):
            result.append(value)
    return result


def encode(values):
    return json.dumps(values).encode("utf-8")


def decode(message):
    """Message d'une seconde ouverture ; vide pour un simple clic."""
    if not message or len(message) > MAX_MESSAGE_BYTES:
        return []
    try:
        values = json.loads(message)
    except ValueError:
        return []
    return clean(values) if isinstance(values, list) else []


def can_be_default():
    """Vrai si l'application est installée avec son entrée de menu."""
    if windows.ACTIVE:
        return windows.installed()
    return bool(shutil.which("xdg-mime")) and os.path.exists(
        os.path.join("/usr/share/applications", DESKTOP_FILE))


def set_default():
    """Lève OSError ou SubprocessError en cas d'échec."""
    if windows.ACTIVE:
        windows.register_links()
        return
    subprocess.run(["xdg-mime", "default", DESKTOP_FILE, *TORRENT_TYPES],
                   check=True, timeout=COMMAND_TIMEOUT_S, capture_output=True)
