"""Appel de l'antivirus libre ClamAV, sur cette machine seulement."""
import os
import re
import shutil
import subprocess
from datetime import datetime

import system

CLEAN, THREAT, INCOMPLETE, FAILED = "clean", "threat", "incomplete", "failed"
MAX_FILE_BYTES = 2000 * 1024 * 1024  # ClamAV n'accepte pas 2 Go ou plus.
MAX_SCAN_MS = 10 * 60 * 1000  # Par fichier.
VERSION_TIMEOUT_S = 30
OUTDATED_DAYS = 7
LIMIT_PREFIX = "Heuristics.Limits.Exceeded"
_FOUND = re.compile(r": ([\w.:/+()-]{1,200}) FOUND$")
_OPTIONS = ("--no-summary", "--stdout", "--alert-exceeds-max=yes",
            f"--max-filesize={MAX_FILE_BYTES}",
            f"--max-scansize={MAX_FILE_BYTES}",
            f"--max-scantime={MAX_SCAN_MS}")


def program():
    return shutil.which("clamscan")


def _environment():
    return {**os.environ, "LC_ALL": "C"}


def database_date():
    """Date de la base de virus, ou None si elle est absente."""
    try:
        done = subprocess.run([program(), "--version"], capture_output=True,
                              text=True, check=True, env=_environment(),
                              timeout=VERSION_TIMEOUT_S, **system.NO_WINDOW)
        # « ClamAV 1.4.3/27980/Thu Apr 23 09:24:41 2026 »
        text = done.stdout.strip().split("/", 2)[2]
        return datetime.strptime(text, "%a %b %d %H:%M:%S %Y")
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        return None


def is_outdated(date):
    return (datetime.now() - date).days > OUTDATED_DAYS


def start(paths):
    """Lance une analyse, avec une priorité basse."""
    nice = shutil.which("nice")
    return subprocess.Popen(
        [*([nice, "-n", "15"] if nice else []), program(), *_OPTIONS,
         *map(os.path.abspath, paths)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace",
        env=_environment(), **system.NO_WINDOW)


def unreadable(path):
    """Cause qui empêche l'analyse d'un fichier : (état, détail), ou None."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return FAILED, "fichier introuvable"
    if size > MAX_FILE_BYTES:
        return INCOMPLETE, "fichier trop gros pour ClamAV (plus de 2 Go)"
    return None


def verdict(code, output):
    """Résultat d'un seul fichier. Le code de sortie fait foi, pas le texte."""
    if code == 0:
        return CLEAN, ""
    if code != 1:
        return FAILED, "ClamAV n'a pas pu lire ce fichier"
    lines = output.strip().splitlines()
    match = _FOUND.search(lines[-1]) if lines else None
    name = match.group(1) if match else "menace sans nom"
    if name.startswith(LIMIT_PREFIX):
        return INCOMPLETE, "fichier trop gros ou trop complexe pour ClamAV"
    return THREAT, name
