"""Boîtes de dialogue : ajout, catégories, aspirateur de site, limite."""
from PyQt5.QtCore import QDateTime, Qt
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDateTimeEdit, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout)

import api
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
    def __init__(self, categories, parent=None):
        super().__init__(parent)
        self._categories = categories
        self.setWindowTitle("Nouveau téléchargement")
        self.setMinimumWidth(560)
        self._urls = QPlainTextEdit(self._clipboard_urls())
        self._urls.setPlaceholderText("https://exemple.com/fichier.mp4")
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
        run_async(lambda: api.add_downloads(payloads),
                  lambda _result: self.accept(), self._on_failed)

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


class ExtensionDialog(QDialog):
    """Affiche le code à coller une fois dans l'extension du navigateur."""

    def __init__(self, token, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Connecter l'extension")
        self.setMinimumWidth(480)
        self._token = token
        steps = QLabel(
            "1. Copiez le code ci-dessous.<br>"
            "2. Dans le navigateur, ouvrez les options de l'extension "
            "VideoDownloader.<br>"
            "3. Collez le code, puis cliquez sur <b>Connecter</b>.")
        steps.setWordWrap(True)
        field = QLineEdit(token)
        field.setReadOnly(True)
        field.setEchoMode(QLineEdit.Password)
        warning = QLabel("Ce code donne accès à vos téléchargements : "
                         "ne le partagez pas.")
        warning.setObjectName("muted")
        self._copy = QPushButton("Copier le code")
        self._copy.setObjectName("primary")
        self._copy.clicked.connect(self._copy_token)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)
        for widget in (steps, field, warning, self._copy):
            layout.addWidget(widget)

    def _copy_token(self):
        QApplication.clipboard().setText(self._token)
        self._copy.setText("Code copié")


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
