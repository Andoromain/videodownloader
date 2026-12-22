"""Processus aria2c privé : port libre et secret neuf à chaque démarrage."""
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import security
import state
import system

ARIA2_BIN = (os.environ.get("ARIA2_BIN") or system.bundled("aria2c")
             or "aria2c")
LOOPBACK = "127.0.0.1"
START_ATTEMPTS = 5
READY_TIMEOUT_S = 10
POLL_INTERVAL_S = 0.1
STOP_TIMEOUT_S = 5
SESSION_INTERVAL_S = 10
# Réglages repris quand on relance un téléchargement en erreur.
RPC_MAX_REQUEST = "16M"  # Un fichier .torrent peut dépasser les 2 Mo d'origine.
RETRY_OPTIONS = (
    "dir", "out", "referer", "user-agent", "max-connection-per-server",
    "split", "max-tries", "min-split-size", "continue", "max-download-limit")
RPC_TIMEOUT_S = 10
PROC_TCP = "/proc/net/tcp"
TCP_LISTEN = "0A"
METADATA_PREFIX = "[METADATA]"

_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def magnet(info):
    """Adresse magnet équivalente à un torrent connu d'aria2, ou None."""
    digest = info.get("infoHash")
    if not digest:
        return None
    torrent = info.get("bittorrent", {})
    trackers = [address for group in torrent.get("announceList", [])
                for address in group]
    name = torrent.get("info", {}).get("name")
    shown = "&dn=" + urllib.parse.quote(name, safe="") if name else ""
    return "".join([f"magnet:?xt=urn:btih:{digest}{shown}", *(
        "&tr=" + urllib.parse.quote(address, safe="")
        for address in trackers)])


def control_path(folder, files):
    """Fichier de suivi « .aria2 » d'un torrent, ou None."""
    relative = os.path.relpath(files[0]["path"], folder)
    first = relative.split(os.sep)[0]
    if first in (os.pardir, os.curdir):
        return None
    return os.path.join(folder, f"{first}.aria2")


def already_downloaded(files):
    """Vrai si les fichiers présents ont la taille annoncée par le torrent.

    aria2 peut alors les contrôler et les compléter. Sinon, ce sont d'autres
    fichiers du même nom : il refuse, plutôt que de les écraser.
    """
    present = [file for file in files if os.path.exists(file["path"])]
    return bool(present) and all(
        os.path.getsize(file["path"]) == int(file["length"])
        for file in present)


class Aria2Error(Exception):
    """aria2c n'a pas pu démarrer."""


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((LOOPBACK, 0))
        return probe.getsockname()[1]


def _is_listening(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.3)
        return probe.connect_ex((LOOPBACK, port)) == 0


def _listener_inode(port, table):
    """Inode de la socket IPv4 à l'écoute sur le port, ou None."""
    for line in table.splitlines()[1:]:
        fields = line.split()
        if fields[3] == TCP_LISTEN and int(
                fields[1].rsplit(":", 1)[1], 16) == port:
            return fields[9]
    return None


def _open_links(folder):
    links = set()
    for name in os.listdir(folder):
        try:
            links.add(os.readlink(os.path.join(folder, name)))
        except FileNotFoundError:
            continue  # Fichier refermé entre-temps.
    return links


def owns_port(pid, port):
    """Vrai si ce processus tient le port, et non un autre arrivé avant.

    Vérifiable seulement sous Linux ; ailleurs, le port aléatoire et le
    processus encore actif servent d'indice.
    """
    if not sys.platform.startswith("linux"):
        return True
    try:
        with open(PROC_TCP, encoding="ascii") as handle:
            inode = _listener_inode(port, handle.read())
        links = _open_links(f"/proc/{pid}/fd")
    except OSError:
        return False
    return inode is not None and f"socket:[{inode}]" in links


