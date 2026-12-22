"""Installe l'extension dans les navigateurs, dans la limite qu'ils permettent.

Chrome lit les extensions déclarées dans un dossier système : le paquet .deb
lance ce fichier en root. Firefox n'accepte qu'un fichier signé par Mozilla,
que l'application lui fait ouvrir.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

import crx

APP_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
SOURCE_DIR = os.path.join(APP_DIR, "extension")
SIGNED_XPI = os.path.join(APP_DIR, "extension-signed", "videodownloader.xpi")
STATE_DIR = "/var/lib/videodownloader"
KEY_NAME = "extension-key.pem"
CRX_NAME = "extension.crx"
DECLARATION_DIRS = ("/usr/share/google-chrome/extensions",
                    "/usr/share/chromium/extensions")
CHROME_COMMANDS = ("google-chrome", "google-chrome-stable")


def _under(root, path):
    return os.path.join(root, path.lstrip("/"))


def _make_dir(path):
    if not os.path.isdir(path):
        os.makedirs(path)
        os.chmod(path, 0o755)


def _write(path, content, mode):
    """Remplace le fichier d'un coup : le navigateur peut le lire à tout moment."""
    temporary = f"{path}.{os.getpid()}.tmp"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(content)
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def _declarations(root=""):
    """Nos déclarations, reconnues au fichier qu'elles désignent."""
    ours = os.path.join(STATE_DIR, CRX_NAME)
    for folder in (_under(root, name) if root else name
                   for name in DECLARATION_DIRS):
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            try:
                with open(path, encoding="utf-8") as handle:
                    content = json.load(handle)
            except (OSError, ValueError):
                continue  # Déclaration d'un autre logiciel.
            if isinstance(content, dict) and content.get("external_crx") == ours:
                yield path


def declare(root="/", source=SOURCE_DIR):
    """Signe l'extension et la déclare. Renvoie son identifiant."""
    state = _under(root, STATE_DIR)
    _make_dir(state)
    key = os.path.join(state, KEY_NAME)
    if not os.path.exists(key):
        _write(key, crx.new_private_key().encode("ascii"), 0o600)
    identifier, content = crx.build(source, key)
    _write(os.path.join(state, CRX_NAME), content, 0o644)
    with open(os.path.join(source, "manifest.json"), encoding="utf-8") as file:
        version = json.load(file)["version"]
    declaration = json.dumps({
        "external_crx": os.path.join(STATE_DIR, CRX_NAME),
        "external_version": version}).encode("utf-8")
    withdraw(root, keep=f"{identifier}.json")
    for name in DECLARATION_DIRS:
        folder = _under(root, name)
        _make_dir(folder)
        _write(os.path.join(folder, f"{identifier}.json"), declaration, 0o644)
    return identifier


def withdraw(root="/", keep=None):
    """Retire nos déclarations : le navigateur désinstalle alors l'extension."""
    for path in list(_declarations(root)):
        if os.path.basename(path) != keep:
            os.remove(path)


def chrome_found():
    return any(shutil.which(name) for name in CHROME_COMMANDS)


def chrome_declared():
    folder = DECLARATION_DIRS[0]
    return any(os.path.dirname(path) == folder for path in _declarations())


def firefox_found():
    return shutil.which("firefox") is not None


def firefox_ready():
    return os.path.isfile(SIGNED_XPI)


def open_in_firefox():
    """Firefox demande lui-même la confirmation à l'utilisateur."""
    subprocess.Popen(["firefox", SIGNED_XPI], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("declare", "withdraw"))
    parser.add_argument("--root", default="/")
    options = parser.parse_args()
    try:
        if options.action == "declare":
            print(declare(options.root))
        else:
            withdraw(options.root)
    except (OSError, ValueError, KeyError, crx.CrxError) as err:
        sys.exit(f"Extension du navigateur : {err}")


if __name__ == "__main__":
    main()
