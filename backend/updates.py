"""Recherche d'une nouvelle version sur GitHub. N'installe rien."""
import json
import os
import re
import threading
import time
import urllib.request

from version import VERSION

REPOSITORY = "Andoromain/videodownloader"
LATEST_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
PAGE_URL = f"https://github.com/{REPOSITORY}/releases/tag/"
CACHE_S = 6 * 3600
TIMEOUT_S = 10
MAX_BYTES = 1024 * 1024
_TAG = re.compile(r"v?(\d{1,5}(?:\.\d{1,5}){1,3})")

_lock = threading.Lock()
_cache = {"at": None, "tag": ""}


class UpdateError(Exception):
    """Message destiné à l'utilisateur."""


def numbers(text):
    """« 1.2.0 » et « 1.2 » sont la même version."""
    parts = [int(part) for part in text.split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return parts


def _latest_tag():
    request = urllib.request.Request(LATEST_URL, headers={
        "User-Agent": "videodownloader",
        "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as resp:
            tag = json.loads(resp.read(MAX_BYTES))["tag_name"]
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise UpdateError(
            f"recherche de mise à jour impossible : {err}") from err
    if not isinstance(tag, str) or not _TAG.fullmatch(tag):
        raise UpdateError("réponse de GitHub inattendue")
    return tag


def check(force=False):
    if os.environ.get("VIDEODOWNLOADER_NO_UPDATE_CHECK") and not force:
        return {"current": VERSION, "latest": None, "url": None}
    with _lock:
        fresh = (_cache["at"] is not None
                 and time.monotonic() - _cache["at"] < CACHE_S)
        if force or not fresh:
            _cache.update(tag=_latest_tag(), at=time.monotonic())
        tag = _cache["tag"]
    latest = _TAG.fullmatch(tag).group(1)
    newer = numbers(latest) > numbers(VERSION)
    return {"current": VERSION, "latest": latest if newer else None,
            "url": PAGE_URL + tag if newer else None}
