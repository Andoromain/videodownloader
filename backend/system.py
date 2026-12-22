"""Différences entre Windows et les autres systèmes."""
import os
import subprocess
import sys

WINDOWS = sys.platform == "win32"
# Sans cette option, chaque programme lancé ouvrirait une fenêtre noire.
NO_WINDOW = {"creationflags": 0x08000000} if WINDOWS else {}
KILL_TIMEOUT_S = 10


def bundled(name):
    """Programme livré avec l'application Windows, ou None."""
    if not (WINDOWS and getattr(sys, "frozen", False)):
        return None
    path = os.path.join(os.path.dirname(sys.executable), f"{name}.exe")
    return path if os.path.isfile(path) else None


def kill_tree(process):
    """Windows : arrête aussi les programmes lancés par celui-ci."""
    if process.poll() is not None:
        return
    try:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                       capture_output=True, check=True,
                       timeout=KILL_TIMEOUT_S, **NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as err:
        print(f"[system] arrêt du groupe impossible : {err}")
        process.kill()
