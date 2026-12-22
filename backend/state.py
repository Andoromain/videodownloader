"""Liste des téléchargements gardée d'une ouverture à l'autre.

Les adresses peuvent contenir un jeton d'accès : le dossier est privé.
"""
import json
import os

import engine

FOLDER_NAME = "liste"


def folder():
    path = os.path.join(engine.data_dir(), FOLDER_NAME)
    os.makedirs(path, mode=0o700, exist_ok=True)
    os.chmod(path, 0o700)
    return path


def videos_path(port):
    """Un fichier par port : deux serveurs ne partagent pas leur liste."""
    return os.path.join(folder(), f"videos-{port}.json")


def torrents_path(port):
    return os.path.join(folder(), f"torrents-{port}.json")


def antivirus_path(port):
    return os.path.join(folder(), f"antivirus-{port}.json")


def aria2_path(port):
    return os.path.join(folder(), f"aria2-{port}.txt")


def read(path):
    """Contenu JSON, ou None s'il est absent ou illisible."""
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as err:
        print(f"[state] liste illisible, mise de côté : {err}")
        set_aside(path)
        return None


def write(path, content):
    """Remplace le fichier d'un coup : jamais de liste à moitié écrite."""
    temporary = f"{path}.tmp"
    try:
        handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                         0o600)
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(content, file, ensure_ascii=False)
        os.replace(temporary, path)
    except OSError as err:
        print(f"[state] liste non enregistrée : {err}")


def set_aside(path):
    """Garde un fichier abîmé sous un autre nom, sans bloquer le démarrage."""
    try:
        os.replace(path, f"{path}.abime")
    except OSError as err:
        print(f"[state] {err}")
