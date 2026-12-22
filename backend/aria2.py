"""Processus aria2c privé : port libre et secret neuf à chaque démarrage."""
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import security

ARIA2_BIN = os.environ.get("ARIA2_BIN", "aria2c")
LOOPBACK = "127.0.0.1"
START_ATTEMPTS = 5
READY_TIMEOUT_S = 10
POLL_INTERVAL_S = 0.1
STOP_TIMEOUT_S = 5
RPC_TIMEOUT_S = 10
PROC_TCP = "/proc/net/tcp"
TCP_LISTEN = "0A"

_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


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

    def start(self):
        for _attempt in range(START_ATTEMPTS):
            if self._try_start():
                return
        raise Aria2Error("aria2c n'a pas pu démarrer")

    def _try_start(self):
        self._secret = secrets.token_urlsafe(32)
        self._port = _free_port()
        conf = security.write_aria2_conf(self._secret)
        try:
            self._proc = subprocess.Popen(
                self._command(conf), stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
        ]

    def _wait_ready(self):
        deadline = time.monotonic() + READY_TIMEOUT_S
        while time.monotonic() < deadline and self._proc.poll() is None:
            if _is_listening(self._port):
                return owns_port(self._proc.pid, self._port)
            time.sleep(POLL_INTERVAL_S)
        return False

    def stop(self):
        proc, self._proc = self._proc, None
        if proc is None:
            return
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
