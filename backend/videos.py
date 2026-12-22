"""Vidéos de sites (YouTube, etc.) : file d'attente autour de yt-dlp.

Les téléchargements sont décrits comme ceux d'aria2, pour que l'application et
la page web les affichent sans les distinguer.
"""
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import threading

import engine
import errors
import state
import validation

MAX_RUNNING = 3
STOP_TIMEOUT_S = 5
MAX_ERROR_LENGTH = 400
MAX_FINISHED_KEPT = 200
QUALITIES = ("best", "2160", "1440", "1080", "720", "480", "360", "audio")
# La hauteur évite de confondre deux qualités de la même vidéo.
NAME_TEMPLATE = "%(title).150B [%(id)s]%(height& {}p|)s.%(ext)s"
INFO, PROGRESS, FILE = "VD-INFO ", "VD-PROGRESS ", "VD-FILE "
RUNNING, FINISHED = ("active", "waiting"), ("complete", "error", "removed")
VIDEO_PAGES = re.compile(
    r"https?://(?:[\w-]+\.)*(?:"
    r"youtube\.com/(?:watch\?|shorts/|live/|embed/)|youtu\.be/[\w-]"
    r"|vimeo\.com/(?:video/)?\d|dailymotion\.com/(?:embed/)?video/|dai\.ly/\w"
    r"|tiktok\.com/@[^/]+/video/|(?:twitter|x)\.com/[^/]+/status/\d"
    r"|instagram\.com/(?:reels?|p|tv)/|twitch\.tv/(?:videos/\d|[^/]+/clip/)"
    r"|facebook\.com/(?:watch|reel/|[^/]+/videos/)|fb\.watch/\w)", re.I)
STREAMS = re.compile(r"https?://[^?#]+\.(?:m3u8|mpd)(?:[?#]|$)", re.I)


def needs_engine(url):
    """Vrai si l'adresse n'est pas un fichier qu'aria2 peut télécharger."""
    return bool(VIDEO_PAGES.match(url) or STREAMS.match(url))


def _format_options(quality):
    if not shutil.which("ffmpeg"):
        # Sans ffmpeg, image et son séparés ne peuvent pas être réunis.
        single = "ba[ext=m4a]/ba/b" if quality == "audio" else "b"
        limit = [] if quality in ("best", "audio") else ["-S", f"res:{quality}"]
        return ["-f", single, *limit]
    if quality == "audio":
        return ["-f", "ba/b", "-x", "--audio-format", "m4a"]
    size = "res" if quality == "best" else f"res:{quality}"
    return ["-f", "bv*+ba/b", "-S", f"{size},vcodec:h264,acodec:m4a",
            "--merge-output-format", "mp4/mkv"]


def _rate_options(*limits):
    """La plus basse des limites ; « 0 » signifie sans limite."""
    units = {"K": 1024, "M": 1024 * 1024}
    values = [int(text.rstrip("KM")) * units.get(text[-1], 1)
              for text in limits if text]
    positive = [value for value in values if value]
    return ["--limit-rate", str(min(positive))] if positive else []


def _integer(value):
    return int(value) if isinstance(value, (int, float)) else 0


