"""Essai réel de l'installateur, sur une machine Windows jetable.

Installe, ouvre la fenêtre, télécharge un fichier, ferme, puis désinstalle.
Usage : python scripts/windows/essai.py out/videodownloader-X-windows-setup.exe
"""
import functools
import hashlib
import http.server
import os
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "desktop"))
import api  # noqa: E402
import backend_process  # noqa: E402
import windows  # noqa: E402

APP_DIR = os.path.join(os.environ["LOCALAPPDATA"], "Programs",
                       "VideoDownloader")
PROGRAM = os.path.join(APP_DIR, "VideoDownloader.exe")
JOURNAL = os.path.join(os.environ["LOCALAPPDATA"], "videodownloader",
                       "journal")
SILENT = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
FILE_NAME = "essai é.bin"
FILE_BYTES = 3_000_000
SCREENSHOT = "out/fenetre.png"


def check(label, condition):
    print(("OK    " if condition else "ECHEC ") + label, flush=True)
    if not condition:
        raise SystemExit(1)


def wait(condition, seconds=40):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.5)
    return False


def running(name):
    listing = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}"],
                             capture_output=True, text=True, check=True)
    return name.lower() in listing.stdout.lower()


def serve(folder):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler,
                                directory=folder)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def screenshot():
    try:
        from PIL import ImageGrab
        ImageGrab.grab().save(SCREENSHOT)
    except (ImportError, OSError) as err:
        print(f"Pas de capture : {err}")


def download():
    with tempfile.TemporaryDirectory() as folder:
        source = os.path.join(folder, FILE_NAME)
        with open(source, "wb") as handle:
            handle.write(os.urandom(FILE_BYTES))
        address = f"{serve(folder)}/essai%20%C3%A9.bin"
        api.add_downloads(api.build_payloads(
            [address], "default", 0, 4, 4, True))
        target = os.path.join(backend_process.DOWNLOAD_DIR, "default",
                              FILE_NAME)
        done = wait(lambda: os.path.isfile(target)
                    and not os.path.exists(target + ".aria2")
                    and os.path.getsize(target) == FILE_BYTES)
        check("fichier téléchargé, nom accentué", done)
        check("contenu identique", digest(source) == digest(target))


def show_journal():
    for name in ("application.log", "serveur.log"):
        path = os.path.join(JOURNAL, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                print(f"--- {name}\n{handle.read()[-3000:]}")


def main():
    subprocess.run([sys.argv[1], *SILENT], check=True, timeout=180)
    check("application installée", os.path.isfile(PROGRAM))
    check("extension livrée", os.path.isfile(
        os.path.join(APP_DIR, "extension", "manifest.json")))
    subprocess.Popen([PROGRAM])
    try:
        check("serveur prêt", wait(backend_process.is_ready))
        check("aria2 livré et lancé", running("aria2c.exe"))
        time.sleep(3)
        screenshot()
        download()
        windows._write(windows.RUN_KEY, windows.VALUE_NAME, "essai")
        # Sans /F : même demande de fermeture qu'un clic sur la croix.
        subprocess.run(["taskkill", "/IM", "VideoDownloader.exe"], check=False)
        check("fermeture propre, sans programme restant", wait(
            lambda: not running("VideoDownloader.exe")
            and not running("aria2c.exe")))
    finally:
        show_journal()
    subprocess.run([os.path.join(APP_DIR, "unins000.exe"), *SILENT],
                   check=True, timeout=120)
    check("programme désinstallé", wait(lambda: not os.path.exists(PROGRAM)))
    check("démarrage automatique retiré",
          windows._read(windows.RUN_KEY, windows.VALUE_NAME) is None)


if __name__ == "__main__":
    main()
