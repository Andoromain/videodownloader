"""Démarrage avec la session, réglé dans le dossier autostart standard."""
import os
import re
import time

import windows

HIDDEN_OPTION = "--hidden"
FILE_NAME = "videodownloader.desktop"
INSTALLED_DIR = "/usr/lib/videodownloader"
LAUNCHER = "/usr/local/bin/videodownloader"
PYTHON = "/usr/bin/python3"
ROUTES = ("/proc/net/route", "/proc/net/ipv6_route")
NETWORK_TIMEOUT_S = 60
NETWORK_POLL_S = 1
CONTENT = """[Desktop Entry]
Type=Application
Name=VideoDownloader
Comment=Démarre en arrière-plan avec la session
TryExec={program}
Exec={command}
Icon=videodownloader
Terminal=false
X-GNOME-Autostart-enabled=true
"""


def path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "autostart", FILE_NAME)


def _quote(text):
    """Règles de la norme Desktop Entry pour la ligne Exec."""
    escaped = re.sub(r'(["`$\\])', r"\\\1", text).replace("\\", "\\\\")
    return f'"{escaped}"'.replace("%", "%%")


def _command():
    app = os.path.join(os.path.dirname(os.path.realpath(__file__)), "app.py")
    if app.startswith(INSTALLED_DIR + os.sep):
        return [LAUNCHER]
    return [PYTHON, app]


def is_enabled():
    """Faux aussi si l'utilisateur l'a coupé dans les réglages du bureau."""
    if windows.ACTIVE:
        return windows.autostart_enabled()
    try:
        with open(path(), encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return False
    return not re.search(
        r"^(Hidden=true|X-GNOME-Autostart-enabled=false)\s*$", text, re.M)


def set_enabled(enabled):
    """Lève OSError si le réglage ne peut pas être enregistré."""
    if windows.ACTIVE:
        windows.set_autostart(enabled, HIDDEN_OPTION)
        return
    if not enabled:
        if os.path.lexists(path()):
            os.remove(path())
        return
    command = _command()
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    with open(path(), "w", encoding="utf-8") as handle:
        handle.write(CONTENT.format(
            program=command[0],
            command=" ".join([*map(_quote, command), HIDDEN_OPTION])))


def _has_route():
    """Une ligne de route sortante, hors interface locale."""
    if windows.ACTIVE:
        return windows.has_route()
    for name in ROUTES:
        try:
            with open(name, encoding="ascii") as handle:
                fields = [line.split() for line in handle]
        except OSError:
            continue
        if name.endswith("ipv6_route"):
            if any(f[0] == "0" * 32 and f[1] == "00" and f[-1] != "lo"
                   for f in fields):
                return True
        elif any(f[1] == "00000000" for f in fields[1:]):
            return True
    return False


def wait_for_network():
    """À l'ouverture de session, le Wi-Fi arrive souvent après l'application.

    Sans cette attente, les téléchargements repris échoueraient aussitôt.
    """
    deadline = time.monotonic() + NETWORK_TIMEOUT_S
    while not _has_route() and time.monotonic() < deadline:
        time.sleep(NETWORK_POLL_S)
