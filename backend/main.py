#!/usr/bin/env python3
"""
VideoDownloader Backend — v2.0 (IDM-like feature set)
Pilote aria2 via JSON-RPC et expose une API REST complète.
Fonctionnalités :
  - Téléchargement multi-connexion avec reprise
  - Catégories de téléchargement avec dossiers dédiés
  - Limite de bande passante (globale et par téléchargement)
  - Téléchargements planifiés (démarrage différé)
  - Options avancées par téléchargement (connexions, split, essais…)
  - Sélection individuelle des fichiers dans un multi-fichier
  - Aspirateur de site récursif (profondeur limitée, conversion liens)
  - Gestion file d'attente : pause, reprise, suppression, purge
"""
import json
import os
import signal
import sys
import threading
import time
import urllib.request
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.parse import urlparse, parse_qs

import antivirus
import engine
import errors
import security
import state
import updates
import validation
from aria2 import Aria2, Aria2Error
from torrent_copies import TorrentCopies, copy_path
from videos import QUALITIES, Videos, needs_engine

API_TOKEN = security.api_token()
BACKEND_HOST = os.environ.get("BACKEND_HOST", "127.0.0.1")
BACKEND_PORT = int(os.environ.get("BACKEND_PORT", "8090"))
DOWNLOAD_DIR = os.environ.get("DOWNLOAD_DIR", "./downloads")
ALLOWED_HOSTS = security.allowed_hosts(BACKEND_PORT)
MAX_BODY_BYTES = 1024 * 1024
MAX_TORRENT_BODY = 15 * 1024 * 1024
TORRENT_KEYS = ("bittorrent", "infoHash", "followedBy", "following")
PUBLIC_API_PATHS = ("/api/version",)
CATEGORIES_FILE = os.path.join(DOWNLOAD_DIR, ".categories.json")

_aria2 = Aria2(DOWNLOAD_DIR)
_videos = Videos()
_copies = TorrentCopies()
_antivirus = antivirus.Antivirus()
_scheduled_count = 0
_scheduler_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Catégories (persistées en JSON)
# ---------------------------------------------------------------------------
def _load_categories():
    if not os.path.exists(CATEGORIES_FILE):
        return {
            "default": {"path": os.path.join(DOWNLOAD_DIR, "default"),
                        "bandwidth_limit": "0"},
        }
    try:
        with open(CATEGORIES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"default": {"path": os.path.join(DOWNLOAD_DIR, "default"),
                            "bandwidth_limit": "0"}}


def _save_categories(cats):
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    with open(CATEGORIES_FILE, "w", encoding="utf-8") as f:
        json.dump(cats, f, indent=2, ensure_ascii=False)


CATS_LOCK = threading.Lock()


def ensure_category_dir(cat_name):
    with CATS_LOCK:
        cats = _load_categories()
        cat = cats.get(cat_name, cats["default"])
        path = cat.get("path", os.path.join(DOWNLOAD_DIR, cat_name))
    path = validation.folder(path, DOWNLOAD_DIR)
    os.makedirs(path, exist_ok=True)
    return path


# ---------------------------------------------------------------------------
# aria2 RPC
# ---------------------------------------------------------------------------
def aria2_call(method, *params):
    return _aria2.call(method, *params)


# ---------------------------------------------------------------------------
# Scheduler (téléchargements planifiés)
# ---------------------------------------------------------------------------
def _add_scheduled(delta):
    global _scheduled_count
    with _scheduler_lock:
        _scheduled_count += delta


def _schedule_download(run_at, callback):
    def worker():
        try:
            if isinstance(run_at, str):
                target = datetime.fromisoformat(run_at)
            else:
                target = datetime.fromtimestamp(run_at)
            now = datetime.now()
            delay = (target - now).total_seconds()
            if delay > 0:
                time.sleep(delay)
            callback()
        except Exception as e:
            print(f"[scheduler] error: {e}")
        finally:
            _add_scheduled(-1)

    _add_scheduled(1)
    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t