class _Job:
    """Un téléchargement : la page d'abord, puis les flux repérés."""

    def __init__(self, url, quality, folder, limit, referer="", streams=(),
                 title=""):
        self.id = "v" + secrets.token_hex(8)[:15]
        self.url, self.quality = url, quality
        self.folder, self.limit = folder, limit
        self.page_title = title
        self.sources = ((url, referer), *streams)
        self.current = 0
        self.status = "waiting"
        self.title, self.path, self.error = "", "", ""
        self.total = self.done = self.speed = 0
        self.expected = 0  # Taille annoncée avant le téléchargement.
        self.previous_parts = self.part_done = 0
        self.process = None

    def to_dict(self):
        """Ce qu'il faut pour retrouver la ligne à la prochaine ouverture."""
        return {
            "id": self.id, "url": self.url, "quality": self.quality,
            "folder": self.folder, "limit": self.limit,
            "page_title": self.page_title,
            "sources": [list(source) for source in self.sources],
            "current": self.current, "title": self.title, "path": self.path,
            "error": self.error, "total": self.total, "done": self.done,
            # Interrompu par la fermeture : il reprendra.
            "status": "waiting" if self.status == "active" else self.status,
        }

    @classmethod
    def from_dict(cls, data):
        """Lève une erreur si la ligne enregistrée n'est pas valable."""
        sources = [(validation.url(address, validation.SITE_SCHEMES),
                    validation.referer(referer))
                   for address, referer in data["sources"]]
        if not validation.is_video_id(data["id"]) or not os.path.isabs(
                data["folder"]):
            raise ValueError("ligne invalide")
        job = cls(sources[0][0],
                  validation.choice(data["quality"], QUALITIES, "qualité"),
                  data["folder"], validation.limit(data["limit"]),
                  referer=sources[0][1], streams=sources[1:],
                  title=validation.title(data["page_title"]))
        job.id = data["id"]
        job.current = validation.integer(
            data["current"], "flux", 0, len(sources) - 1)
        job.status = validation.choice(
            data["status"], ("waiting", "paused", *FINISHED), "état")
        job.title, job.path = str(data["title"]), str(data["path"])
        job.error = str(data["error"])
        job.total, job.done = _integer(data["total"]), _integer(data["done"])
        return job

    def read(self, line):
        """Interprète une ligne écrite par yt-dlp."""
        try:
            if line.startswith(INFO):
                info = json.loads(line[len(INFO):])
                self.title = (self.page_title if self._is_stream() else ""
                              ) or str(info.get("title") or "")
                self.total = self.expected = _integer(
                    info.get("filesize_approx"))
            elif line.startswith(PROGRESS):
                self._progress(json.loads(line[len(PROGRESS):]))
            elif line.startswith(FILE):
                self.path = str(json.loads(line[len(FILE):]))
            elif line.startswith("ERROR:"):
                self.error = line[len("ERROR:"):].strip()[:MAX_ERROR_LENGTH]
        except ValueError:
            print(f"[videos] ligne illisible : {line[:80]}")

    def _progress(self, progress):
        done = _integer(progress.get("downloaded_bytes"))
        if done < self.part_done:  # Image puis son : deux fichiers à la suite.
            self.previous_parts += self.part_done
        self.part_done = done
        self.done = self.previous_parts + done
        self.speed = _integer(progress.get("speed"))
        part = _integer(progress.get("total_bytes")
                        or progress.get("total_bytes_estimate"))
        if part and done >= part:
            self.speed = 0  # Tout est reçu : il reste l'assemblage.
        if self.done <= self.expected:
            return
        # Flux découpé : yt-dlp affine son estimation à chaque morceau.
        self.total = self.previous_parts + max(part, done) if part else 0

    def restart(self):
        self.status, self.error = "waiting", ""
        self.done = self.previous_parts = self.part_done = 0

    def retry(self):
        """Repart de la page : l'adresse d'un flux a pu expirer."""
        self.current = 0
        self.path = ""
        self.restart()

    def finish(self, code):
        self.process, self.speed = None, 0
        if self.status != "active":
            return  # Mis en pause ou annulé par l'utilisateur.
        if code == 0 and self.path and os.path.isfile(self.path):
            self.status = "complete"
            self.done = self.total = os.path.getsize(self.path)
            return
        cause = self.error or "aucune vidéo à cette adresse"
        print(f"[videos] échec : {errors.without_query(self.source[0])} : "
              f"{errors.without_query(cause)}")
        if self.current + 1 < len(self.sources):
            self.current += 1
            self.restart()
            return
        self.status, self.error = "error", errors.explain(cause)

    @property
    def source(self):
        return self.sources[self.current]

    def _is_stream(self):
        return bool(self.current or STREAMS.match(self.source[0]))

    def name_template(self):
        """Un flux n'a souvent pas de titre : on prend celui de la page."""
        if not self._is_stream() or not self.page_title:
            return NAME_TEMPLATE
        # Sans la fin de l'adresse, qui change à chaque lecture.
        address = self.source[0].split("?")[0].encode("utf-8")
        mark = hashlib.sha256(address).hexdigest()[:8]
        title = self.page_title.replace("$", " ").replace("~", " ")
        title = title.strip().replace("%", "%%")
        return f"{title} [{mark}]%(height& {{}}p|)s.%(ext)s"

    def describe(self):
        name = self.title.replace("/", "-") or self.url
        shown = os.path.join(self.folder, name) if self.title else ""
        return {
            "gid": self.id, "status": self.status, "dir": self.folder,
            "totalLength": str(self.total), "completedLength": str(self.done),
            "downloadSpeed": str(self.speed), "uploadSpeed": "0",
            "errorMessage": self.error,
            "files": [{"path": self.path or shown,
                       "uris": [{"uri": self.url}]}],
        }


