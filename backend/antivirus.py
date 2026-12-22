"""Analyse des fichiers téléchargés, l'un après l'autre, en arrière-plan."""
import os
import subprocess
import threading

import clamav
import state
from clamav import CLEAN, FAILED, INCOMPLETE, THREAT

PENDING, SCANNING = "pending", "scanning"
KEPT, DELETED = "kept", "deleted"
STATUSES = (PENDING, SCANNING, CLEAN, THREAT, INCOMPLETE, FAILED, KEPT, DELETED)
UNFINISHED = (PENDING, SCANNING)
GROUP_SIZE = 200  # Charger la base prend 10 s : autant grouper les fichiers.
GROUP_DELAY_S = 1
STOP_TIMEOUT_S = 5
# Du plus grave au moins grave, pour un torrent de plusieurs fichiers.
SEVERITY = (THREAT, FAILED, INCOMPLETE, CLEAN)


def _paths(item):
    return [file["path"] for file in item.get("files") or []
            if file.get("selected", "true") == "true" and file.get("path")]


def _name(item):
    torrent = (item.get("bittorrent") or {}).get("info", {}).get("name")
    return torrent or os.path.basename((_paths(item) or [""])[0])


def _entry(item):
    return {"status": PENDING, "detail": "", "name": _name(item),
            "paths": _paths(item), "infected": []}


def _valid(entry):
    return (isinstance(entry, dict) and entry.get("status") in STATUSES
            and all(isinstance(entry.get(key), str)
                    for key in ("detail", "name"))
            and all(isinstance(entry.get(key), list) and all(
                isinstance(path, str) and os.path.isabs(path)
                for path in entry[key]) for key in ("paths", "infected")))


