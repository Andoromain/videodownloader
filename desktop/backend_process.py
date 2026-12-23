"""Démarrage, surveillance et arrêt du backend VideoDownloader."""
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.request
from functools import lru_cache

BACKEND_PORT = int(os.environ.get("BACKEND_PORT", "8090"))
BASE_URL = f"http://127.0.0.1:{BACKEND_PORT}"
BACKEND_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "backend")
BACKEND_MAIN = os.path.join(BACKEND_DIR, "main.py")
DOWNLOAD_DIR = os.path.abspath(os.path.expanduser(
    os.environ.get("DOWNLOAD_DIR", "~/downloads")))
SERVER_COMMAND = ([sys.executable, "--server"] if getattr(sys, "frozen", False)
                  else [sys.executable, BACKEND_MAIN])
READY_TIMEOUT_S = 30
STOP_TIMEOUT_S = 5
CLEAN_STOP_TIMEOUT_S = 20
POLL_INTERVAL_S = 0.2

# Sans proxy : le backend est toujours local.
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class BackendError(Exception):
    """Le backend n'a pas pu être démarré."""


class UntrustedServerError(OSError):
    """Le port est tenu par un programme qui ne connaît pas le code."""


@lru_cache(maxsize=1)
def _security():
    """Module du backend, situé hors du dossier de l'application."""
    if BACKEND_DIR not in sys.path:
        sys.path.append(BACKEND_DIR)
    import security
    return security


@lru_cache(maxsize=1)
def api_token():
    """Code partagé avec le backend, lu dans le même fichier privé."""
    return _security().api_token()


def data_dir():
    """Dossier privé de l'application, le même que celui du backend."""
    _security()  # Rend les modules du backend accessibles.
    import engine
    return engine.data_dir()


def verify_server(timeout=2):
    """Exige du serveur la preuve qu'il connaît le code, avant de l'envoyer."""
    challenge = secrets.token_urlsafe(32)
    url = f"{BASE_URL}/api/version?challenge={challenge}"
    with opener.open(url, timeout=timeout) as resp:
        info = json.load(resp)
    proof = info.get("proof") if isinstance(info, dict) else None
    if not _security().proof_valid(
            proof, challenge, api_token(), BACKEND_PORT):
        raise UntrustedServerError(
            f"le programme sur le port {BACKEND_PORT} n'est pas "
            "VideoDownloader, ou sa version est trop ancienne")


def auth_headers():
    return {"Authorization": f"Bearer {api_token()}"}


def get_json(path, timeout=2):
    verify_server(timeout)
    request = urllib.request.Request(BASE_URL + path, headers=auth_headers())
    with opener.open(request, timeout=timeout) as resp:
        return json.load(resp)


def is_ready():
    """Vrai seulement si c'est bien VideoDownloader qui répond sur le port."""
    try:
        verify_server()
    except (OSError, ValueError):
        return False
    return True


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
            SERVER_COMMAND,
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
        if sys.platform == "win32" and self._stop_cleanly(proc):
            return
        proc.terminate()
        try:
            proc.wait(STOP_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

    @staticmethod
    def _stop_cleanly(proc):
        """Windows tue sans prévenir : on demande d'abord au serveur."""
        try:
            verify_server()
            request = urllib.request.Request(
                f"{BASE_URL}/api/shutdown", data=b"{}", headers={
                    **auth_headers(), "Content-Type": "application/json"})
            with opener.open(request, timeout=STOP_TIMEOUT_S):
                pass
            proc.wait(CLEAN_STOP_TIMEOUT_S)
        except (OSError, ValueError, subprocess.TimeoutExpired) as err:
            print(f"[desktop] Arrêt propre impossible : {err}",
                  file=sys.stderr)
            return False
        return True