# ---------------------------------------------------------------------------
# Site grabber (aspirateur de site récursif)
# ---------------------------------------------------------------------------
def grab_site(url, max_depth=2, max_files=100, category="default"):
    import urllib.parse as urlparse_mod
    from html.parser import HTMLParser

    class LinkExtractor(HTMLParser):
        def __init__(self):
            super().__init__()
            self.links = []

        def handle_starttag(self, tag, attrs):
            for attr, value in attrs:
                if attr in ("href", "src"):
                    self.links.append(value)

    visited = set()
    to_visit = [(url, 0)]
    downloaded = 0

    while to_visit and downloaded < max_files:
        current, depth = to_visit.pop(0)
        if current in visited or depth > max_depth:
            continue
        visited.add(current)

        aria2_call("aria2.addUri", [current], {
            "dir": ensure_category_dir(category),
            "out": f"page_{downloaded}.html",
        })
        downloaded += 1

        try:
            req = urllib.request.Request(current, headers={
                "User-Agent": "Mozilla/5.0 (VideoDownloader Site Grabber)"
            })
            with urllib.request.urlopen(req, timeout=15) as resp:
                content_type = resp.headers.get("Content-Type", "")
                data = resp.read()
        except Exception:
            continue

        if "text/html" in content_type:
            try:
                text = data.decode("utf-8", errors="replace")
            except Exception:
                text = ""
            parser = LinkExtractor()
            parser.feed(text)
            for link in parser.links:
                abs_url = urlparse_mod.urljoin(current, link)
                parsed = urlparse_mod.urlparse(abs_url)
                base_netloc = urlparse_mod.urlparse(url).netloc
                if parsed.netloc == base_netloc:
                    if abs_url not in visited:
                        to_visit.append((abs_url, depth + 1))
                if parsed.scheme in ("http", "https") and any(
                        ext in parsed.path.lower() for ext in (
                            ".css", ".js", ".png", ".jpg", ".jpeg", ".gif",
                            ".svg", ".ico", ".woff", ".woff2")):
                    aria2_call("aria2.addUri", [abs_url], {
                        "dir": ensure_category_dir(category),
                    })
                    downloaded += 1

    return {"queued": downloaded, "visited": len(visited)}


# ---------------------------------------------------------------------------
# API Handlers
# ---------------------------------------------------------------------------
ACTIONS = {
    "pause": "aria2.pause",
    "resume": "aria2.unpause",
    "start": "aria2.unpause",
    "remove": "aria2.remove",
    "force-remove": "aria2.forceRemove",
    "purge": "aria2.removeDownloadResult",
}


