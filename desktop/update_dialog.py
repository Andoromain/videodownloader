"""Fenêtre de mise à jour : rien ne démarre sans l'accord de l'utilisateur."""
from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (QDialog, QHBoxLayout, QLabel, QProgressBar,
                             QPushButton, QVBoxLayout)

import api
import self_update
import windows
from tasks import run_async

INSTALLING = ("Installation en cours…" if windows.ACTIVE else
              "Installation : tapez le mot de passe de votre ordinateur dans "
              "la fenêtre du système.")


class UpdateDialog(QDialog):
    """Accepté quand la nouvelle version est prête : voir « path »."""

    _advanced = pyqtSignal(int)

    def __init__(self, info, parent=None):
        super().__init__(parent)
        self.path = ""
        self._cancelled = False
        self._busy = False
        self._installing = False
        self.setWindowTitle("Mise à jour")
        self.setMinimumWidth(460)
        intro = QLabel(
            f"La version <b>{info['latest']}</b> est disponible. Vous avez la "
            f"{info['current']}.<br><br>VideoDownloader se ferme puis se "
            "rouvre à la fin. Les téléchargements en cours reprennent ; les "
            "téléchargements planifiés sont oubliés.")
        self._state = QLabel("")
        for label in (intro, self._state):
            label.setWordWrap(True)
        self._bar = QProgressBar()
        self._bar.hide()
        self._advanced.connect(self._bar.setValue)
        self._later = QPushButton("Plus tard")
        self._later.clicked.connect(self.reject)
        self._install = QPushButton("Mettre à jour")
        self._install.setObjectName("primary")
        self._install.setDefault(True)
        self._install.clicked.connect(self._start)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self._later)
        buttons.addWidget(self._install)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)
        for widget in (intro, self._bar, self._state):
            layout.addWidget(widget)
        layout.addLayout(buttons)

    def _start(self):
        self._cancelled, self._busy = False, True
        self._install.setEnabled(False)
        self._later.setText("Annuler")
        self._bar.setValue(0)
        self._bar.show()
        self._state.setText("Téléchargement…")
        run_async(self._download, self._downloaded, self._fail)

    def _download(self):
        # Informations fraîches : le fichier a pu être remplacé depuis.
        file = api.check_update(force=True).get("file")
        if not file:
            raise self_update.UpdateFailed(
                "Le fichier de mise à jour n'est pas encore en ligne.")
        try:
            return self_update.download(
                file, self._advanced.emit, lambda: self._cancelled)
        except self_update.Cancelled:
            return ""

    def _downloaded(self, path):
        if self._cancelled or not path:
            self._busy = False
            super().reject()
            return
        self.path = path
        self._installing = True
        self._later.setEnabled(False)
        self._bar.setRange(0, 0)
        self._state.setText(INSTALLING)
        run_async(lambda: self_update.install(path),
                  lambda _result: self.accept(), self._fail)

    def _fail(self, message):
        self._busy = self._installing = False
        if self._cancelled:
            super().reject()
            return
        self._bar.setRange(0, 100)
        self._bar.hide()
        self._state.setText(message)
        self._later.setText("Fermer")
        self._later.setEnabled(True)
        self._install.setText("Réessayer")
        self._install.setEnabled(True)

    def reject(self):
        if self._installing:
            return  # Trop tard pour annuler.
        if self._busy:
            self._cancelled = True
            self._later.setEnabled(False)
            self._state.setText("Annulation…")
            return
        super().reject()
