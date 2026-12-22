"""Point d'entrée de VideoDownloader.exe : fenêtre, serveur ou nettoyage."""
import os
import sys

import engine
import windows

SERVER_OPTION = "--server"
UNREGISTER_OPTION = "--unregister"


def open_log(name):
    """Sans console, Windows ne donne aucune sortie : on écrit un journal."""
    folder = os.path.join(engine.data_dir(), "journal")
    os.makedirs(folder, exist_ok=True)
    try:
        return open(os.path.join(folder, name), "w", encoding="utf-8",
                    errors="replace", buffering=1)
    except OSError:  # Déjà ouvert par une autre instance.
        return open(os.devnull, "w", encoding="utf-8")


def main():
    option = sys.argv[1] if len(sys.argv) > 1 else ""
    if option == UNREGISTER_OPTION:
        windows.unregister()
        return 0
    server = option == SERVER_OPTION
    sys.stdout = sys.stderr = open_log(
        "serveur.log" if server else "application.log")
    if server:
        windows.hold_mutex()
        import main as backend
        backend.main()
        return 0
    windows.announce()
    import app
    return app.main()


if __name__ == "__main__":
    sys.exit(main())
