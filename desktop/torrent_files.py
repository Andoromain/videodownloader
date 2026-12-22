"""Choix des fichiers à prendre dans un torrent."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                             QTreeWidget, QTreeWidgetItem, QVBoxLayout)

import api
from dialogs import make_buttons
from tasks import run_async

SIZE_WIDTH = 100


class TorrentFilesDialog(QDialog):
    """Coche les fichiers voulus, puis lance le téléchargement."""

    def __init__(self, row, parent=None):
        super().__init__(parent)
        self._gid = row["gid"]
        self.setWindowTitle("Fichiers du torrent")
        self.resize(620, 440)
        title = QLabel(row["name"])
        title.setObjectName("title")
        title.setTextFormat(Qt.PlainText)  # Le nom vient d'Internet.
        title.setWordWrap(True)
        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["Fichier", "Taille"])
        self._tree.setRootIsDecorated(False)
        self._tree.setUniformRowHeights(True)
        self._total = QLabel()
        self._total.setObjectName("muted")
        self._error = QLabel()
        self._error.setTextFormat(Qt.PlainText)
        self._error.setWordWrap(True)
        self._error.hide()
        buttons, self._accept = make_buttons(self, "Télécharger", self._submit)
        self._fill(row)
        self._tree.itemChanged.connect(lambda *_args: self._update_total())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(10)
        for widget in (title, self._tree):
            layout.addWidget(widget)
        layout.addLayout(self._selection_row())
        layout.addWidget(self._error)
        layout.addWidget(buttons)
        self._update_total()

    def _fill(self, row):
        items = []
        for file in row["torrent_files"]:
            item = QTreeWidgetItem(
                [file["name"], api.format_size(file["length"])])
            item.setData(0, Qt.UserRole, file)
            item.setToolTip(0, file["name"])
            item.setCheckState(
                0, Qt.Checked if file["selected"] else Qt.Unchecked)
            items.append(item)
        self._tree.addTopLevelItems(items)
        header = self._tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, header.Stretch)
        header.resizeSection(1, SIZE_WIDTH)

    def _selection_row(self):
        row = QHBoxLayout()
        for text, state in (("Tout cocher", Qt.Checked),
                            ("Tout décocher", Qt.Unchecked)):
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(
                lambda _checked, value=state: self._set_all(value))
            row.addWidget(button)
        row.addStretch(1)
        row.addWidget(self._total)
        return row

    def _items(self):
        return [self._tree.topLevelItem(number)
                for number in range(self._tree.topLevelItemCount())]

    def _set_all(self, state):
        self._tree.blockSignals(True)
        for item in self._items():
            item.setCheckState(0, state)
        self._tree.blockSignals(False)
        self._update_total()

    def _chosen(self):
        return [item.data(0, Qt.UserRole) for item in self._items()
                if item.checkState(0) == Qt.Checked]

    def _update_total(self):
        chosen = self._chosen()
        size = api.format_size(sum(file["length"] for file in chosen))
        self._total.setText(
            f"{len(chosen)} sur {self._tree.topLevelItemCount()}, {size}")
        self._accept.setEnabled(bool(chosen))

    def _submit(self):
        self._accept.setEnabled(False)
        indexes = [file["index"] for file in self._chosen()]
        run_async(lambda: api.select_files(self._gid, indexes),
                  lambda _result: self.accept(), self._on_failed)

    def _on_failed(self, message):
        self._accept.setEnabled(True)
        self._error.setText(message)
        self._error.show()
