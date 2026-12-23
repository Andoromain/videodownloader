"""Recherche d'une nouvelle version sur GitHub, et de son installateur."""
import json
import os
import re
import sys
import threading
import time
import urllib.request

from version import VERSION

REPOSITORY = "Andoromain/videodownloader"
LATEST_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
PAGE_URL = f"https://github.com/{REPOSITORY}/releases/tag/"
DOWNLOAD_URL = f"https://github.com/{REPOSITORY}/releases/download/"
INSTALLERS = {"win32": "videodownloader-{}-windows-setup.exe",
              "linux": "videodownloader_{}_amd64.deb"}
CACHE_S = 6 * 3600
TIMEOUT_S = 10
MAX_BYTES = 1024 * 1024
_TAG = re.compile(r"v?(\d{1,5}(?:\.\d{1,5}){1,3})")
_DIGEST = re.compile(r"sha256:([0-9a-f]{64})")

_lock = threading.Lock()
_cache = {"at": None, "tag": "", "file": None}


class UpdateError(Exception):
    """Message destiné à l'utilisateur."""


def numbers(text):
    """« 1.2.0 » et « 1.2 » sont la même version."""
    parts = [int(part) for part in text.split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return parts


def _installer(release, tag):
    """Fichier à installer sur ce système, ou None s'il n'est pas en ligne."""
    name = INSTALLERS.get(sys.platform, "").format(
        _TAG.fullmatch(tag).group(1))
    for asset in release.get("assets") or []:
        if not name or asset.get("name") != name:
            continue
        digest = _DIGEST.fullmatch(asset.get("digest") or "")
        size = asset.get("size")
        url = asset.get("browser_download_url")
        if (digest and isinstance(size, int) and size > 0
                and url == f"{DOWNLOAD_URL}{tag}/{name}"):
            return {"name": name, "url": url, "size": size,
                    "sha256": digest.group(1)}
    return None


def _latest():
    """Renvoie (étiquette, fichier à installer)."""
    request = urllib.request.Request(LATEST_URL, headers={
        "User-Agent": "videodownloader",
        "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as resp:
            release = json.loads(resp.read(MAX_BYTES))
            tag = release["tag_name"]
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise UpdateError(
            f"recherche de mise à jour impossible : {err}") from err
    if not isinstance(tag, str) or not _TAG.fullmatch(tag):
        raise UpdateError("réponse de GitHub inattendue")
    try:
        return tag, _installer(release, tag)
    except (AttributeError, TypeError) as err:
        raise UpdateError("réponse de GitHub inattendue") from err


def check(force=False):
    if os.environ.get("VIDEODOWNLOADER_NO_UPDATE_CHECK") and not force:
        return {"current": VERSION, "latest": None, "url": None,
                "file": None}
    with _lock:
        fresh = (_cache["at"] is not None
                 and time.monotonic() - _cache["at"] < CACHE_S)
        if force or not fresh:
            tag, file = _latest()
            _cache.update(tag=tag, file=file, at=time.monotonic())
        tag, file = _cache["tag"], _cache["file"]
    latest = _TAG.fullmatch(tag).group(1)
    newer = numbers(latest) > numbers(VERSION)
    return {"current": VERSION, "latest": latest if newer else None,
            "url": PAGE_URL + tag if newer else None,
            "file": file if newer else None}
