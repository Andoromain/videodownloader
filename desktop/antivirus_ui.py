"""Réglages de l'antivirus et décision sur un fichier signalé."""
from datetime import date

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QCheckBox, QDialog, QLabel, QMessageBox,
                             QVBoxLayout)

import api
import windows
from tasks import run_async

INSTALL_COMMAND = "sudo apt install clamav clamav-freshclam"
UPDATE_COMMAND = ("freshclam" if windows.ACTIVE
                  else "sudo systemctl enable --now clamav-freshclam")
MAX_PATHS_SHOWN = 5


WINDOWS_ADVICE = ("ClamAV n'est pas installé. Il est facultatif : Windows a "
                  "déjà son propre antivirus.")


def describe(status):
    """Texte d'état, avec la commande utile s'il y a un problème."""
    if windows.ACTIVE and not status["installed"]:
        return WINDOWS_ADVICE
    if not status["installed"]:
        return ("ClamAV n'est pas installé : les fichiers ne sont pas "
                f"analysés. Pour l'installer :<br><code>{INSTALL_COMMAND}"
                "</code>")
    if not status["database"]:
        return ("La base de virus est absente : l'analyse échouera. Pour la "
                f"télécharger :<br><code>{UPDATE_COMMAND}</code>")
    day = date.fromisoformat(status["database"]).strftime("%d/%m/%Y")
    if status["outdated"]:
        return (f"<b>La base de virus date du {day}.</b> Les menaces plus "
                "récentes ne seront pas trouvées. Pour activer sa mise à jour "
                f"automatique :<br><code>{UPDATE_COMMAND}</code>")
    return f"ClamAV est installé. Base de virus du {day}."


class AntivirusDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Antivirus")
        self.setMinimumWidth(480)
        intro = QLabel(
            "Chaque fichier est analysé par le logiciel libre <b>ClamAV</b> à "
            "la fin du téléchargement. L'analyse se fait sur cet ordinateur : "
            "aucun fichier n'est envoyé.<br><br>« Sain » signifie qu'aucune "
            "menace connue n'a été trouvée. Restez prudent avec les "
            "programmes venant de sites inconnus.")
        self._enabled = QCheckBox("Analyser les fichiers téléchargés")
        self._enabled.setEnabled(False)
        self._enabled.clicked.connect(self._change)
        self._state = QLabel("Vérification…")
        self._state.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)
        for widget in (intro, self._enabled, self._state):
            layout.addWidget(widget)
        for label in (intro, self._state):
            label.setWordWrap(True)
        run_async(api.antivirus_status, self._show, self._state.setText)

    def _show(self, status):
        self._enabled.setChecked(status["enabled"])
        self._enabled.setEnabled(status["installed"])
        self._state.setText(describe(status))

    def _change(self, enabled):
        self._enabled.setEnabled(False)
        run_async(lambda: api.set_antivirus(enabled), self._show,
                  self._state.setText)


def ask_about_threat(threat, parent):
    """Renvoie True pour supprimer, False pour garder, None pour plus tard."""
    paths = threat["paths"]
    shown = "\n".join(paths[:MAX_PATHS_SHOWN])
    if len(paths) > MAX_PATHS_SHOWN:
        shown += f"\n… et {len(paths) - MAX_PATHS_SHOWN} autre(s)"
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle("Menace trouvée")
    box.setTextFormat(Qt.PlainText)  # Les noms viennent d'Internet.
    box.setText(f"ClamAV signale « {threat['detail']} » dans :\n{shown}")
    box.setInformativeText(
        "N'ouvrez pas ce fichier. La suppression est définitive. ClamAV se "
        "trompe parfois : gardez-le seulement si vous êtes sûr de sa source.")
    later = box.addButton("Plus tard", QMessageBox.RejectRole)
    keep = box.addButton("Garder", QMessageBox.ActionRole)
    delete = box.addButton("Supprimer", QMessageBox.DestructiveRole)
    box.setDefaultButton(later)
    box.setEscapeButton(later)
    box.exec_()
    return {delete: True, keep: False}.get(box.clickedButton())