class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    # Sous Windows, cette option laisserait un autre programme voler le port.
    allow_reuse_address = os.name == "posix"


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, obj, status=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _refusal(self, path):
        """Renvoie (statut, message) si la requête doit être refusée."""
        if not security.host_allowed(self.headers.get("Host"), ALLOWED_HOSTS):
            return 403, "hôte non autorisé"
        if not security.origin_allowed(self.headers.get("Origin"),
                                       ALLOWED_HOSTS):
            return 403, "origine non autorisée"
        if not path.startswith("/api") or path in PUBLIC_API_PATHS:
            return None
        if not security.token_valid(self.headers.get("Authorization"),
                                    API_TOKEN):
            return 401, "code de connexion absent ou invalide"
        return None

    def _handle(self, route):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        refusal = self._refusal(path)
        if refusal:
            self._send_json({"error": refusal[1]}, refusal[0])
            return
        try:
            route(path, parse_qs(parsed.query))
        except validation.InvalidInput as err:
            self._send_json({"error": str(err)}, 400)
        except engine.EngineError as err:
            self._send_json({"error": str(err)}, 409)
        except updates.UpdateError as err:
            self._send_json({"error": str(err)}, 502)

    def _read_json(self, max_bytes=MAX_BODY_BYTES):
        if self.headers.get_content_type() != "application/json":
            raise validation.InvalidInput("Content-Type application/json requis")
        length = validation.integer(self.headers.get("Content-Length", 0),
                                    "Content-Length", 0, max_bytes)
        try:
            data = json.loads(self.rfile.read(length))
        except ValueError as err:
            raise validation.InvalidInput("JSON invalide") from err
        if not isinstance(data, dict):
            raise validation.InvalidInput("objet JSON requis")
        return data

    def _send_result(self, err, **result):
        if err:
            self._send_json({"error": err}, 500)
        else:
            self._send_json({"ok": True, **result})

    def do_GET(self):
        self._handle(self._get)

    def do_POST(self):
        self._handle(self._post)

    def do_DELETE(self):
        self._handle(self._delete)

    def _get(self, path, query):
        if path == "/api/version":
            challenge = query.get("challenge", [""])[0]
            proof = {"proof": security.server_proof(
                validation.challenge(challenge), API_TOKEN,
                BACKEND_PORT)} if challenge else {}
            self._send_json({
                **proof,
                "name": "VideoDownloader Backend",
                "version": "2.0.0",
                "backend": "aria2c RPC",
                "features": [
                    "categories", "bandwidth_limit", "scheduling",
                    "selective_files", "site_grabber", "multi_connection",
                ],
            })
            return

        if path == "/api/downloads":
            followed = _copies.followed()
            active, err = aria2_call("aria2.tellActive",
                                   ["gid", "status", "totalLength",
                                    "completedLength", "downloadSpeed",
                                    "uploadSpeed", "files", "dir",
                                    "maxDownloadSpeed", "connections",
                                    *TORRENT_KEYS])
            waiting, _ = aria2_call("aria2.tellWaiting", 0, 500,
                                    ["gid", "status", "totalLength",
                                     "completedLength", "downloadSpeed",
                                     "uploadSpeed", "files", "dir",
                                    *TORRENT_KEYS])
            stopped, _ = aria2_call("aria2.tellStopped", 0, 200,
                                    ["gid", "status", "totalLength",
                                     "completedLength", "downloadSpeed",
                                     "uploadSpeed", "files", "dir",
                                     "errorMessage",
                                    *TORRENT_KEYS])
            videos = _videos.describe()
            if None not in (active, waiting, stopped):
                _copies.clean(followed, [*active, *waiting, *stopped])
                _aria2.remove_leftover_controls(stopped)

            def norm(lst):
                return [{**item, "errorMessage": errors.explain(
                    item.get("errorMessage"))} for item in lst or []
                        # Lien magnet ou fichier .torrent déjà remplacé par
                        # le téléchargement qu'il décrit.
                        if not item.get("followedBy")]

            def scanned(lst):
                return [{**item, "scan": _antivirus.describe(item["gid"])}
                        for item in lst]
            finished = norm(stopped) + videos["stopped"]
            if stopped is not None:
                _antivirus.observe(finished)
            self._send_json({
                "active": norm(active) + videos["active"],
                "waiting": norm(waiting) + videos["waiting"],
                "stopped": scanned(finished),
                "threats": _antivirus.threats(),
                "scheduled": _scheduled_count,
                "aria2_error": err,
            })
            return

        if path == "/api/categories":
            with CATS_LOCK:
                cats = _load_categories()
            self._send_json({"categories": cats})
            return

        if path == "/api/video/engine":
            self._send_json(engine.status())
            return

        if path == "/api/antivirus":
            self._send_json(_antivirus.status())
            return

        if path == "/api/update":
            self._send_json(updates.check(
                force=query.get("force", [""])[0] == "1"))
            return

        if path.startswith("/api/download/"):
            video = _videos.find(path.split("/api/download/")[1])
            if video:
                self._send_json(video)
                return
            gid = validation.gid(path.split("/api/download/")[1])
            info, err = aria2_call("aria2.tellStatus", gid,
                                   ["gid", "status", "totalLength",
                                    "completedLength", "downloadSpeed",
                                    "uploadSpeed", "files", "dir",
                                    "maxDownloadSpeed", "connections",
                                    "numSeeders", "seeder",
                                    "bittorrent"])
            if err:
                self._send_json({"error": err}, 404)
                return
            self._send_json(info if info else {})
            return

        # Fichiers statiques (frontend)
        if path == "/" or path == "":
            path = "/index.html"
        if getattr(sys, "frozen", False):
            # Binaire PyInstaller : le frontend est embarqué dans sys._MEIPASS
            frontend_dir = os.path.join(sys._MEIPASS, "frontend")
        else:
            frontend_dir = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "..", "frontend")
        frontend_dir = os.path.realpath(frontend_dir)
        file_path = os.path.realpath(
            os.path.join(frontend_dir, path.lstrip("/")))
        inside = file_path.startswith(frontend_dir + os.sep)
        if inside and os.path.isfile(file_path):
            with open(file_path, "rb") as f:
                content = f.read()
            ctype = "text/html"
            if path.endswith(".css"):
                ctype = "text/css"
            elif path.endswith(".js"):
                ctype = "application/javascript"
            elif path.endswith(".png"):
                ctype = "image/png"
            elif path.endswith(".json"):
                ctype = "application/json"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        else:
            self._send_json({"error": "not found"}, 404)

    def _post(self, path, query):
        routes = {
            "/api/download": self._add_download,
            "/api/categories": self._add_category,
            "/api/global-option": self._set_global_option,
            "/api/site-grab": self._grab_site,
            "/api/video": self._add_video,
            "/api/video/engine": self._install_engine,
            "/api/torrent/files": self._select_files,
            "/api/antivirus": self._set_antivirus,
            "/api/antivirus/scan": self._scan_file,
            "/api/antivirus/decision": self._decide_threat,
            "/api/shutdown": self._shut_down,
        }
        if path == "/api/torrent":
            self._add_torrent(self._read_json(MAX_TORRENT_BODY))
        elif path in routes:
            routes[path](self._read_json())
        elif path.startswith("/api/download/"):
            self._run_action(path.split("/api/download/")[1],
                             query.get("action", [""])[0])
        else:
            self._send_json({"error": "not found"}, 404)

    def _add_download(self, data):
        urls = validation.urls(data.get("urls"))
        category = validation.category_name(data.get("category") or "default")
        options = {**validation.download_options(data),
                   "dir": ensure_category_dir(category)}
        if data.get("choose_files") is True:
            options = {**options, "pause-metadata": "true"}

        def start():
            if needs_engine(urls[0]):
                return _videos.add(
                    urls[0], "best", options["dir"],
                    options.get("max-download-limit", "0"),
                    referer=options.get("referer", "")), None
            return aria2_call("aria2.addUri", urls, options)

        self._start_or_schedule(data, start, category, options["dir"])

    def _add_torrent(self, data):
        content = validation.torrent(data.get("torrent"))
        category = validation.category_name(data.get("category") or "default")
        # Les noms viennent du torrent.
        options = {**validation.download_options({**data, "out": None}),
                   "dir": ensure_category_dir(category)}
        if data.get("choose_files") is True:
            options = {**options, "pause": "true"}

        def start():
            copy = copy_path(content, options["dir"])
            existed = os.path.lexists(copy)
            gid, err = aria2_call("aria2.addTorrent", content, [], options)
            if gid and not existed:
                _copies.add(gid, copy)
            return gid, err

        self._start_or_schedule(data, start, category, options["dir"])

    def _select_files(self, data):
        gid = validation.gid(str(data.get("gid") or ""))
        self._send_result(_aria2.select_files(
            gid, validation.file_indexes(data.get("files"))), gid=gid)

    def _start_or_schedule(self, data, start, category, folder):
        if data.get("schedule_at"):
            run_at = validation.schedule(data["schedule_at"])
            _schedule_download(run_at, start)
            self._send_result(None, scheduled=True, run_at=run_at,
                              category=category)
            return
        gid, err = start()
        self._send_result(err, gid=gid, category=category, dir=folder)

    def _add_video(self, data):
        address = validation.url(data.get("url"), validation.SITE_SCHEMES)
        quality = validation.choice(data.get("quality") or "best", QUALITIES,
                                    "qualité")
        category = validation.category_name(data.get("category") or "default")
        gid = _videos.add(address, quality, ensure_category_dir(category),
                          validation.limit(data.get("bandwidth_limit") or "0"),
                          referer=validation.referer(data.get("referer")),
                          streams=validation.streams(data.get("streams")),
                          title=validation.title(data.get("title")))
        self._send_result(None, gid=gid, category=category)

    def _shut_down(self, _data):
        """Arrêt propre demandé par l'application : Windows n'a pas SIGTERM."""
        self._send_result(None)
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def _set_antivirus(self, data):
        _antivirus.set_enabled(validation.boolean(data.get("enabled")))
        self._send_result(None, **_antivirus.status())

    def _scan_file(self, data):
        gid = validation.any_id(data.get("gid"))
        item = _videos.find(gid)
        if item is None and not validation.is_video_id(gid):
            item, _ = aria2_call("aria2.tellStatus", gid, [
                "gid", "status", "files", "bittorrent"])
        self._send_result(_antivirus.scan(item), gid=gid)

    def _decide_threat(self, data):
        gid = validation.any_id(data.get("gid"))
        self._send_result(_antivirus.decide(
            gid, delete=validation.boolean(data.get("delete"))), gid=gid)

    def _install_engine(self, _data):
        self._send_result(None, **engine.install())

    def _add_category(self, data):
        name = validation.category_name(data.get("name"))
        path = validation.folder(
            data.get("path") or os.path.join(DOWNLOAD_DIR, name), DOWNLOAD_DIR)
        category = {"path": path, "bandwidth_limit": validation.limit(
            data.get("bandwidth_limit") or "0")}
        with CATS_LOCK:
            _save_categories({**_load_categories(), name: category})
        ensure_category_dir(name)
        self._send_result(None, category=category)

    def _set_global_option(self, data):
        key, value = validation.global_option(data.get("key"),
                                              data.get("value"))
        _videos.global_limit = value
        _, err = aria2_call("aria2.changeGlobalOption", {key: value})
        self._send_result(err, key=key, value=value)

    def _grab_site(self, data):
        result = grab_site(
            validation.url(data.get("url"), validation.SITE_SCHEMES),
            max_depth=validation.integer(data.get("max_depth", 2), "max_depth",
                                         1, validation.MAX_GRAB_DEPTH),
            max_files=validation.integer(data.get("max_files", 100),
                                         "max_files", 1,
                                         validation.MAX_GRAB_FILES),
            category=validation.category_name(
                data.get("category") or "default"))
        self._send_result(None, **result)

    def _run_action(self, gid, action):
        method = ACTIONS.get(action)
        if not method and action != "retry":
            raise validation.InvalidInput("action inconnue")
        if validation.is_video_id(gid):
            self._send_result(_videos.run_action(gid, action), gid=gid)
            return
        if action == "retry":
            gid, err = _aria2.retry(validation.gid(gid))
            self._send_result(err, gid=gid)
            return
        if action in ("resume", "start"):
            self._send_result(_aria2.resume(validation.gid(gid)), gid=gid)
            return
        _, err = aria2_call(method, validation.gid(gid))
        self._send_result(err, gid=gid)

    def _delete(self, path, _query):
        if path.startswith("/api/download/"):
            self._run_action(path.split("/api/download/")[1], "remove")
        else:
            self._send_json({"error": "not found"}, 404)

    def log_message(self, fmt, *args):
        print(f"[backend] {self.address_string()} - {fmt % args}")


