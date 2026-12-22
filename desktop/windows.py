"""Intégration à Windows, dans le registre de l'utilisateur seulement."""
import ctypes
import os
import socket
import sys

try:
    import winreg
except ImportError:  # Linux et macOS.
    winreg = None

ACTIVE = sys.platform == "win32"
APP_ID = "Andoromain.VideoDownloader"
MUTEX_NAME = "VideoDownloaderOuvert"  # Repris dans videodownloader.iss.
VALUE_NAME = "VideoDownloader"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = (r"Software\Microsoft\Windows\CurrentVersion\Explorer"
                r"\StartupApproved\Run")
THEME_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
REGISTERED_KEY = r"Software\RegisteredApplications"
APP_KEY = r"Software\VideoDownloader"
CAPABILITIES_KEY = APP_KEY + r"\Capabilities"
LINK_CLASS = "VideoDownloader.Magnet"
FILE_CLASS = "VideoDownloader.Torrent"
CLASSES_KEY = "Software\\Classes\\"
SETTINGS_URL = "ms-settings:defaultapps?registeredAppUser=VideoDownloader"
PROBE_ADDRESS = ("192.0.2.1", 9)  # Adresse de documentation : rien n'est émis.

_kept = []  # Garde le verrou ouvert jusqu'à la fin du programme.


def installed():
    """Vrai dans l'application installée, faux depuis le code source."""
    return ACTIVE and bool(getattr(sys, "frozen", False))


def _command(argument):
    return f'"{sys.executable}" {argument}'


# ---- Registre ----
def _read(key, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            return winreg.QueryValueEx(handle, name)[0]
    except FileNotFoundError:
        return None


def _write(key, name, value):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as handle:
        winreg.SetValueEx(handle, name, 0, winreg.REG_SZ, value)


def _remove_value(key, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0,
                            winreg.KEY_SET_VALUE) as handle:
            winreg.DeleteValue(handle, name)
    except FileNotFoundError:
        return


def _remove_key(key):
    """Efface une clé qui nous appartient, avec tout son contenu."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            children = [winreg.EnumKey(handle, index)
                        for index in range(winreg.QueryInfoKey(handle)[0])]
    except FileNotFoundError:
        return
    for child in children:
        _remove_key(f"{key}\\{child}")
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)


# ---- Démarrage avec la session ----
def autostart_enabled():
    """Faux aussi si l'utilisateur l'a coupé dans le Gestionnaire des tâches."""
    if _read(RUN_KEY, VALUE_NAME) is None:
        return False
    approved = _read(APPROVED_KEY, VALUE_NAME)
    return not approved or approved[0] % 2 == 0


def set_autostart(enabled, option):
    _remove_value(APPROVED_KEY, VALUE_NAME)
    if enabled:
        _write(RUN_KEY, VALUE_NAME, _command(option))
    else:
        _remove_value(RUN_KEY, VALUE_NAME)


def has_route():
    """Vrai si une route sort de l'ordinateur. N'envoie aucun paquet."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(PROBE_ADDRESS)
        except OSError:
            return False
        return not probe.getsockname()[0].startswith(("127.", "0."))


# ---- Liens magnet et fichiers .torrent ----
def _register_class(name, label):
    key = CLASSES_KEY + name
    _write(key, "", label)
    _write(key + r"\DefaultIcon", "", f'"{sys.executable}",0')
    _write(key + r"\shell\open\command", "", _command('"%1"'))


def register_links():
    """Propose l'application à Windows, puis ouvre le choix de l'utilisateur.

    Windows réserve à l'utilisateur le choix du programme par défaut.
    """
    _register_class(LINK_CLASS, "Lien magnet")
    _write(CLASSES_KEY + LINK_CLASS, "URL Protocol", "")
    _register_class(FILE_CLASS, "Fichier torrent")
    _write(CAPABILITIES_KEY, "ApplicationName", VALUE_NAME)
    _write(CAPABILITIES_KEY, "ApplicationDescription",
           "Gestionnaire de téléchargements")
    _write(CAPABILITIES_KEY + r"\URLAssociations", "magnet", LINK_CLASS)
    _write(CAPABILITIES_KEY + r"\FileAssociations", ".torrent", FILE_CLASS)
    _write(REGISTERED_KEY, VALUE_NAME, CAPABILITIES_KEY)
    os.startfile(SETTINGS_URL)


def unregister():
    """Désinstallation : retire nos réglages, et seulement les nôtres."""
    for key in (RUN_KEY, APPROVED_KEY, REGISTERED_KEY):
        _remove_value(key, VALUE_NAME)
    for key in (CAPABILITIES_KEY, CLASSES_KEY + LINK_CLASS,
                CLASSES_KEY + FILE_CLASS):
        _remove_key(key)


# ---- Affichage et fenêtre ----
def prefers_dark():
    return _read(THEME_KEY, "AppsUseLightTheme") == 0


def announce():
    """Nom dans la barre des tâches, et verrou vu par l'installateur."""
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    hold_mutex()


def hold_mutex():
    create = ctypes.windll.kernel32.CreateMutexW
    create.restype = ctypes.c_void_p
    _kept.append(create(None, False, MUTEX_NAME))
