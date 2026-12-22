"""Accès à l'API du backend et mise en forme des données (sans Qt)."""
import base64
import json
import os
import urllib.error
import urllib.request

from backend_process import BASE_URL, auth_headers, opener, verify_server

REQUEST_TIMEOUT_S = 15
GRAB_TIMEOUT_S = 1800
ENGINE_TIMEOUT_S = 240
MAX_CONNECTIONS = 16  # Maximum accepté par aria2 pour un même serveur.
URL_SCHEMES = ("http://", "https://", "ftp://", "sftp://", "magnet:")
TORRENT_SUFFIX = ".torrent"
MAX_TORRENT_BYTES = 10 * 1024 * 1024
METADATA_PREFIX = "[METADATA]"  # Nom donné par aria2 à un lien magnet.
MAX_UNFINISHED_PERCENT = 99
SIZE_UNITS = ("o", "Ko", "Mo", "Go", "To")
STATUS_LABELS = {
    "active": "En cours", "waiting": "En attente", "paused": "En pause",
    "complete": "Terminé", "error": "Erreur", "removed": "Annulé",
}
FINISHED_STATUSES = ("complete", "error", "removed")
RETRY_STATUSES = ("error", "removed")


class ApiError(Exception):
    """Erreur lisible par l'utilisateur."""


