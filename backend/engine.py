"""Moteur vidéo yt-dlp : installé dans le dossier de l'utilisateur.

Les sites changent souvent : la version des dépôts Linux est vite dépassée.
On prend donc la version officielle, seulement à la demande de l'utilisateur.
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import urllib.request

import system

LATEST_URL = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
DOWNLOAD_URL = "https://github.com/yt-dlp/yt-dlp/releases/download"
SUMS_NAME = "SHA2-256SUMS"
# Version complète : elle sait imiter un navigateur, ce que certains sites
# exigent, et n'a pas besoin de Python.
COMPLETE_ENGINES = {
    ("linux", "x86_64"): "yt-dlp_linux",
    ("linux", "aarch64"): "yt-dlp_linux_aarch64",
    ("darwin", "arm64"): "yt-dlp_macos", ("darwin", "x86_64"): "yt-dlp_macos",
    ("win32", "AMD64"): "yt-dlp.exe", ("win32", "ARM64"): "yt-dlp_arm64.exe",
}
SCRIPT_ENGINE = "yt-dlp"  # Version simple, celle de VideoDownloader 1.1.
MAX_ENGINE_BYTES = 120 * 1024 * 1024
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


def engine_name():
    """Fichier officiel adapté à cette machine."""
    return COMPLETE_ENGINES.get((sys.platform, platform.machine()),
                                SCRIPT_ENGINE)


def engine_path():
    """Moteur installé ; à défaut, celui de la version 1.1."""
    path = os.path.join(data_dir(), engine_name())
    old = os.path.join(data_dir(), SCRIPT_ENGINE)
    return old if not os.path.isfile(path) and os.path.isfile(old) else path


def _is_script(path):
    """La version simple est une archive Python précédée d'un « #! »."""
    with open(path, "rb") as handle:
        return handle.read(2) == b"#!"


def is_complete():
    path = engine_path()
    return os.path.isfile(path) and not _is_script(path)


def _python():
    # Dans l'exécutable PyInstaller, sys.executable n'est pas Python.
    if getattr(sys, "frozen", False):
        return shutil.which("python3") or shutil.which("python")
    return sys.executable


def command(path=None):
    """Début de la ligne de commande, sans réglage ni greffon extérieur."""
    path = path or engine_path()
    if not os.path.isfile(path):
        raise EngineError("Moteur vidéo absent. Dans l'application, ouvrez "
                          "Outils, puis Moteur vidéo…")
    options = ["--ignore-config", "--no-plugin-dirs"]
    if not _is_script(path):
        return [path, *options]
    python = _python()
    if not python:
        raise EngineError("Python est nécessaire pour les vidéos de sites")
    return [python, "-I", path, *options]


def version(path=None):
    """Version installée, ou None."""
    try:
        done = subprocess.run([*command(path), "--version"], check=True,
                              capture_output=True, text=True,
                              timeout=VERSION_TIMEOUT_S, **system.NO_WINDOW)
    except (EngineError, OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip()


def status():
    return {"version": version(), "complete": is_complete(),
            "ffmpeg": bool(shutil.which("ffmpeg"))}


def _fetch(url, limit):
    request = urllib.request.Request(
        url, headers={"User-Agent": "videodownloader"})
    with urllib.request.urlopen(request, timeout=NETWORK_TIMEOUT_S) as resp:
        content = resp.read(limit + 1)
    if len(content) > limit:
        raise EngineError("fichier du moteur trop volumineux")
    return content


def expected_digest(sums, name):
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
        name = engine_name()
        content = _fetch(f"{base}/{name}", MAX_ENGINE_BYTES)
        if hashlib.sha256(content).hexdigest() != expected_digest(sums, name):
            raise EngineError("empreinte du moteur incorrecte : rien n'a été "
                              "installé")
        _replace(content, name)
    except (OSError, ValueError, KeyError) as err:
        raise EngineError(f"installation du moteur impossible : {err}") from err
    finally:
        _install_lock.release()
    return status()


def _replace(content, name):
    folder = data_dir()
    os.makedirs(folder, mode=0o700, exist_ok=True)
    # Windows n'exécute que les noms en .exe.
    temporary = os.path.join(folder, f"nouveau-{os.getpid()}-{name}")
    try:
        with open(temporary, "wb") as handle:
            handle.write(content)
        os.chmod(temporary, 0o700)
        if version(temporary) is None:
            raise EngineError("le nouveau moteur ne démarre pas : l'ancien "
                              "est conservé")
        os.replace(temporary, os.path.join(folder, name))
        old = os.path.join(folder, SCRIPT_ENGINE)
        if name != SCRIPT_ENGINE and os.path.exists(old):
            os.remove(old)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
