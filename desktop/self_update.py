"""Mise à jour depuis l'application : téléchargement, contrôle, installation."""
import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request

import windows
from backend_process import data_dir

FOLDER_NAME = "mise-a-jour"
INSTALLED_DIR = "/usr/lib/videodownloader"
LAUNCHER = "/usr/local/bin/videodownloader"
APT = "/usr/bin/apt-get"
INSTALL_TIMEOUT_S = 900
NETWORK_TIMEOUT_S = 30
BLOCK_BYTES = 256 * 1024
MAX_BYTES = 300 * 1024 * 1024
# pkexec : 126 si la demande est fermée, 127 si le mot de passe est refusé.
REFUSED_CODES = (126, 127)
# « /MISEAJOUR » est lu par videodownloader.iss : attendre la fermeture de
# l'application, puis la rouvrir.
WINDOWS_OPTIONS = ("/SILENT", "/NORESTART", "/MISEAJOUR")


class UpdateFailed(Exception):
    """Message destiné à l'utilisateur."""


class Cancelled(Exception):
    """Téléchargement arrêté par l'utilisateur."""


def supported():
    """Vrai si cette copie peut se remplacer elle-même."""
    if windows.ACTIVE:
        return windows.installed()
    here = os.path.dirname(os.path.realpath(__file__))
    return (here.startswith(INSTALLED_DIR + os.sep)
            and shutil.which("pkexec") is not None and os.path.exists(APT))


def _folder():
    path = os.path.join(data_dir(), FOLDER_NAME)
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def clean():
    """Efface les installateurs déjà utilisés."""
    folder = _folder()
    for name in os.listdir(folder):
        try:
            os.remove(os.path.join(folder, name))
        except OSError as err:  # Windows : installateur pas encore refermé.
            print(f"[desktop] {err}", file=sys.stderr)


def download(file, progress, cancelled=lambda: False):
    """Télécharge puis contrôle l'empreinte. Renvoie le chemin du fichier."""
    if file["size"] > MAX_BYTES:
        raise UpdateFailed("fichier de mise à jour trop volumineux")
    clean()
    path = os.path.join(_folder(), os.path.basename(file["name"]))
    request = urllib.request.Request(
        file["url"], headers={"User-Agent": "videodownloader"})
    digest, received = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(request, timeout=NETWORK_TIMEOUT_S) as resp, \
                open(path, "wb") as target:
            while block := resp.read(BLOCK_BYTES):
                if cancelled():
                    raise Cancelled
                received += len(block)
                if received > file["size"]:
                    break
                digest.update(block)
                target.write(block)
                progress(received * 100 // file["size"])
    except OSError as err:
        clean()
        raise UpdateFailed(f"Téléchargement impossible : {err}") from err
    except Cancelled:
        clean()
        raise
    if received != file["size"] or digest.hexdigest() != file["sha256"]:
        clean()
        raise UpdateFailed("Le fichier reçu ne correspond pas à celui publié. "
                           "Rien n'a été installé.")
    return path


def install(path):
    """Linux : installe le paquet ; le système demande le mot de passe.

    Windows : rien à faire ici, l'installateur part après la fermeture.
    """
    if windows.ACTIVE:
        return
    try:
        done = subprocess.run(
            ["pkexec", APT, "install", "-y", "--no-remove", path],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            errors="replace", timeout=INSTALL_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise UpdateFailed(f"Installation impossible : {err}") from err
    finally:
        clean()
    if done.returncode in REFUSED_CODES:
        raise UpdateFailed("Installation annulée : le mot de passe n'a pas "
                           "été donné. Rien n'a changé.")
    if done.returncode:
        print(f"[desktop] {done.stdout}\n{done.stderr}", file=sys.stderr)
        lines = done.stderr.strip().splitlines() or ["erreur inconnue"]
        raise UpdateFailed(f"Installation refusée par le système : {lines[-1]}")


def reopen(path):
    """Dernière action, une fois l'application et son serveur arrêtés."""
    if windows.ACTIVE:
        start_installer(path)
        return
    os.execv(LAUNCHER, [LAUNCHER])


def start_installer(path):
    # PyInstaller : la nouvelle version ne doit rien hériter de l'ancienne.
    subprocess.Popen([path, *WINDOWS_OPTIONS], cwd=os.path.dirname(path),
                     env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
