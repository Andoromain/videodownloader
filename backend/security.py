"""Secrets locaux et contrôle de l'origine des requêtes."""
import hashlib
import hmac
import os
import secrets
import sys

TOKEN_FILE = "api-token"
OBSOLETE_FILES = ("aria2-secret", "aria2.conf")
PROOF_PREFIX = "videodownloader-server:"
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


def server_proof(challenge, token, port):
    """Prouve que le serveur connaît le code, sans jamais le révéler.

    Le port empêche un imposteur de relayer la preuve d'un serveur qui
    écoute ailleurs.
    """
    message = f"{PROOF_PREFIX}{port}:{challenge}".encode("utf-8")
    return hmac.new(token.encode("utf-8"), message, hashlib.sha256).hexdigest()


def proof_valid(proof, challenge, token, port):
    return isinstance(proof, str) and hmac.compare_digest(
        proof.encode("utf-8"), server_proof(
            challenge, token, port).encode("utf-8"))


def write_aria2_conf(secret):
    """Le secret passe par un fichier : la ligne de commande est publique."""
    path = os.path.join(config_dir(), f"aria2-{os.getpid()}.conf")
    _write_private(path, f"rpc-secret={secret}\n")
    return path


def remove_old_secrets():
    """Supprime les secrets aria2 permanents de la version 0.7."""
    for name in OBSOLETE_FILES:
        try:
            os.remove(os.path.join(config_dir(), name))
        except FileNotFoundError:
            continue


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
