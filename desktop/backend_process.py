"""Démarrage, surveillance et arrêt du backend VideoDownloader."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from functools import lru_cache

BACKEND_NAME = "VideoDownloader Backend"
BACKEND_PORT = int(os.environ.get("BACKEND_PORT", "8090"))
BASE_URL = f"http://127.0.0.1:{BACKEND_PORT}"
BACKEND_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "backend")
BACKEND_MAIN = os.path.join(BACKEND_DIR, "main.py")
DOWNLOAD_DIR = os.path.abspath(os.path.expanduser(
    os.environ.get("DOWNLOAD_DIR", "~/downloads")))
READY_TIMEOUT_S = 30
STOP_TIMEOUT_S = 5
POLL_INTERVAL_S = 0.2

# Sans proxy : le backend est toujours local.
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class BackendError(Exception):
    """Le backend n'a pas pu être démarré."""


@lru_cache(maxsize=1)
def api_token():
    """Code partagé avec le backend, lu dans le même fichier privé."""
    if BACKEND_DIR not in sys.path:
        sys.path.append(BACKEND_DIR)
    import security  # Module du backend, hors du dossier de l'application.
    return security.api_token()


def auth_headers():
    return {"Authorization": f"Bearer {api_token()}"}


def get_json(path, timeout=2):
    request = urllib.request.Request(BASE_URL + path, headers=auth_headers())
    with opener.open(request, timeout=timeout) as resp:
        return json.load(resp)


def is_ready():
    """Vrai seulement si c'est bien VideoDownloader qui répond sur le port."""
    try:
        return get_json("/api/version").get("name") == BACKEND_NAME
    except (OSError, ValueError, AttributeError):
        return False


def count_pending(downloads):
    """Nombre de téléchargements qu'un arrêt du backend interromprait."""
    return (len(downloads.get("active", []))
            + len(downloads.get("waiting", []))
            + int(downloads.get("scheduled", 0)))


def pending_downloads():
    """Nombre de téléchargements en cours, ou None si l'état est inconnu."""
    try:
        return count_pending(get_json("/api/downloads", timeout=3))
    except (OSError, ValueError, AttributeError, TypeError) as err:
        print(f"[desktop] État des téléchargements inconnu : {err}",
              file=sys.stderr)
        return None


class BackendProcess:
    """Backend lancé par la fenêtre, ou instance existante réutilisée."""

    def __init__(self):
        self._proc = None

    @property
    def owned(self):
        return self._proc is not None

    def ensure_started(self):
        """Bloque jusqu'à ce que le backend réponde. Lève BackendError sinon."""
        if is_ready():
            return
        self._proc = subprocess.Popen(
            [sys.executable, BACKEND_MAIN],
            env={**os.environ, "DOWNLOAD_DIR": DOWNLOAD_DIR})
        deadline = time.monotonic() + READY_TIMEOUT_S
        while time.monotonic() < deadline:
            if is_ready():
                return
            if self._proc.poll() is not None:
                self._proc = None
                raise BackendError(
                    f"Le serveur s'est arrêté au démarrage. Le port "
                    f"{BACKEND_PORT} est peut-être déjà utilisé.")
            time.sleep(POLL_INTERVAL_S)
        self.stop()
        raise BackendError(f"Le serveur ne répond pas sur {BASE_URL}.")

    def stop(self):
        """Arrête le backend seulement si cette fenêtre l'a lancé."""
        proc, self._proc = self._proc, None
        if proc is None:
            return
        proc.terminate()
        try:
            proc.wait(STOP_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
