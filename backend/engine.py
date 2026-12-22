"""Moteur vidéo yt-dlp : installé dans le dossier de l'utilisateur.

Les sites changent souvent : la version des dépôts Linux est vite dépassée.
On prend donc la version officielle, seulement à la demande de l'utilisateur.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.request

LATEST_URL = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
DOWNLOAD_URL = "https://github.com/yt-dlp/yt-dlp/releases/download"
ENGINE_NAME = "yt-dlp"
SUMS_NAME = "SHA2-256SUMS"
MAX_ENGINE_BYTES = 30 * 1024 * 1024
MAX_TEXT_BYTES = 2 * 1024 * 1024
NETWORK_TIMEOUT_S = 60
VERSION_TIMEOUT_S = 30

_install_lock = threading.Lock()


class EngineError(Exception):
    """Message destiné à l'utilisateur."""


def data_dir():
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser(
            "~/.local/share")
    return os.path.join(base, "videodownloader")


def engine_path():
    return os.path.join(data_dir(), ENGINE_NAME)


def _python():
    # Dans l'exécutable PyInstaller, sys.executable n'est pas Python.
    if getattr(sys, "frozen", False):
        return shutil.which("python3") or shutil.which("python")
    return sys.executable


def command(path=None):
    """Début de la ligne de commande, sans réglage ni greffon extérieur."""
    python = _python()
    path = path or engine_path()
    if not python:
        raise EngineError("Python est nécessaire pour les vidéos de sites")
    if not os.path.isfile(path):
        raise EngineError("Moteur vidéo absent. Dans l'application, ouvrez "
                          "Outils, puis Moteur vidéo…")
    return [python, "-I", path, "--ignore-config", "--no-plugin-dirs"]


def version(path=None):
    """Version installée, ou None."""
    try:
        done = subprocess.run([*command(path), "--version"], check=True,
                              capture_output=True, text=True,
                              timeout=VERSION_TIMEOUT_S)
    except (EngineError, OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip()


def status():
    return {"version": version(), "ffmpeg": bool(shutil.which("ffmpeg"))}


def _fetch(url, limit):
    request = urllib.request.Request(
        url, headers={"User-Agent": "videodownloader"})
    with urllib.request.urlopen(request, timeout=NETWORK_TIMEOUT_S) as resp:
        content = resp.read(limit + 1)
    if len(content) > limit:
        raise EngineError("fichier du moteur trop volumineux")
    return content


def expected_digest(sums, name=ENGINE_NAME):
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            return parts[0].lower()
    raise EngineError("empreinte du moteur introuvable")


def install():
    """Installe ou met à jour le moteur, après contrôle de son empreinte."""
    if not _install_lock.acquire(blocking=False):
        raise EngineError("installation déjà en cours")
    try:
        tag = json.loads(_fetch(LATEST_URL, MAX_TEXT_BYTES))["tag_name"]
        base = f"{DOWNLOAD_URL}/{tag}"
        sums = _fetch(f"{base}/{SUMS_NAME}", MAX_TEXT_BYTES).decode("utf-8")
        content = _fetch(f"{base}/{ENGINE_NAME}", MAX_ENGINE_BYTES)
        if hashlib.sha256(content).hexdigest() != expected_digest(sums):
            raise EngineError("empreinte du moteur incorrecte : rien n'a été "
                              "installé")
        _replace(content)
    except (OSError, ValueError, KeyError) as err:
        raise EngineError(f"installation du moteur impossible : {err}") from err
    finally:
        _install_lock.release()
    return status()


def _replace(content):
    os.makedirs(data_dir(), mode=0o700, exist_ok=True)
    temporary = f"{engine_path()}.{os.getpid()}.tmp"
    try:
        with open(temporary, "wb") as handle:
            handle.write(content)
        if version(temporary) is None:
            raise EngineError("le nouveau moteur ne démarre pas : l'ancien "
                              "est conservé")
        os.replace(temporary, engine_path())
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
