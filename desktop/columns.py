"""Largeur, ordre et visibilité des colonnes, gardés d'une ouverture à l'autre."""
from PyQt5.QtCore import QEvent, QObject, QSettings, Qt
from PyQt5.QtWidgets import QHeaderView, QMenu

MIN_WIDTH = 60
MIN_FLEXIBLE_WIDTH = 140
FLEXIBLE = 0  # Colonne « Fichier » : elle suit la taille de la fenêtre.


class ColumnLayout(QObject):
    def __init__(self, table, titles, widths, settings=None):
        super().__init__(table)
        self._table, self._titles, self._widths = table, titles, widths
        self._header = table.horizontalHeader()
        self._settings = settings or QSettings(
            "videodownloader", "videodownloader")
        # Une version avec d'autres colonnes repartira des valeurs d'origine.
        self._key = f"table/columns-{len(titles)}"
        self._busy = False
        self._gap = 0  # Espace laissé libre à droite par l'utilisateur.
        self._setup_header()
        if not self._restore():
            self.reset()
        self._header.sectionResized.connect(self._on_resized)
        self._header.sectionMoved.connect(lambda *_args: self._save())
        table.viewport().installEventFilter(self)

    def _setup_header(self):
        header = self._header
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(MIN_WIDTH)
        header.setSectionsMovable(True)
        header.setTextElideMode(Qt.ElideRight)
        header.setToolTip("Glissez un bord pour changer la largeur, un titre "
                          "pour le déplacer. Clic droit : choisir les colonnes.")
        header.setContextMenuPolicy(Qt.CustomContextMenu)
        header.customContextMenuRequested.connect(self._show_menu)

    def eventFilter(self, _watched, event):
        if event.type() == QEvent.Resize:
            self._fit()
        return False

    def _fit(self):
        others = self._header.length() - self._header.sectionSize(FLEXIBLE)
        width = self._table.viewport().width() - others - self._gap
        self._quietly(lambda: self._header.resizeSection(
            FLEXIBLE, max(MIN_FLEXIBLE_WIDTH, width)))

    def _quietly(self, change):
        """Applique un changement sans le prendre pour un geste."""
        before, self._busy = self._busy, True
        try:
            change()
        finally:
            self._busy = before

    def _on_resized(self, *_args):
        if self._busy:
            return
        self._gap = self._table.viewport().width() - self._header.length()
        self._save()

    def _save(self):
        if not self._busy:
            self._settings.setValue(f"{self._key}/state",
                                    self._header.saveState())
            self._settings.setValue(f"{self._key}/gap", self._gap)

    def _restore(self):
        state = self._settings.value(f"{self._key}/state")
        try:
            gap = int(self._settings.value(f"{self._key}/gap", 0))
            restored = bool(state) and self._header.restoreState(state)
        except (TypeError, ValueError):  # Fichier de réglages abîmé.
            return False
        if not restored or self._header.count() != len(self._titles):
            return False
        self._gap = gap
        self._setup_modes()
        return True

    def _setup_modes(self):
        """L'état enregistré ne doit pas figer les colonnes."""
        self._header.setSectionResizeMode(QHeaderView.Interactive)
        self._header.setStretchLastSection(False)
        self._header.setSectionHidden(FLEXIBLE, False)

    def reset(self):
        def apply():
            for column, width in enumerate(self._widths):
                self._header.setSectionHidden(column, False)
                self._header.moveSection(
                    self._header.visualIndex(column), column)
                self._header.resizeSection(column, width)
        self._quietly(apply)
        self._gap = 0
        self._fit()
        self._save()

    def set_visible(self, column, visible):
        self._quietly(
            lambda: self._header.setSectionHidden(column, not visible))
        self._fit()
        self._save()

    def fill_menu(self, menu):
        menu.clear()
        for column, title in enumerate(self._titles):
            action = menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(not self._header.isSectionHidden(column))
            action.setEnabled(column != FLEXIBLE)
            action.triggered.connect(
                lambda checked, number=column: self.set_visible(number, checked))
        menu.addSeparator()
        menu.addAction("Rétablir les colonnes").triggered.connect(
            lambda _checked: self.reset())

    def _show_menu(self, position):
        menu = QMenu(self._table)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        self.fill_menu(menu)
        menu.popup(self._header.mapToGlobal(position))
