"""Boîtes de dialogue : ajout, catégories, aspirateur de site, limite."""
from PyQt5.QtCore import QDateTime, Qt
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDateTimeEdit, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout)

import api
import extension_install
import windows
from tasks import run_async

MAX_LIMIT_KB = 10_000_000
DEFAULT_TRIES = 5


def make_spin(minimum, maximum, value):
    spin = QSpinBox()
    spin.setRange(minimum, maximum)
    spin.setValue(value)
    return spin


def make_limit_spin(value=0):
    spin = make_spin(0, MAX_LIMIT_KB, value)
    spin.setSuffix(" Ko/s")
    spin.setSpecialValueText("Illimitée")
    spin.setSingleStep(100)
    return spin


def make_form(parent=None):
    form = QFormLayout(parent)
    form.setVerticalSpacing(10)
    form.setHorizontalSpacing(14)
    if parent is not None:
        form.setContentsMargins(20, 20, 20, 16)
    return form


def make_buttons(dialog, ok_text, on_ok):
    buttons = QDialogButtonBox()
    accept = buttons.addButton(ok_text, QDialogButtonBox.AcceptRole)
    accept.setObjectName("primary")
    cancel = buttons.addButton("Annuler", QDialogButtonBox.RejectRole)
    cancel.setAutoDefault(False)
    buttons.accepted.connect(on_ok)
    buttons.rejected.connect(dialog.reject)
    accept.setDefault(True)
    return buttons, accept


class AddDialog(QDialog):
    def __init__(self, categories, parent=None, addresses=()):
        super().__init__(parent)
        self._categories = categories
        self.torrents = []  # Fichiers à choisir une fois le torrent connu.
        self.setWindowTitle("Nouveau téléchargement")
        self.setMinimumWidth(560)
        self._urls = QPlainTextEdit(
            "\n".join(addresses) or self._clipboard_urls())
        self._urls.setPlaceholderText(
            "https://exemple.com/fichier.mp4\nmagnet:?xt=urn:btih:…")
        self._urls.setFixedHeight(100)
        self._urls.textChanged.connect(self._update_out)
        self._out = QLineEdit()
        self._category = QComboBox()
        self._category.addItems(list(categories))
        self._connections = make_spin(1, api.MAX_CONNECTIONS,
                                      api.MAX_CONNECTIONS)
        self._limit = make_limit_spin()
        self._tries = make_spin(1, 100, DEFAULT_TRIES)
        self._resume = QCheckBox("Reprendre si le téléchargement est interrompu")
        self._resume.setChecked(True)
        self._later = QCheckBox("Démarrer le")
        self._when = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self._when.setCalendarPopup(True)
        self._when.setDisplayFormat("dd/MM/yyyy HH:mm")
        self._when.setEnabled(False)
        self._later.toggled.connect(self._when.setEnabled)
        buttons, self._accept = make_buttons(self, "Télécharger", self._submit)
        self._build_form(buttons)
        self._update_out()

    def _build_form(self, buttons):
        schedule = QHBoxLayout()
        schedule.addWidget(self._later)
        schedule.addWidget(self._when, 1)
        form = make_form(self)
        form.addRow("Adresses (une par ligne)", self._urls)
        torrent = QPushButton("Ouvrir un fichier torrent…")
        torrent.setAutoDefault(False)
        torrent.clicked.connect(lambda _checked: self._pick_torrents())
        form.addRow("", torrent)
        form.addRow("Nom du fichier", self._out)
        form.addRow("Catégorie", self._category)
        form.addRow("Connexions", self._connections)
        form.addRow("Vitesse maximale", self._limit)
        form.addRow("Essais", self._tries)
        form.addRow("", self._resume)
        form.addRow("", schedule)
        form.addRow(buttons)

    @staticmethod
    def _clipboard_urls():
        text = QApplication.clipboard().text()
        valid, rejected = api.parse_urls(text)
        return "\n".join(valid) if valid and not rejected else ""

    def _pick_torrents(self):
        paths, _filter = QFileDialog.getOpenFileNames(
            self, "Ouvrir un fichier torrent", "", "Torrents (*.torrent)")
        self.add_addresses(paths)

    def add_addresses(self, addresses):
        lines = [self._urls.toPlainText().strip(), *addresses]
        self._urls.setPlainText("\n".join(filter(None, lines)))

    def _update_out(self):
        single = len(api.parse_urls(self._urls.toPlainText())[0]) <= 1
        self._out.setEnabled(single)
        self._out.setPlaceholderText(
            "Automatique" if single else "Automatique (plusieurs adresses)")

    def payloads(self):
        urls, _rejected = api.parse_urls(self._urls.toPlainText())
        name = self._category.currentText()
        limit = (self._limit.value()
                 or api.category_limit_kb(self._categories.get(name, {})))
        when = (self._when.dateTime().toString("yyyy-MM-ddTHH:mm:ss")
                if self._later.isChecked() else None)
        return api.build_payloads(
            urls, name, limit, self._connections.value(), self._tries.value(),
            self._resume.isChecked(), self._out.text().strip(), when)

    def _submit(self):
        valid, rejected = api.parse_urls(self._urls.toPlainText())
        if rejected or not valid:
            QMessageBox.warning(
                self, "Adresse invalide",
                "\n".join(rejected) or "Indiquez au moins une adresse.")
            return
        self._accept.setEnabled(False)
        payloads = self.payloads()
        run_async(lambda: api.add_downloads(payloads), self._on_added,
                  self._on_failed)

    def _on_added(self, torrents):
        self.torrents = torrents
        self.accept()

    def _on_failed(self, message):
        self._accept.setEnabled(True)
        QMessageBox.critical(self, "Ajout impossible", message)


class CategoriesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Catégories")
        self.resize(680, 460)
        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(
            ["Nom", "Dossier", "Vitesse maximale"])
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.setShowGrid(False)
        self._table.verticalHeader().hide()
        self._table.horizontalHeader().setDefaultAlignment(
            Qt.AlignLeft | Qt.AlignVCenter)
        self._table.horizontalHeader().setSectionResizeMode(
            1, self._table.horizontalHeader().Stretch)
        self._table.setColumnWidth(2, 170)
        self._table.setFocusPolicy(Qt.NoFocus)
        self._name = QLineEdit()
        self._path = QLineEdit()
        self._path.setPlaceholderText("Automatique")
        self._limit = make_limit_spin()
        self._build_layout()
        self.reload()

    def _build_layout(self):
        browse = QPushButton("Parcourir…")
        browse.clicked.connect(self._browse)
        create = QPushButton("Créer")
        create.setObjectName("primary")
        browse.setAutoDefault(False)
        create.setAutoDefault(False)
        create.clicked.connect(self._create)
        folder = QHBoxLayout()
        folder.addWidget(self._path, 1)
        folder.addWidget(browse)
        form = make_form()
        form.addRow("Nom", self._name)
        form.addRow("Dossier", folder)
        form.addRow("Vitesse maximale", self._limit)
        form.addRow("", create)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(self._table, 1)
        layout.addWidget(QLabel("<b>Nouvelle catégorie</b>"))
        layout.addLayout(form)

    def reload(self):
        run_async(api.list_categories, self._show, self._on_failed)

    def _show(self, categories):
        self._table.setRowCount(len(categories))
        for number, (name, category) in enumerate(categories.items()):
            limit = api.category_limit_kb(category)
            values = (name, category.get("path", ""),
                      f"{limit} Ko/s" if limit else "Illimitée")
            for column, value in enumerate(values):
                self._table.setItem(number, column, QTableWidgetItem(value))

    def _browse(self):
        path = QFileDialog.getExistingDirectory(self, "Dossier de la catégorie")
        if path:
            self._path.setText(path)

    def _create(self):
        name = self._name.text().strip()
        if not name or "/" in name:
            QMessageBox.warning(self, "Nom invalide",
                                "Indiquez un nom sans le caractère « / ».")
            return
        path, limit = self._path.text().strip(), self._limit.value()
        run_async(lambda: api.add_category(name, path, limit),
                  self._on_created, self._on_failed)

    def _on_created(self, _result):
        self._name.clear()
        self._path.clear()
        self._limit.setValue(0)
        self.reload()

    def _on_failed(self, message):
        QMessageBox.critical(self, "Catégories", message)


