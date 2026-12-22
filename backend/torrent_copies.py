"""Copies .torrent écrites par aria2, effacées une fois inutiles.

aria2 en a besoin pour reprendre après une fermeture. Seules les copies créées
par l'application sont suivies : un fichier déjà présent n'est jamais touché.
"""
import base64
import hashlib
import os
import re
import threading

import state

_COPY = re.compile(r"[0-9a-f]{40}\.torrent")
_GID = re.compile(r"[0-9a-f]{16}")
FINISHED = ("complete", "removed")


def copy_path(content, folder):
    """Nom choisi par aria2 : l'empreinte du fichier reçu."""
    digest = hashlib.sha1(base64.b64decode(content)).hexdigest()
    return os.path.join(folder, f"{digest}.torrent")


class TorrentCopies:
    def __init__(self):
        self._lock = threading.Lock()
        self._path = None
        self._copies = {}

    def restore(self, path):
        saved = state.read(path)
        entries = saved.items() if isinstance(saved, dict) else ()
        with self._lock:
            self._path = path
            self._copies = {
                gid: copy for gid, copy in entries
                if _GID.fullmatch(gid) and isinstance(copy, str)
                and os.path.isabs(copy)
                and _COPY.fullmatch(os.path.basename(copy))}

    def add(self, gid, path):
        with self._lock:
            self._save({**self._copies, gid: path})

    def followed(self):
        """À relever avant d'interroger aria2 : voir « clean »."""
        with self._lock:
            return frozenset(self._copies)

    def clean(self, followed, items):
        """« items » : tous les téléchargements connus d'aria2.

        Un torrent ajouté pendant la question manque dans la réponse : il
        n'est pas dans « followed », donc sa copie est gardée.
        """
        with self._lock:
            if not self._copies:
                return
            needed = {item["gid"] for item in items
                      if item["status"] not in FINISHED}
            done = {gid: path for gid, path in self._copies.items()
                    if gid in followed and gid not in needed}
            if not done:
                return
            for path in done.values():
                self._remove(path)
            self._save({gid: path for gid, path in self._copies.items()
                        if gid not in done})

    def _save(self, copies):
        self._copies = copies
        if self._path:
            state.write(self._path, copies)

    @staticmethod
    def _remove(path):
        try:
            os.remove(path)
        except FileNotFoundError:
            return  # Déjà effacé par l'utilisateur.
        except OSError as err:
            print(f"[torrents] copie non effacée : {err}")
