"""Fenêtre principale de VideoDownloader."""
import os

from PyQt5.QtCore import QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices, QIcon, QKeySequence
from PyQt5.QtWidgets import (QAction, QActionGroup, QApplication, QHBoxLayout, QLabel,
                             QLineEdit, QMainWindow, QMessageBox, QPushButton,
                             QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

import addresses
import api
import autostart
import icons
import self_update
import windows
from antivirus_ui import AntivirusDialog, ask_about_threat
from backend_process import api_token, pending_downloads
from dialogs import (AddDialog, CategoriesDialog, EngineDialog,
                     ExtensionDialog, GrabberDialog, LimitDialog)
from downloads_table import DownloadsTable
from sidebar import Sidebar
from tasks import run_async
from torrent_files import TorrentFilesDialog
from theme import DARK, LIGHT, SYSTEM
from update_dialog import UpdateDialog

REFRESH_MS = 1000
UPDATE_CHECK_MS = 24 * 3600 * 1000
UPDATE_RETRY_MS = 10 * 60 * 1000
SEARCH_WIDTH = 220
EMPTY_LOGO_SIZE = 72
THEMES = (("Comme le système", SYSTEM),
          ("Clair", LIGHT), ("Sombre", DARK))


class MainWindow(QMainWindow):
    quit_requested = pyqtSignal()
    download_completed = pyqtSignal(str)
    update_ready = pyqtSignal(str)

    def __init__(self, backend, theme):
        super().__init__()
        self._backend = backend
        self._theme = theme
        self._icon_names = {}
        self._rows = []
        self._known_status = {}
        self._refreshing = False
        self._started = False
        self._waiting_addresses = []
        self._add_dialog = None
        self._to_choose = frozenset()  # Torrents dont on attend la liste.
        self._choosing = False
        self._postponed = frozenset()  # Menaces remises à plus tard.
        self._threats = []
        self._global_limit = 0
        self.setWindowTitle("VideoDownloader")
        self.resize(1180, 680)
        self.setMinimumSize(940, 460)
        self._table = DownloadsTable(theme)
        self._sidebar = Sidebar(theme)
        self._status = QLabel("Démarrage…")
        self.statusBar().addWidget(self._status, 1)
        self._update = {}
        self._update_button = QPushButton()
        self._update_button.setObjectName("primary")
        self._update_button.setToolTip("Installer la nouvelle version")
        self._update_button.clicked.connect(
            lambda _checked: self._open_update())
        self._update_button.hide()
        self._database_button = QPushButton("Base antivirus ancienne")
        self._database_button.setToolTip("Voir comment la mettre à jour")
        self._database_button.clicked.connect(
            lambda _checked: self._show_antivirus())
        self._database_button.hide()
        self.statusBar().addPermanentWidget(self._database_button)
        self.statusBar().addPermanentWidget(self._update_button)
        self._build_content()
        self._build_actions()
        self._update_actions()
        self._update_icons()
        theme.changed.connect(self._update_icons)
        self._timer = QTimer(self)
        self._timer.setInterval(REFRESH_MS)
        self._timer.timeout.connect(self.refresh)
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(UPDATE_CHECK_MS)
        self._update_timer.timeout.connect(self._check_update)
        self._update_timer.timeout.connect(self._check_antivirus)

    # ---- Construction ----
    def _build_content(self):
        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_empty_page())
        self._pages.addWidget(self._table)
        self._sidebar.filter_changed.connect(self._table.filter.set_statuses)
        content = QWidget()
        layout = QHBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._sidebar)
        layout.addWidget(self._pages, 1)
        self.setCentralWidget(content)
        self._table.selectionModel().selectionChanged.connect(
            lambda *_args: self._update_actions())
        self._table.doubleClicked.connect(lambda _index: self._open_file())

    def _build_empty_page(self):
        logo = QLabel()
        logo.setPixmap(icons.app_pixmap(EMPTY_LOGO_SIZE))
        title = QLabel("Aucun téléchargement")
        title.setObjectName("title")
        hint = QLabel("Ajoutez une adresse, ou utilisez l'extension du navigateur.")
        hint.setObjectName("muted")
        button = QPushButton("Ajouter un téléchargement")
        button.setObjectName("primary")
        button.clicked.connect(lambda _checked: self._show_add())
        page = QWidget()
        page.setObjectName("empty")
        layout = QVBoxLayout(page)
        layout.setSpacing(12)
        layout.addStretch(2)
        for widget in (logo, title, hint, button):
            layout.addWidget(widget, 0, Qt.AlignHCenter)
        layout.addStretch(3)
        return page

    def _action(self, text, icon_name, slot, shortcut=None):
        action = QAction(text, self)
        action.triggered.connect(lambda _checked: slot())
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
            action.setToolTip(f"{text} ({action.shortcut().toString()})")
        self._icon_names[action] = icon_name
        return action

    def _build_actions(self):
        self._add = self._action("Ajouter", "add", self._show_add, "Ctrl+N")
        self._pause = self._action(
            "Pause", "pause", lambda: self._run("pause", ("active", "waiting")))
        self._resume = self._action(
            "Reprendre", "resume", lambda: self._run("resume", ("paused",)))
        self._retry = self._action(
            "Réessayer", "retry", lambda: self._run("retry", api.RETRY_STATUSES))
        self._remove = self._action("Retirer", "remove",
                                    self._remove_selected, "Delete")
        self._scan = self._action("Analyser avec l'antivirus", "shield",
                                  self._scan_selected)
        self._threat = self._action("Traiter la menace…", "error",
                                    self._handle_selected_threat)
        self._files = self._action("Choisir les fichiers…", "files",
                                   self._choose_selected)
        self._open = self._action("Ouvrir le fichier", "file", self._open_file)
        self._folder = self._action("Dossier", "folder", self._open_folder)
        self._folder.setToolTip("Ouvrir le dossier du fichier")
        self._purge = self._action("Vider les terminés", "clean",
                                   self._purge_all)
        self._table.addActions([self._open, self._folder, self._pause,
                                self._resume, self._retry, self._files,
                                self._scan, self._threat, self._remove])
        self._build_toolbar()
        self._build_menus()

    def _build_toolbar(self):
        self._search = QLineEdit()
        self._search.setPlaceholderText("Rechercher un fichier")
        self._search.setClearButtonEnabled(True)
        self._search.setFixedWidth(SEARCH_WIDTH)
        self._search.textChanged.connect(self._table.filter.set_text)
        self._search_icon = self._search.addAction(
            QIcon(), QLineEdit.LeadingPosition)
        self._icon_names[self._search_icon] = "search"
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        toolbar = self.addToolBar("Actions")
        toolbar.setMovable(False)
        toolbar.setContextMenuPolicy(Qt.PreventContextMenu)
        toolbar.setIconSize(QSize(18, 18))
        toolbar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        toolbar.addAction(self._add)
        toolbar.widgetForAction(self._add).setObjectName("primary")
        toolbar.addSeparator()
        toolbar.addActions([self._pause, self._resume, self._retry,
                            self._remove])
        toolbar.addSeparator()
        toolbar.addActions([self._folder, self._purge])
        toolbar.addWidget(spacer)
        toolbar.addWidget(self._search)

    def _build_menus(self):
        files = self.menuBar().addMenu("&Fichier")
        files.addActions([self._add, self._purge])
        files.addSeparator()
        files.addAction(self._action("Quitter", "quit", self.close, "Ctrl+Q"))
        tools = self.menuBar().addMenu("&Outils")
        tools.addAction(self._action("Catégories…", "tag",
                                     self._show_categories))
        tools.addAction(self._action("Aspirateur de site…", "globe",
                                     self._show_grabber))
        tools.addAction(self._action("Vitesse globale…", "speed",
                                     self._show_limit))
        tools.addSeparator()
        tools.addAction(self._action(
            "Extension du navigateur…", "link",
            lambda: ExtensionDialog(api_token(), self).exec_()))
        tools.addAction(self._action("Antivirus…", "shield",
                                     self._show_antivirus))
        tools.addAction(self._action("Moteur vidéo…", "resume",
                                     lambda: EngineDialog(self).exec_()))
        tools.addSeparator()
        startup = QAction("Démarrer avec l'ordinateur", self)
        startup.setCheckable(True)
        startup.setChecked(autostart.is_enabled())
        startup.triggered.connect(self._set_autostart)
        self._startup = startup
        if not windows.ACTIVE or windows.installed():
            tools.addAction(startup)
        if addresses.can_be_default():
            tools.addAction(self._action(
                "Ouvrir les liens magnet avec VideoDownloader", "link",
                self._set_default_torrents))
        tools.addAction(self._action("Rechercher une mise à jour…", "update",
                                     self._search_update))
        view = self.menuBar().addMenu("&Affichage")
        columns = view.addMenu("Colonnes")
        columns.aboutToShow.connect(
            lambda: self._table.columns.fill_menu(columns))
        themes = view.addMenu("Thème")
        group = QActionGroup(self)
        for text, mode in THEMES:
            action = QAction(text, group)
            action.setCheckable(True)
            action.setChecked(self._theme.mode == mode)
            action.triggered.connect(
                lambda _checked, value=mode: self._theme.set_mode(value))
            themes.addAction(action)

    def _update_icons(self):
        colors = self._theme.colors
        for action, name in self._icon_names.items():
            color = "#ffffff" if action is self._add else colors["muted"]
            action.setIcon(icons.icon(name, color, colors["disabled"]))

    # ---- Actualisation ----
    def start(self):
        self._started = True
        self._timer.start()
        self.refresh()
        waiting, self._waiting_addresses = self._waiting_addresses, []
        self.open_addresses(waiting)
        self._update_timer.start()
        self._check_update()
        self._check_antivirus()

    # ---- Mise à jour ----
    def _check_update(self):
        """Discret : sans réseau, seul le journal en parle."""
        def later(message):
            print(f"[desktop] {message}")
            QTimer.singleShot(UPDATE_RETRY_MS, self._check_update)
        run_async(api.check_update, self._show_update, later)

    def _set_autostart(self, enabled):
        try:
            autostart.set_enabled(enabled)
        except OSError as err:
            self._startup.setChecked(autostart.is_enabled())
            self._show_error(f"Réglage non enregistré : {err}")

    # ---- Torrents ----
    def open_addresses(self, values):
        """Lien cliqué ailleurs : rien ne part sans l'accord de l'utilisateur."""
        if not values:
            return
        if not self._started:
            self._waiting_addresses = [*self._waiting_addresses, *values]
        elif self._add_dialog:
            self._add_dialog.add_addresses(values)
        else:
            self._show_add(values)

    def _set_default_torrents(self):
        def done(_result):
            QMessageBox.information(
                self, "Liens magnet", addresses.DEFAULT_MESSAGE)
        run_async(addresses.set_default, done, self._show_error)

    def _choose_new_torrent(self):
        """Ouvre le choix des fichiers dès que le torrent est connu."""
        if (self._choosing or not self._to_choose
                or QApplication.activeModalWidget()):
            return
        for row in self._rows:
            source = {row["gid"], row["following"]} & self._to_choose
            if not source or not row["torrent_files"]:
                continue
            self._to_choose = self._to_choose - source
            if row["status"] != "paused":
                continue
            if len(row["torrent_files"]) == 1:
                self._submit(lambda gid=row["gid"]: api.select_files(gid, [1]))
                continue
            self._choose_files(row)
            return

    def _choose_files(self, row):
        self._choosing = True
        try:
            TorrentFilesDialog(row, self).exec_()
        finally:
            self._choosing = False
        self.refresh()

    def _choose_selected(self):
        rows = self._table.selected_rows()
        if len(rows) == 1 and not self._choosing:
            self._choose_files(rows[0])

    # ---- Antivirus ----
    def _check_antivirus(self):
        def show(status):
            self._database_button.setVisible(
                status["installed"] and status["enabled"]
                and (status["outdated"] or not status["database"]))
        run_async(api.antivirus_status, show,
                  lambda message: print(f"[desktop] {message}"))

    def _show_antivirus(self):
        AntivirusDialog(self).exec_()
        self._check_antivirus()

    def _show_new_threat(self):
        if QApplication.activeModalWidget():
            return
        new = [threat for threat in self._threats
               if threat["gid"] not in self._postponed]
        if new:
            self.show()  # Même en arrière-plan : la menace doit être vue.
            self.raise_()
            self._handle_threat(new[0])

    def _handle_threat(self, threat):
        gid = threat["gid"]
        self._postponed = self._postponed | {gid}
        delete = ask_about_threat(threat, self)
        if delete is not None:
            self._submit(lambda: api.decide_threat(gid, delete))

    def _handle_selected_threat(self):
        gids = [row["gid"] for row in self._table.selected_rows()]
        for threat in self._threats:
            if threat["gid"] in gids:
                self._handle_threat(threat)
                return

    def _scan_selected(self):
        gids = [r["gid"] for r in self._table.selected_rows()
                if r["status"] == "complete" and r["scan"] != "deleted"]
        self._postponed = self._postponed - set(gids)
        self._submit(lambda: api.scan_files(gids))

    def _show_update(self, info):
        self._update = info
        self._update_button.setText(f"Installer la version {info.get('latest')}")
        self._update_button.setVisible(bool(
            info.get("file") if self._can_update() else info.get("url")))

    def _can_update(self):
        """Un serveur lancé par un autre programme bloquerait l'installation."""
        return self_update.supported() and self._backend.owned

    def _open_update(self):
        if not self._can_update():
            # Code source : rien à remplacer, il reste la page de la version.
            QDesktopServices.openUrl(QUrl(self._update["url"]))
            return
        dialog = UpdateDialog(self._update, self)
        if dialog.exec_() == UpdateDialog.Accepted:
            self._timer.stop()
            self.update_ready.emit(dialog.path)

    def _search_update(self):
        def show(info):
            self._show_update(info)
            if not info.get("url"):
                QMessageBox.information(
                    self, "Mise à jour",
                    f"Vous avez la dernière version ({info['current']}).")
            elif self._can_update() and not info.get("file"):
                QMessageBox.information(
                    self, "Mise à jour", f"La version {info['latest']} vient "
                    "de sortir, mais son fichier n'est pas encore en ligne. "
                    "Réessayez plus tard.")
            else:
                self._open_update()
        run_async(lambda: api.check_update(force=True), show, self._show_error)

    def refresh(self):
        if self._refreshing:
            return
        self._refreshing = True
        run_async(api.list_downloads, self._on_downloads, self._on_offline)

    def _on_downloads(self, downloads):
        self._refreshing = False
        self._rows = api.to_rows(downloads)
        self._table.set_rows(self._rows)
        self._sidebar.set_rows(self._rows)
        self._pages.setCurrentIndex(1 if self._rows else 0)
        self._notify_completed()
        self._update_actions()
        self._threats = downloads.get("threats", [])
        QTimer.singleShot(0, self._choose_new_torrent)
        QTimer.singleShot(0, self._show_new_threat)
        if downloads.get("aria2_error"):
            self._status.setText(
                f"aria2c ne répond pas : {downloads['aria2_error']}")
            return
        speed = sum(int(d.get("downloadSpeed") or 0)
                    for d in downloads.get("active", []))
        parts = [f"{len(downloads.get('active', []))} en cours",
                 f"{len(downloads.get('waiting', []))} en attente",
                 f"{downloads.get('scheduled', 0)} planifié(s)",
                 f"{api.format_size(speed)}/s"]
        self._status.setText("   •   ".join(parts))

    def _on_offline(self, message):
        self._refreshing = False
        self._status.setText(message)

    def _notify_completed(self):
        previous = self._known_status
        self._known_status = {r["gid"]: r["status"] for r in self._rows}
        for row in self._rows:
            if row["status"] == "complete" and previous.get(
                    row["gid"], "complete") != "complete":
                self.download_completed.emit(row["name"])

    def _update_actions(self):
        rows = self._table.selected_rows()
        statuses = {row["status"] for row in rows}
        self._pause.setEnabled(bool(statuses & {"active", "waiting"}))
        self._resume.setEnabled("paused" in statuses)
        self._retry.setEnabled(bool(statuses & set(api.RETRY_STATUSES)))
        self._remove.setEnabled(bool(rows))
        self._files.setEnabled(
            len(rows) == 1 and len(rows[0]["torrent_files"]) > 1
            and rows[0]["status"] not in api.FINISHED_STATUSES)
        self._folder.setEnabled(len(rows) == 1)
        self._open.setEnabled(
            len(rows) == 1 and statuses == {"complete"}
            and rows[0]["scan"] not in ("threat", "deleted"))
        self._scan.setEnabled(any(
            r["status"] == "complete" and r["scan"] != "deleted"
            for r in rows))
        self._threat.setEnabled(
            len(rows) == 1 and rows[0]["scan"] == "threat")
        self._purge.setEnabled(any(
            r["status"] in api.FINISHED_STATUSES for r in self._rows))

    # ---- Actions ----
    def _submit(self, func):
        run_async(func, lambda _result: self.refresh(), self._show_error)

    def _show_error(self, message):
        QMessageBox.critical(self, "VideoDownloader", message)
        self.refresh()

    def _run(self, action, statuses):
        gids = [r["gid"] for r in self._table.selected_rows()
                if r["status"] in statuses]
        self._submit(lambda: api.run_action(action, gids))

    def _remove_selected(self):
        rows = self._table.selected_rows()
        finished = [r["gid"] for r in rows
                    if r["status"] in api.FINISHED_STATUSES]
        running = [r["gid"] for r in rows if r["gid"] not in finished]
        if running and QMessageBox.question(
                self, "Retirer",
                f"Annuler {len(running)} téléchargement(s) non terminé(s) ?\n"
                "Les fichiers restent sur le disque.") != QMessageBox.Yes:
            return

        def remove():
            api.run_action("remove", running)
            api.run_action("purge", finished)
        self._submit(remove)

    def _purge_all(self):
        gids = [r["gid"] for r in self._rows
                if r["status"] in api.FINISHED_STATUSES]
        self._submit(lambda: api.run_action("purge", gids))

    def _open_path(self, path):
        if not os.path.exists(path):
            self._show_error(f"Introuvable : {path}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(path)))

    def _open_file(self):
        rows = self._table.selected_rows()
        if len(rows) != 1 or rows[0]["status"] != "complete":
            return
        scan = rows[0]["scan"]
        if scan == "threat":
            self._handle_selected_threat()
        elif scan not in api.SCAN_RUNNING or QMessageBox.question(
                self, "Analyse en cours",
                "L'antivirus n'a pas fini d'analyser ce fichier.\n"
                "Ouvrir quand même ?") == QMessageBox.Yes:
            self._open_path(rows[0]["path"])

    def _open_folder(self):
        rows = self._table.selected_rows()
        if len(rows) == 1:
            self._open_path(rows[0]["folder"])

    # ---- Boîtes de dialogue ----
    def _with_categories(self, show):
        run_async(api.list_categories, show, self._show_error)

    def _show_add(self, values=()):
        def show(categories):
            if self._add_dialog:  # Deux liens cliqués coup sur coup.
                self._add_dialog.add_addresses(values)
                return
            self._add_dialog = AddDialog(categories, self, values)
            try:
                accepted = self._add_dialog.exec_()
                torrents = self._add_dialog.torrents
            finally:
                self._add_dialog = None
            if accepted:
                self._to_choose = self._to_choose | set(torrents)
                self.refresh()
        self._with_categories(show)

    def _show_grabber(self):
        self._with_categories(
            lambda categories: GrabberDialog(categories, self).exec_())

    def _show_categories(self):
        CategoriesDialog(self).exec_()

    def _show_limit(self):
        dialog = LimitDialog(self._global_limit, self)
        if dialog.exec_():
            self._global_limit = dialog.value()
            limit = self._global_limit
            self._submit(lambda: api.set_global_limit(limit))

    # ---- Fermeture ----
    def closeEvent(self, event):
        pending = pending_downloads() if self._backend.owned else 0
        choice = "quit" if pending == 0 else self._ask_close(pending)
        if choice == "quit":
            self._timer.stop()
            event.accept()
            self.quit_requested.emit()
            return
        event.ignore()
        if choice == "background":
            self.hide()

    def _ask_close(self, pending):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Quitter VideoDownloader")
        box.setText("Des téléchargements sont peut-être en cours"
                    if pending is None
                    else f"Téléchargements non terminés : {pending}")
        box.setInformativeText(
            "En arrière-plan, ils continuent : cliquez sur l'icône "
            "VideoDownloader pour rouvrir la fenêtre.\nSi vous quittez, ils "
            "reprendront à la prochaine ouverture, sauf les téléchargements "
            "planifiés, qui seront oubliés.")
        box.addButton("Annuler", QMessageBox.RejectRole)
        leave = box.addButton("Quitter", QMessageBox.DestructiveRole)
        background = box.addButton("Continuer en arrière-plan",
                                   QMessageBox.AcceptRole)
        box.setDefaultButton(background)
        box.exec_()
        return {leave: "quit", background: "background"}.get(
            box.clickedButton(), "cancel")