class GrabberDialog(QDialog):
    def __init__(self, categories, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Aspirateur de site")
        self.setMinimumWidth(480)
        self._url = QLineEdit()
        self._url.setPlaceholderText("https://exemple.com/")
        self._category = QComboBox()
        self._category.addItems(list(categories))
        self._depth = make_spin(1, 5, 2)
        self._max_files = make_spin(1, 1000, 100)
        self._state = QLabel()
        self._state.setWordWrap(True)
        buttons, self._accept = make_buttons(self, "Aspirer", self._submit)
        form = make_form(self)
        form.addRow("Adresse du site", self._url)
        form.addRow("Catégorie", self._category)
        form.addRow("Profondeur", self._depth)
        form.addRow("Fichiers au maximum", self._max_files)
        form.addRow(self._state)
        form.addRow(buttons)

    def _submit(self):
        url = self._url.text().strip()
        if not url.lower().startswith(("http://", "https://")):
            QMessageBox.warning(self, "Adresse invalide",
                                "L'adresse doit commencer par http:// ou https://.")
            return
        args = (url, self._depth.value(), self._max_files.value(),
                self._category.currentText())
        self._accept.setEnabled(False)
        self._state.setText("Exploration du site en cours…")
        run_async(lambda: api.grab_site(*args), self._on_done, self._on_failed)

    def _on_done(self, result):
        self._accept.setEnabled(True)
        self._state.setText(f"{result['queued']} fichier(s) ajouté(s), "
                            f"{result['visited']} page(s) visitée(s).")

    def _on_failed(self, message):
        self._accept.setEnabled(True)
        self._state.clear()
        QMessageBox.critical(self, "Aspirateur de site", message)


FFMPEG_ADVICE = (
    "Dans un terminal : <code>winget install Gyan.FFmpeg</code>, puis "
    "rouvrez l'application." if windows.ACTIVE
    else "Installez le paquet <b>ffmpeg</b>.")


def _chrome_message():
    if windows.ACTIVE:
        return ("ouvrez <b>chrome://extensions</b> (ou <b>edge://extensions"
                "</b>), activez le <b>Mode développeur</b>, cliquez sur "
                "<b>Charger l'extension non empaquetée</b> et choisissez le "
                f"dossier :<br><code>{extension_install.SOURCE_DIR}</code>")
    if not extension_install.chrome_found():
        return "Chrome n'est pas installé."
    if extension_install.chrome_declared():
        return ("Fermez toutes les fenêtres de Chrome, puis rouvrez-le. S'il "
                "signale une nouvelle extension, cliquez sur <b>Activer</b>.")
    return ("L'extension n'est pas déclarée à Chrome. Réinstallez le paquet "
            "<b>.deb</b> de VideoDownloader.")


def _firefox_message():
    if not windows.ACTIVE and not extension_install.firefox_found():
        return "Firefox n'est pas installé."
    if extension_install.firefox_ready():
        return "Firefox s'ouvre et vous demande de confirmer l'ajout."
    return ("Pas encore disponible : Firefox exige une extension signée par "
            "Mozilla, et cette version n'en contient pas.")


class ExtensionDialog(QDialog):
    """Installe l'extension du navigateur, puis donne le code à y coller."""

    def __init__(self, token, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Extension du navigateur")
        self.setMinimumWidth(500)
        self._token = token
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(20, 20, 20, 16)
        self._layout.setSpacing(12)
        self._build_install()
        self._build_connect()

    def _add_text(self, text, name=None):
        label = QLabel(text)
        label.setWordWrap(True)
        if name:
            label.setObjectName(name)
        self._layout.addWidget(label)

    def _build_install(self):
        self._add_text("1. Installer l'extension", "title")
        self._add_text(f"<b>Chrome</b> : {_chrome_message()}")
        self._add_text(f"<b>Firefox</b> : {_firefox_message()}")
        if (extension_install.firefox_found()
                and extension_install.firefox_ready()):
            button = QPushButton("Installer dans Firefox")
            button.setAutoDefault(False)
            button.clicked.connect(self._install_firefox)
            self._layout.addWidget(button)
        if windows.ACTIVE:
            button = QPushButton("Copier l'adresse du dossier")
            button.setAutoDefault(False)
            button.clicked.connect(
                lambda _checked: QApplication.clipboard().setText(
                    extension_install.SOURCE_DIR))
            self._layout.addWidget(button)

    def _build_connect(self):
        self._add_text("2. Connecter l'extension", "title")
        self._add_text(
            "Copiez le code. Dans le navigateur, cliquez sur l'icône de "
            "l'extension, puis sur <b>Connexion à l'application</b>. Collez "
            "le code et cliquez sur <b>Connecter</b>. À faire une seule fois "
            "par navigateur.")
        field = QLineEdit(self._token)
        field.setReadOnly(True)
        field.setEchoMode(QLineEdit.Password)
        self._layout.addWidget(field)
        self._add_text("Ce code donne accès à vos téléchargements : "
                       "ne le partagez pas.", "muted")
        self._copy = QPushButton("Copier le code")
        self._copy.setObjectName("primary")
        self._copy.clicked.connect(self._copy_token)
        self._layout.addWidget(self._copy)

    def _install_firefox(self):
        try:
            extension_install.open_in_firefox()
        except OSError as err:
            QMessageBox.warning(self, "Extension du navigateur",
                                f"Firefox n'a pas pu s'ouvrir : {err}")

    def _copy_token(self):
        QApplication.clipboard().setText(self._token)
        self._copy.setText("Code copié")


class EngineDialog(QDialog):
    """Installe ou met à jour yt-dlp, qui lit YouTube et d'autres sites."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Moteur vidéo")
        self.setMinimumWidth(460)
        intro = QLabel(
            "Les vidéos de YouTube et de nombreux autres sites passent par le "
            "logiciel libre <b>yt-dlp</b>. Il est téléchargé depuis son site "
            "officiel (github.com, environ 40 Mo) et rangé dans votre dossier "
            "personnel.<br><br>Si un site cesse de fonctionner, mettez le "
            "moteur à jour.")
        intro.setWordWrap(True)
        self._state = QLabel("Vérification…")
        self._state.setWordWrap(True)
        self._button = QPushButton("Installer")
        self._button.setObjectName("primary")
        self._button.setEnabled(False)
        self._button.clicked.connect(self._install)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)
        for widget in (intro, self._state, self._button):
            layout.addWidget(widget)
        run_async(api.engine_status, self._show, self._fail)

    def _show(self, status):
        version = status.get("version")
        text = f"Version installée : {version}" if version else "Non installé"
        if version and not status.get("complete"):
            text += ("<br>C'est la version simple : certains sites la "
                     "refusent. Cliquez sur <b>Mettre à jour</b>.")
        if not status.get("ffmpeg"):
            text += ("<br>ffmpeg est absent : la qualité des vidéos sera "
                     f"limitée. {FFMPEG_ADVICE}")
        self._state.setText(text)
        self._button.setText("Mettre à jour" if version else "Installer")
        self._button.setEnabled(True)

    def _fail(self, message):
        self._state.setText(message)
        self._button.setEnabled(True)

    def _install(self):
        self._button.setEnabled(False)
        self._state.setText("Téléchargement et vérification…")
        run_async(api.install_engine, self._show, self._fail)


class LimitDialog(QDialog):
    def __init__(self, current_kb, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Vitesse globale")
        self._limit = make_limit_spin(current_kb)
        buttons, _accept = make_buttons(self, "Appliquer", self.accept)
        form = make_form(self)
        form.addRow("Vitesse maximale totale", self._limit)
        form.addRow(buttons)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)

    def value(self):
        return self._limit.value()