class Antivirus:
    def __init__(self):
        self._changed = threading.Condition(threading.RLock())
        self._path = None
        self._enabled = True
        self._entries = {}
        self._ignored = frozenset()  # Déjà finis avant cette fonction.
        self._process = None
        self._closed = False

    # ---- Démarrage et arrêt ----
    def start(self, path, finished=()):
        """« finished » : lignes déjà terminées, à ne pas analyser d'office."""
        saved = state.read(path)
        saved = saved if isinstance(saved, dict) else {}
        entries = saved.get("entries")
        with self._changed:
            self._path = path
            self._enabled = saved.get("enabled") is not False
            self._entries = {
                gid: {**entry, "status": PENDING}
                if entry["status"] == SCANNING else entry
                for gid, entry in (entries if isinstance(entries, dict)
                                   else {}).items() if _valid(entry)}
            self._ignored = frozenset(finished) - set(self._entries)
        threading.Thread(target=self._work, daemon=True).start()

    def stop(self):
        with self._changed:
            self._save()
            self._closed = True
            self._changed.notify_all()
            process = self._process
        self._kill(process)

    @staticmethod
    def _kill(process):
        if process is None:
            return
        process.kill()
        try:
            process.wait(STOP_TIMEOUT_S)
        except subprocess.TimeoutExpired as err:
            print(f"[antivirus] arrêt incomplet : {err}")

    def _save(self):
        if self._path and not self._closed:
            state.write(self._path, {"enabled": self._enabled,
                                     "entries": self._entries})

    # ---- Suivi des téléchargements ----
    def observe(self, items):
        """Met en file les téléchargements qui viennent de finir."""
        done = {item["gid"]: item for item in items
                if item["status"] == "complete"}
        with self._changed:
            active = self._enabled and clamav.program() is not None
            new = {gid: _entry(item) for gid, item in done.items()
                   if active and gid not in self._entries
                   and gid not in self._ignored and _paths(item)}
            # Une menace reste signalée même si sa ligne a été retirée.
            kept = {gid: entry for gid, entry in self._entries.items()
                    if gid in done or entry["status"] in (*UNFINISHED, THREAT)}
            if new or len(kept) != len(self._entries):
                self._entries = {**kept, **new}
                self._save()
                self._changed.notify_all()

    def describe(self, gid):
        with self._changed:
            entry = self._entries.get(gid)
            return entry and {key: entry[key] for key in ("status", "detail")}

    def threats(self):
        with self._changed:
            return [{"gid": gid, "name": entry["name"],
                     "detail": entry["detail"], "paths": entry["infected"]}
                    for gid, entry in self._entries.items()
                    if entry["status"] == THREAT]

    # ---- Réglages et décisions ----
    def status(self):
        date = clamav.database_date() if clamav.program() else None
        return {"installed": clamav.program() is not None,
                "enabled": self._enabled,
                "database": date and date.date().isoformat(),
                "outdated": bool(date) and clamav.is_outdated(date)}

    def set_enabled(self, enabled):
        with self._changed:
            self._enabled = enabled
            process = None if enabled else self._process
            if not enabled:
                self._entries = {
                    gid: entry for gid, entry in self._entries.items()
                    if entry["status"] not in UNFINISHED}
            self._save()
        self._kill(process)

    def scan(self, item):
        """Analyse demandée par l'utilisateur. Renvoie une erreur, ou None."""
        if clamav.program() is None:
            return "ClamAV n'est pas installé"
        if item is None or item["status"] != "complete" or not _paths(item):
            return "seul un téléchargement terminé peut être analysé"
        with self._changed:
            current = self._entries.get(item["gid"])
            if current and current["status"] in UNFINISHED:
                return None
            self._entries = {**self._entries, item["gid"]: _entry(item)}
            self._save()
            self._changed.notify_all()
        return None

    def decide(self, gid, delete):
        """Supprime ou garde un fichier signalé. Renvoie une erreur, ou None."""
        with self._changed:
            entry = self._entries.get(gid)
            if not entry or entry["status"] != THREAT:
                return "aucune menace à traiter ici"
            if delete:
                for path in entry["infected"]:
                    try:
                        os.remove(path)
                    except FileNotFoundError:
                        continue  # Déjà supprimé à la main.
                    except OSError as err:
                        return f"suppression impossible : {err}"
            self._update(gid, DELETED if delete else KEPT, entry["detail"])
        return None

    def _update(self, gid, status, detail="", infected=None):
        with self._changed:
            entry = self._entries.get(gid)
            if entry is None:
                return  # Antivirus coupé entre-temps.
            self._entries = {**self._entries, gid: {
                **entry, "status": status, "detail": detail,
                "infected": entry["infected"] if infected is None
                else infected}}
            self._save()

    # ---- Travail en arrière-plan ----
    def _work(self):
        while True:
            with self._changed:
                while not self._closed and not self._pending():
                    self._changed.wait()
                if self._closed:
                    return
                # Laisse arriver les fichiers finis au même moment.
                self._changed.wait(GROUP_DELAY_S)
                group = self._next_group()
                for gid in group:
                    self._update(gid, SCANNING)
            try:
                self._scan_group(group)
            except OSError as err:
                print(f"[antivirus] analyse impossible : {err}")
                for gid in group:
                    self._update(gid, FAILED, "ClamAV n'a pas pu démarrer")

    def _pending(self):
        return {gid: entry["paths"] for gid, entry in self._entries.items()
                if entry["status"] == PENDING}

    def _next_group(self):
        group, count = {}, 0
        for gid, paths in self._pending().items():
            if group and count + len(paths) > GROUP_SIZE:
                break
            group, count = {**group, gid: paths}, count + len(paths)
        return group

    def _scan_group(self, group):
        blocked = {path: cause for paths in group.values() for path in paths
                   if (cause := clamav.unreadable(path))}
        readable = [path for paths in group.values() for path in paths
                    if path not in blocked]
        results = {**blocked, **self._scan_files(readable)}
        for gid, paths in group.items():
            if self._cancelled(gid):
                continue
            found = [results.get(path, (FAILED, "analyse interrompue"))
                     for path in paths]
            status, detail = min(
                found, key=lambda result: SEVERITY.index(result[0]))
            self._update(gid, status, detail, [
                path for path, result in zip(paths, found)
                if result[0] == THREAT])

    def _cancelled(self, gid):
        with self._changed:
            return self._closed or gid not in self._entries

    def _scan_files(self, paths):
        """Tout d'un coup ; un par un seulement si le groupe pose problème.

        Un nom de fichier vient d'Internet et pourrait imiter une ligne de
        résultat : on se fie au code de sortie, jamais au nom affiché.
        """
        results = {}
        for first in range(0, len(paths), GROUP_SIZE):
            part = paths[first:first + GROUP_SIZE]
            code, output = self._run(part)
            if code is None:
                return results
            if code == 0 or len(part) == 1:
                result = clamav.verdict(code, output)
                results = {**results, **{path: result for path in part}}
                continue
            middle = len(part) // 2
            results = {**results, **self._scan_files(part[:middle]),
                       **self._scan_files(part[middle:])}
        return results

    def _run(self, paths):
        """Renvoie (code, texte) ; code None si l'analyse est annulée."""
        with self._changed:
            if self._closed or not any(
                    entry["status"] == SCANNING
                    for entry in self._entries.values()):
                return None, ""
            process = self._process = clamav.start(paths)
        output, _ = process.communicate()
        with self._changed:
            self._process = None
        return process.returncode, output