def _raise_interrupt(_signum, _frame):
    raise KeyboardInterrupt


def main():
    # SIGTERM passe par le même arrêt propre que Ctrl+C (arrête aussi aria2c).
    signal.signal(signal.SIGTERM, _raise_interrupt)
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    ensure_category_dir("default")
    security.remove_old_secrets()
    try:
        # Le port d'abord : s'il est pris, inutile de lancer aria2c.
        with ThreadingHTTPServer((BACKEND_HOST, BACKEND_PORT),
                                 Handler) as server:
            _aria2.start(state.aria2_path(BACKEND_PORT))
            _copies.restore(state.torrents_path(BACKEND_PORT))
            _videos.restore(state.videos_path(BACKEND_PORT))
            _antivirus.start(
                state.antivirus_path(BACKEND_PORT),
                [item["gid"] for item in _videos.describe()["stopped"]
                 if item["status"] == "complete"])
            print(f"[backend] Listening on http://{BACKEND_HOST}:{BACKEND_PORT}")
            print("[backend] Code de connexion : "
                  f"{os.path.join(security.config_dir(), security.TOKEN_FILE)}")
            print(f"[backend] Downloads: {os.path.abspath(DOWNLOAD_DIR)}")
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except Aria2Error as err:
        sys.exit(f"[backend] {err}")
    finally:
        _antivirus.stop()
        _videos.stop()
        _aria2.stop()


if __name__ == "__main__":
    main()
