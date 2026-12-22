"""Secrets locaux et contrôle de l'origine des requêtes."""
import hmac
import os
import secrets
import sys

TOKEN_FILE = "api-token"
ARIA2_SECRET_FILE = "aria2-secret"
ARIA2_CONF_FILE = "aria2.conf"
LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]")
EXTENSION_SCHEMES = ("chrome-extension://", "moz-extension://")
MIN_SECRET_LENGTH = 32


def config_dir():
    override = os.environ.get("VIDEODOWNLOADER_CONFIG_DIR")
    if override:
        return override
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser(
            "~/.config")
    return os.path.join(base, "videodownloader")


def _write_private(path, content):
    """Écrit un fichier lisible par l'utilisateur seul, sans état partiel."""
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    temporary = f"{path}.{os.getpid()}.tmp"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                         0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(content)
    os.replace(temporary, path)


def _load_or_create(name):
    path = os.path.join(config_dir(), name)
    try:
        with open(path, encoding="utf-8") as handle:
            value = handle.read().strip()
    except FileNotFoundError:
        value = ""
    if len(value) >= MIN_SECRET_LENGTH:
        return value
    value = secrets.token_urlsafe(32)
    _write_private(path, value + "\n")
    return value


def api_token():
    return _load_or_create(TOKEN_FILE)


def aria2_secret():
    return os.environ.get("ARIA2_SECRET") or _load_or_create(ARIA2_SECRET_FILE)


def write_aria2_conf(secret):
    """Le secret passe par un fichier : la ligne de commande est publique."""
    if "\n" in secret:
        raise ValueError("ARIA2_SECRET ne doit pas contenir de saut de ligne")
    path = os.path.join(config_dir(), ARIA2_CONF_FILE)
    _write_private(path, f"rpc-secret={secret}\n")
    return path


def allowed_hosts(port):
    extra = os.environ.get("BACKEND_ALLOWED_HOSTS", "").split(",")
    names = [*LOCAL_HOSTS, *(name.strip().lower() for name in extra)]
    return frozenset(f"{name}:{port}" for name in names if name)


def host_allowed(host, hosts):
    """Bloque le DNS rebinding : un site ne peut pas falsifier Host."""
    return (host or "").lower() in hosts


def origin_allowed(origin, hosts):
    """Sans Origin : client local. Sinon : notre page ou une extension."""
    if origin is None:
        return True
    if origin.startswith(EXTENSION_SCHEMES):
        return True
    return origin.lower() in {f"http://{host}" for host in hosts}


def token_valid(header, token):
    expected = f"Bearer {token}".encode("utf-8")
    return hmac.compare_digest((header or "").encode("utf-8"), expected)