class Aria2:
    def __init__(self, download_dir):
        self._download_dir = download_dir
        self._secret = ""
        self._port = None
        self._proc = None
        self._session = None

    def start(self, session=None):
        """« session » : fichier où aria2c garde sa liste."""
        self._session = session
        if self._start_attempts():
            return
        if session and os.path.getsize(session):
            # Une liste abîmée ne doit pas empêcher l'application d'ouvrir.
            print("[aria2] liste refusée par aria2c, mise de côté")
            state.set_aside(session)
            if self._start_attempts():
                return
        raise Aria2Error("aria2c n'a pas pu démarrer")

    def _start_attempts(self):
        if self._session:
            # aria2c exige que le fichier existe.
            os.close(os.open(self._session, os.O_WRONLY | os.O_CREAT, 0o600))
        return any(self._try_start() for _attempt in range(START_ATTEMPTS))

    def _try_start(self):
        self._secret = secrets.token_urlsafe(32)
        self._port = _free_port()
        conf = security.write_aria2_conf(self._secret)
        try:
            self._proc = subprocess.Popen(
                self._command(conf), stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                **system.NO_WINDOW)
            if self._wait_ready():
                return True
        except FileNotFoundError as err:
            raise Aria2Error(f"{ARIA2_BIN} est introuvable") from err
        except KeyboardInterrupt:
            self.stop()
            raise
        finally:
            os.remove(conf)  # aria2c l'a lu : le secret ne reste pas sur disque.
        self.stop()
        return False

    def _command(self, conf):
        return [
            ARIA2_BIN,
            f"--conf-path={conf}",
            "--enable-rpc",
            "--rpc-listen-all=false",
            f"--rpc-listen-port={self._port}",
            f"--stop-with-process={os.getpid()}",
            f"--dir={self._download_dir}",
            "--continue=true",
            "--max-connection-per-server=16",
            "--split=16",
            "--min-split-size=1M",
            "--max-overall-download-limit=0",
            f"--rpc-max-request-size={RPC_MAX_REQUEST}",
            "--seed-time=0",  # Une fois complet, un torrent n'envoie plus rien.
            *self._session_options(),
        ]

    def _session_options(self):
        if not self._session:
            return []
        return [f"--input-file={self._session}",
                f"--save-session={self._session}",
                f"--save-session-interval={SESSION_INTERVAL_S}"]

    def resume(self, gid):
        info, err = self.call("aria2.tellStatus", gid, ["files"])
        if err:
            return err
        if info["files"][0]["path"].startswith(METADATA_PREFIX):
            # Lien magnet rouvert : sans cela, il se remettrait en pause.
            _, err = self.call("aria2.changeOption", gid,
                               {"pause-metadata": "false"})
            if err:
                return err
        return self.call("aria2.unpause", gid)[1]

    def select_files(self, gid, indexes):
        """Ne garde que ces fichiers d'un torrent, puis le lance."""
        info, err = self.call("aria2.tellStatus", gid,
                              ["status", "files", "bittorrent", "dir"])
        if err:
            return err
        if info["status"] not in ("active", "waiting", "paused") \
                or not info.get("bittorrent", {}).get("info"):
            return "action impossible dans cet état"
        files = {int(file["index"]): file for file in info["files"]}
        if not set(indexes) <= set(files):
            return "fichier absent de ce torrent"
        # aria2 écrit des morceaux des fichiers voisins. Il ne les efface à la
        # fin que si aucun n'existait déjà : ce serait un fichier à garder.
        clean = not any(os.path.exists(file["path"])
                        for index, file in files.items()
                        if index not in indexes)
        control = control_path(info["dir"], info["files"])
        started = bool(control) and os.path.exists(control)
        check = not started and already_downloaded(info["files"])
        _, err = self.call("aria2.changeOption", gid, {
            "check-integrity": "true" if check else "false",
            "select-file": ",".join(map(str, indexes)),
            "bt-remove-unselected-file": "true" if clean else "false",
            "pause-metadata": "false"})
        if not err and info["status"] == "paused":
            _, err = self.call("aria2.unpause", gid)
        return err

    @staticmethod
    def remove_leftover_controls(items):
        """Un torrent pris en partie garde son « .aria2 » une fois fini."""
        for item in items:
            files = item.get("files") or []
            if item["status"] != "complete" or not item.get("bittorrent") \
                    or all(file["selected"] == "true" for file in files):
                continue
            path = control_path(item["dir"], files)
            try:
                if path and os.path.exists(path):
                    os.remove(path)
            except OSError as err:
                print(f"[aria2] fichier de suivi non effacé : {err}")

    def retry(self, gid):
        """Relance un téléchargement en erreur. Renvoie (gid, erreur)."""
        info, err = self.call("aria2.tellStatus", gid, [
            "status", "files", "infoHash", "bittorrent"])
        if err:
            return None, err
        if info["status"] not in ("error", "removed"):
            return None, "action impossible dans cet état"
        uris = list(dict.fromkeys(
            uri["uri"] for file in info["files"][:1] for uri in file["uris"]))
        link = magnet(info)
        if link:
            uris = [link]
        if not uris:
            return None, "adresse d'origine inconnue : ajoutez-la de nouveau"
        options, err = self.call("aria2.getOption", gid)
        if err:
            return None, err
        kept = {key: options[key] for key in RETRY_OPTIONS if key in options}
        new_gid, err = self.call("aria2.addUri", uris, kept)
        if err:
            return None, err
        _, err = self.call("aria2.removeDownloadResult", gid)
        if err:
            print(f"[aria2] ancienne ligne non retirée : {err}")
        return new_gid, None

    def _wait_ready(self):
        deadline = time.monotonic() + READY_TIMEOUT_S
        while time.monotonic() < deadline and self._proc.poll() is None:
            if _is_listening(self._port):
                return owns_port(self._proc.pid, self._port)
            time.sleep(POLL_INTERVAL_S)
        return False

    def stop(self):
        # Windows tue net un programme : aria2c doit d'abord écrire sa liste.
        asked = system.WINDOWS and self.call("aria2.forceShutdown")[1] is None
        proc, self._proc = self._proc, None
        if proc is None:
            return
        if not asked:
            proc.terminate()
        try:
            proc.wait(STOP_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

    def call(self, method, *params):
        """Renvoie (résultat, erreur)."""
        # Un aria2c mort a libéré son port : ne plus y envoyer le secret.
        if self._proc is None or self._proc.poll() is not None:
            return None, "aria2c est arrêté"
        payload = {"jsonrpc": "2.0", "id": 1, "method": method,
                   "params": [f"token:{self._secret}", *params]}
        request = urllib.request.Request(
            f"http://{LOOPBACK}:{self._port}/jsonrpc",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        try:
            with _opener.open(request, timeout=RPC_TIMEOUT_S) as resp:
                answer = json.load(resp)
        except urllib.error.HTTPError as err:
            answer = self._error_body(err)
        except (OSError, ValueError) as err:
            return None, str(err)
        if answer.get("error"):
            return None, answer["error"].get("message", "erreur aria2 inconnue")
        return answer.get("result"), None

    @staticmethod
    def _error_body(err):
        """aria2 décrit l'erreur dans le corps de la réponse."""
        try:
            return json.load(err)
        except ValueError:
            return {"error": {"message": str(err)}}
