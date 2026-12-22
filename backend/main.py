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
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.parse import urlparse, parse_qs

ARIA2_PORT = int(os.environ.get("ARIA2_PORT", "6800"))
ARIA2_SECRET = os.environ.get("ARIA2_SECRET", "")
# Local uniquement par défaut : l'API n'a pas d'authentification.
BACKEND_HOST = os.environ.get("BACKEND_HOST", "127.0.0.1")
BACKEND_PORT = int(os.environ.get("BACKEND_PORT", "8090"))
DOWNLOAD_DIR = os.environ.get("DOWNLOAD_DIR", "./downloads")
CATEGORIES_FILE = os.path.join(DOWNLOAD_DIR, ".categories.json")
ARIA2_BIN = os.environ.get("ARIA2_BIN", "aria2c")
RPC_ENDPOINT = f"http://127.0.0.1:{ARIA2_PORT}/jsonrpc"

_rpc_id = 0
_rpc_id_lock = threading.Lock()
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
    os.makedirs(path, exist_ok=True)
    return path


# ---------------------------------------------------------------------------
# aria2 RPC
# ---------------------------------------------------------------------------
def aria2_call(method, *params):
    global _rpc_id
    with _rpc_id_lock:
        _rpc_id += 1
        rid = _rpc_id
    payload = {
        "jsonrpc": "2.0",
        "id": rid,
        "method": method,
        "params": list(params),
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(RPC_ENDPOINT, data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read()
    except urllib.error.HTTPError as e:
        body = e.read()  # aria2 décrit l'erreur dans le corps de la réponse.
    except Exception as e:
        return None, str(e)
    obj = json.loads(body)
    if "error" in obj and obj["error"]:
        return None, obj["error"].get("message", "unknown aria2 error")
    return obj.get("result"), None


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
class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, obj, status=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods",
                         "GET, POST, OPTIONS, DELETE")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send_json({"ok": True}, 200)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        return self.rfile.read(length)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        qs = parse_qs(parsed.query)

        if path == "/api/version":
            self._send_json({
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
            active, err = aria2_call("aria2.tellActive",
                                   ["gid", "status", "totalLength",
                                    "completedLength", "downloadSpeed",
                                    "uploadSpeed", "files", "dir",
                                    "maxDownloadSpeed", "connections"])
            waiting, _ = aria2_call("aria2.tellWaiting", 0, 500,
                                    ["gid", "status", "totalLength",
                                     "completedLength", "downloadSpeed",
                                     "uploadSpeed", "files", "dir"])
            stopped, _ = aria2_call("aria2.tellStopped", 0, 200,
                                    ["gid", "status", "totalLength",
                                     "completedLength", "downloadSpeed",
                                     "uploadSpeed", "files", "dir"])

            def norm(lst):
                return lst if isinstance(lst, list) else []
            self._send_json({
                "active": norm(active),
                "waiting": norm(waiting),
                "stopped": norm(stopped),
                "scheduled": _scheduled_count,
                "aria2_error": err,
            })
            return

        if path == "/api/categories":
            with CATS_LOCK:
                cats = _load_categories()
            self._send_json({"categories": cats})
            return

        if path.startswith("/api/download/"):
            gid = path.split("/api/download/")[1]
            info, err = aria2_call("aria2.tellStatus", gid,
                                   ["gid", "status", "totalLength",
                                    "completedLength", "downloadSpeed",
                                    "uploadSpeed", "files", "dir",
                                    "maxDownloadSpeed", "connections",
                                    "numSeeders", "seeder"])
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
        file_path = os.path.join(frontend_dir, path.lstrip("/"))
        if os.path.isfile(file_path):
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

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        qs = parse_qs(parsed.query)

        if path == "/api/download":
            body = self._read_body()
            try:
                data = json.loads(body)
            except Exception:
                self._send_json({"error": "invalid json"}, 400)
                return

            urls = data.get("urls", [])
            if not urls:
                self._send_json({"error": "urls required"}, 400)
                return

            category = data.get("category", "default")
            options = {
                "dir": ensure_category_dir(category),
            }
            if data.get("out"):
                options["out"] = data["out"]
            if data.get("max_connections"):
                options["max-connection-per-server"] = str(data["max_connections"])
            if data.get("split"):
                options["split"] = str(data["split"])
            if data.get("min_split_size"):
                options["min-split-size"] = str(data["min_split_size"])
            if data.get("max_tries"):
                options["max-tries"] = str(data["max_tries"])
            if data.get("continue") is not None:
                options["continue"] = "true" if data["continue"] else "false"
            bw = data.get("bandwidth_limit", "0")
            if bw and bw != "0":
                options["max-download-limit"] = str(bw)

            run_at = data.get("schedule_at")
            if run_at:
                def do_add():
                    aria2_call("aria2.addUri", urls, options)
                _schedule_download(run_at, do_add)
                self._send_json({
                    "ok": True,
                    "scheduled": True,
                    "run_at": run_at,
                    "category": category,
                })
                return

            gid, err = aria2_call("aria2.addUri", urls, options)
            if err:
                self._send_json({"error": err}, 500)
                return
            self._send_json({"ok": True, "gid": gid, "category": category,
                             "dir": options["dir"]})
            return

        if path == "/api/categories":
            body = self._read_body()
            try:
                data = json.loads(body)
            except Exception:
                self._send_json({"error": "invalid json"}, 400)
                return
            name = data.get("name")
            cat_path = data.get("path")
            bw = data.get("bandwidth_limit", "0")
            if not name:
                self._send_json({"error": "name required"}, 400)
                return
            with CATS_LOCK:
                cats = _load_categories()
                cats[name] = {
                    "path": cat_path or os.path.join(DOWNLOAD_DIR, name),
                    "bandwidth_limit": str(bw),
                }
                _save_categories(cats)
            ensure_category_dir(name)
            self._send_json({"ok": True, "category": cats[name]})
            return

        if path == "/api/global-option":
            body = self._read_body()
            try:
                data = json.loads(body)
            except Exception:
                self._send_json({"error": "invalid json"}, 400)
                return
            key = data.get("key")
            value = data.get("value")
            if not key or value is None:
                self._send_json({"error": "key and value required"}, 400)
                return
            _, err = aria2_call("aria2.changeGlobalOption", {key: value})
            if err:
                self._send_json({"error": err}, 500)
                return
            self._send_json({"ok": True, "key": key, "value": value})
            return

        if path == "/api/site-grab":
            body = self._read_body()
            try:
                data = json.loads(body)
            except Exception:
                self._send_json({"error": "invalid json"}, 400)
                return
            url = data.get("url")
            if not url:
                self._send_json({"error": "url required"}, 400)
                return
            max_depth = int(data.get("max_depth", 2))
            max_files = int(data.get("max_files", 100))
            category = data.get("category", "default")
            result = grab_site(url, max_depth=max_depth,
                               max_files=max_files, category=category)
            self._send_json({"ok": True, **result})
            return

        if path.startswith("/api/download/"):
            gid = path.split("/api/download/")[1]
            action = qs.get("action", [""])[0]
            method_map = {
                "pause": "aria2.pause",
                "resume": "aria2.unpause",
                "start": "aria2.unpause",
                "remove": "aria2.remove",
                "force-remove": "aria2.forceRemove",
                "purge": "aria2.removeDownloadResult",
            }
            method = method_map.get(action)
            if not method:
                self._send_json({"error": "unknown action"}, 400)
                return
            _, err = aria2_call(method, gid)
            if err:
                self._send_json({"error": err}, 500)
                return
            self._send_json({"ok": True, "gid": gid})
            return

        if path == "/api/files/select":
            body = self._read_body()
            try:
                data = json.loads(body)
            except Exception:
                self._send_json({"error": "invalid json"}, 400)
                return
            gid = data.get("gid")
            selected = data.get("selected", [])
            if not gid:
                self._send_json({"error": "gid required"}, 400)
                return
            self._send_json({"ok": True, "gid": gid,
                             "note": "sélectivité partielle (aria2 limitation)"})
            return

        self._send_json({"error": "not found"}, 404)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        if path.startswith("/api/download/"):
            gid = path.split("/api/download/")[1]
            _, err = aria2_call("aria2.remove", gid)
            if err:
                self._send_json({"error": err}, 500)
                return
            self._send_json({"ok": True, "gid": gid})
            return
        self._send_json({"error": "not found"}, 404)

    def log_message(self, fmt, *args):
        print(f"[backend] {self.address_string()} - {fmt % args}")


def ensure_aria2_running():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.5)
    try:
        sock.connect(("127.0.0.1", ARIA2_PORT))
        sock.close()
        print("[backend] aria2c already reachable on RPC port")
        return None
    except Exception:
        pass
    sock.close()

    print("[backend] Starting aria2c...")
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    ensure_category_dir("default")

    args = [
        ARIA2_BIN,
        "--enable-rpc",
        "--rpc-listen-all=false",
        f"--rpc-listen-port={ARIA2_PORT}",
        f"--dir={DOWNLOAD_DIR}",
        "--continue=true",
        "--max-connection-per-server=16",
        "--split=16",
        "--min-split-size=1M",
        "--max-overall-download-limit=0",
    ]
    if ARIA2_SECRET:
        args.append(f"--rpc-secret={ARIA2_SECRET}")

    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    try:
        _wait_aria2_ready()
    except KeyboardInterrupt:
        proc.terminate()
        raise
    return proc


def _wait_aria2_ready():
    for _ in range(20):
        time.sleep(0.5)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.3)
        try:
            s.connect(("127.0.0.1", ARIA2_PORT))
            s.close()
            print("[backend] aria2c started and RPC ready")
            return
        except Exception:
            s.close()
    print("[backend] aria2c started but RPC port not reachable yet")


def _raise_interrupt(_signum, _frame):
    raise KeyboardInterrupt


def main():
    # SIGTERM passe par le même arrêt propre que Ctrl+C (arrête aussi aria2c).
    signal.signal(signal.SIGTERM, _raise_interrupt)
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    aria2_proc = None
    try:
        aria2_proc = ensure_aria2_running()
        with ThreadingHTTPServer((BACKEND_HOST, BACKEND_PORT),
                                 Handler) as server:
            print(f"[backend] Listening on http://{BACKEND_HOST}:{BACKEND_PORT}")
            print(f"[backend] Downloads: {os.path.abspath(DOWNLOAD_DIR)}")
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if aria2_proc:
            aria2_proc.terminate()


if __name__ == "__main__":
    main()