class Videos:
    def __init__(self):
        self._jobs = {}
        self._lock = threading.RLock()
        self._closed = False
        self._path = None  # Sans fichier, rien n'est enregistré.
        self.global_limit = "0"

    def restore(self, path):
        """Relit la liste enregistrée et relance ce qui était en cours."""
        saved = state.read(path)
        jobs = {}
        for data in saved if isinstance(saved, list) else []:
            try:
                job = _Job.from_dict(data)
            except (KeyError, TypeError, ValueError,
                    validation.InvalidInput) as err:
                print(f"[videos] ligne enregistrée ignorée : {err!r}")
                continue
            jobs = {**jobs, job.id: job}
        with self._lock:
            self._path = path
            self._jobs = {**jobs, **self._jobs}
            self._start_next()
            self._save()

    def _save(self):
        if self._path is None or self._closed:
            return
        jobs = list(self._jobs.values())
        old = [job.id for job in jobs
               if job.status in FINISHED][:-MAX_FINISHED_KEPT]
        state.write(self._path,
                    [job.to_dict() for job in jobs if job.id not in old])

    def add(self, url, quality, folder, limit="0", **origin):
        engine.command()  # Échoue tout de suite si le moteur est absent.
        job = _Job(url, quality, folder, limit, **origin)
        with self._lock:
            self._jobs = {**self._jobs, job.id: job}
            self._start_next()
            self._save()
        return job.id

    def _start_next(self):
        running = sum(job.process is not None for job in self._jobs.values())
        for job in self._jobs.values():
            if self._closed or running >= MAX_RUNNING:
                return
            if job.status == "waiting" and job.process is None:
                self._start(job)
                running += 1

    def _command(self, job):
        address, referer = job.source
        return [
            *engine.command(), "--js-runtimes", "node", "--no-playlist",
            *(["--extractor-args", "generic:impersonate"]
              if engine.is_complete() else []),
            *(["--add-headers", f"Referer:{referer}"] if referer else []),
            "--quiet", "--no-warnings", "--no-simulate", "--progress",
            "--newline", "--continue", "--no-overwrites", "--no-mtime",
            "--progress-template", "download:" + PROGRESS
            + "%(progress.{downloaded_bytes,speed,total_bytes,"
            + "total_bytes_estimate})j",
            "--print", "before_dl:" + INFO + "%(.{title,filesize_approx})j",
            "--print", "after_move:" + FILE + "%(filepath)j",
            *_format_options(job.quality),
            *_rate_options(job.limit, self.global_limit),
            "--paths", job.folder, "--output", job.name_template(), "--",
            address]

    def _start(self, job):
        try:
            job.process = subprocess.Popen(
                self._command(job), stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                encoding="utf-8", errors="replace",
                start_new_session=os.name == "posix")
        except (OSError, engine.EngineError) as err:
            job.status, job.error = "error", errors.explain(str(err))
            return
        job.status = "active"
        threading.Thread(target=self._follow, args=(job, job.process),
                         daemon=True).start()

    def _follow(self, job, process):
        with process.stdout:
            for line in process.stdout:
                with self._lock:
                    job.read(line.strip())
                    if line.startswith(INFO):
                        self._save()
        code = process.wait()
        with self._lock:
            if self._closed:
                return  # Déjà enregistré, avant l'arrêt.
            job.finish(code)
            self._start_next()
            self._save()

    @staticmethod
    def _signal(process, force=False):
        """Arrête aussi ffmpeg, lancé par yt-dlp dans le même groupe."""
        try:
            if os.name == "posix":
                os.killpg(process.pid,
                          signal.SIGKILL if force else signal.SIGTERM)
            elif force:
                process.kill()
            else:
                process.terminate()
        except ProcessLookupError:
            return

    def run_action(self, identifier, action):
        """Renvoie un message d'erreur, ou None."""
        with self._lock:
            job = self._jobs.get(identifier)
            if job is None:
                return "téléchargement introuvable"
            if action == "pause" and job.status in RUNNING:
                self._halt(job, "paused")
            elif action in ("resume", "start") and job.status == "paused":
                job.restart()
                self._start_next()
            elif action == "retry" and job.status in ("error", "removed"):
                job.retry()
                self._start_next()
            elif action in ("remove", "force-remove") \
                    and job.status not in FINISHED:
                self._halt(job, "removed")
            elif action == "purge" and job.status in FINISHED:
                self._jobs = {key: value for key, value in self._jobs.items()
                              if key != identifier}
            else:
                return "action impossible dans cet état"
            self._save()
        return None

    def _halt(self, job, status):
        job.status = status
        if job.process:
            self._signal(job.process)

    def describe(self):
        """Même découpage qu'aria2 : en cours, en attente, arrêtés."""
        with self._lock:
            items = [job.describe() for job in self._jobs.values()]
        groups = {"active": ("active",), "waiting": ("waiting", "paused"),
                  "stopped": FINISHED}
        return {name: [item for item in items if item["status"] in statuses]
                for name, statuses in groups.items()}

    def find(self, identifier):
        with self._lock:
            job = self._jobs.get(identifier)
            return job.describe() if job else None

    def stop(self):
        with self._lock:
            self._save()
            self._closed = True
            running = [job.process for job in self._jobs.values()
                       if job.process]
        for process in running:
            self._signal(process)
        for process in running:
            try:
                process.wait(STOP_TIMEOUT_S)
            except subprocess.TimeoutExpired:
                self._signal(process, force=True)