def request(method, path, body=None, timeout=REQUEST_TIMEOUT_S):
    try:
        verify_server()
    except (OSError, ValueError) as err:
        raise ApiError(f"Serveur injoignable : {err}") from err
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        BASE_URL + path, data=data, method=method,
        headers={**auth_headers(), "Content-Type": "application/json"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as err:
        raise ApiError(_error_message(err)) from err
    except (OSError, ValueError) as err:
        raise ApiError(f"Serveur injoignable : {err}") from err


def _error_message(err):
    try:
        return json.load(err).get("error") or str(err)
    except (ValueError, AttributeError):
        return str(err)


# ---- Appels ----
def list_downloads():
    return request("GET", "/api/downloads")


def list_categories():
    return request("GET", "/api/categories")["categories"]


def add_downloads(payloads):
    """Ajoute chaque URL ; signale à la fin celles qui ont échoué."""
    failures = []
    for payload in payloads:
        try:
            _add_one(payload)
        except (ApiError, OSError) as err:
            failures.append(f"{payload['urls'][0]} : {err}")
    if failures:
        raise ApiError("\n".join(failures))


def _add_one(payload):
    address = payload["urls"][0]
    if not is_torrent_file(address):
        request("POST", "/api/download", payload)
        return
    if os.path.getsize(address) > MAX_TORRENT_BYTES:
        raise ApiError("fichier torrent trop volumineux")
    with open(address, "rb") as handle:
        content = base64.b64encode(handle.read()).decode("ascii")
    options = {key: value for key, value in payload.items() if key != "urls"}
    request("POST", "/api/torrent", {**options, "torrent": content})


def run_action(action, gids):
    for gid in gids:
        request("POST", f"/api/download/{gid}?action={action}")


def add_category(name, path, limit_kb):
    request("POST", "/api/categories", {
        "name": name, "path": path or None, "bandwidth_limit": str(limit_kb)})


def grab_site(url, depth, max_files, category):
    return request("POST", "/api/site-grab", {
        "url": url, "max_depth": depth, "max_files": max_files,
        "category": category}, timeout=GRAB_TIMEOUT_S)


def engine_status():
    return request("GET", "/api/video/engine", timeout=ENGINE_TIMEOUT_S)


def install_engine():
    return request("POST", "/api/video/engine", {}, timeout=ENGINE_TIMEOUT_S)


def check_update(force=False):
    return request("GET", "/api/update" + ("?force=1" if force else ""))


def set_global_limit(limit_kb):
    request("POST", "/api/global-option", {
        "key": "max-overall-download-limit", "value": to_aria2_limit(limit_kb)})


# ---- Mise en forme ----
def to_aria2_limit(limit_kb):
    return f"{limit_kb}K" if limit_kb else "0"


def is_torrent_file(text):
    """Vrai pour le chemin complet d'un fichier .torrent de l'ordinateur."""
    return os.path.isabs(text) and text.lower().endswith(TORRENT_SUFFIX)


def parse_urls(text):
    """Renvoie (urls valides, lignes refusées)."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    valid = [u for u in lines if u.lower().startswith(URL_SCHEMES)
             or is_torrent_file(u)]
    return valid, [u for u in lines if u not in valid]


def category_limit_kb(category):
    try:
        return int(category.get("bandwidth_limit", 0))
    except (TypeError, ValueError):
        return 0


def build_payloads(urls, category, limit_kb, connections, tries, resume,
                   out="", schedule_at=None):
    """Un téléchargement par URL : aria2 traite une liste comme des miroirs."""
    common = {
        "category": category, "max_connections": connections,
        "split": connections, "max_tries": tries, "continue": resume,
        "bandwidth_limit": to_aria2_limit(limit_kb),
    }
    optional = {"out": out if len(urls) == 1 else "",
                "schedule_at": schedule_at}
    extra = {key: value for key, value in optional.items() if value}
    return [{**common, **extra, "urls": [url]} for url in urls]


def format_size(value):
    size = float(value or 0)
    for unit in SIZE_UNITS[:-1]:
        if size < 1024:
            break
        size /= 1024
    else:
        unit = SIZE_UNITS[-1]
    text = f"{size:.0f}" if unit == "o" else f"{size:.1f}".replace(".", ",")
    return f"{text} {unit}"


def format_remaining(total, done, speed):
    if speed <= 0 or total <= done:
        return ""
    minutes, seconds = divmod((total - done) // speed, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours} h {minutes:02d} min"
    return f"{minutes} min {seconds:02d} s" if minutes else f"{seconds} s"


def _display_name(item, path, address):
    torrent = (item.get("bittorrent") or {}).get("info", {}).get("name")
    if torrent:
        return torrent
    name = path.rsplit("/", 1)[-1]
    if path.startswith(METADATA_PREFIX):
        name = path[len(METADATA_PREFIX):]
        return f"{name} (recherche du torrent)"
    return name or address or item.get("gid", "")


def to_row(item):
    """Convertit un téléchargement aria2 en ligne prête à afficher."""
    total = int(item.get("totalLength") or 0)
    done = int(item.get("completedLength") or 0)
    speed = int(item.get("downloadSpeed") or 0)
    files = item.get("files") or [{}]
    path = files[0].get("path") or ""
    uris = files[0].get("uris") or [{}]
    folder = item.get("dir") or ""
    status = item.get("status") or "waiting"
    if len(files) > 1 and item.get("bittorrent"):
        # Torrent de plusieurs fichiers : on ouvre son dossier.
        path = os.path.join(folder, _display_name(item, path, ""))
    percent = done * 100 // total if total else 0
    if status != "complete":  # Il reste au moins l'assemblage du fichier.
        percent = min(percent, MAX_UNFINISHED_PERCENT)
    return {
        "gid": item.get("gid", ""), "path": path, "folder": folder,
        "name": _display_name(item, path, uris[0].get("uri", "")),
        "category": folder.rstrip("/").rsplit("/", 1)[-1],
        "error": item.get("errorMessage") or "",
        "status": status, "status_label": STATUS_LABELS.get(status, status),
        "percent": percent,
        # Taille finale inconnue : on montre ce qui est déjà reçu.
        "size": format_size(total or done) if total or done else "",
        "speed": f"{format_size(speed)}/s" if speed else "",
        "remaining": format_remaining(total, done, speed),
    }


def to_rows(downloads):
    return [to_row(item) for key in ("active", "waiting", "stopped")
            for item in downloads.get(key, [])]
