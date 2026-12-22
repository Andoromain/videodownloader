"""Tableau des téléchargements."""
from PyQt5.QtCore import (QAbstractTableModel, QModelIndex, QRect, QSize,
                          QSortFilterProxyModel, Qt)
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import (QAbstractItemView, QStyle, QStyledItemDelegate,
                             QTableView)

import icons
from columns import ColumnLayout

COLUMNS = (("name", "Fichier", 260), ("status_label", "État", 125),
           ("percent", "Progression", 160), ("size", "Taille", 80),
           ("speed", "Vitesse", 95), ("remaining", "Temps restant", 115),
           ("category", "Catégorie", 95))
ROW_HEIGHT = 44
ICON_SIZE = 20
PERCENT_WIDTH = 48
PROGRESS_WIDTH = 160
CELL_MARGIN = 20
ROW_ROLE = Qt.UserRole


class DownloadsModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return COLUMNS[section][1]
        return None

    def data(self, index, role=Qt.DisplayRole):
        row = self._rows[index.row()]
        if role == ROW_ROLE:
            return row
        if role == Qt.DisplayRole:
            return row[COLUMNS[index.column()][0]]
        if role == Qt.ToolTipRole:
            return (row["error"] or row["note"] or row["path"]
                    or row["name"])
        return None

    def set_rows(self, rows):
        same = [r["gid"] for r in rows] == [r["gid"] for r in self._rows]
        if same:
            self._rows = rows
            if rows:
                self.dataChanged.emit(
                    self.index(0, 0),
                    self.index(len(rows) - 1, len(COLUMNS) - 1))
            return
        self.beginResetModel()
        self._rows = rows
        self.endResetModel()


class DownloadsFilter(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._text = ""
        self._statuses = None

    def set_text(self, text):
        self._text = text.strip().lower()
        self.invalidateFilter()

    def set_statuses(self, statuses):
        self._statuses = statuses
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row, _parent):
        row = self.sourceModel().index(source_row, 0).data(ROW_ROLE)
        if self._statuses and row["status"] not in self._statuses:
            return False
        return self._text in row["name"].lower()


class RowDelegate(QStyledItemDelegate):
    """Dessine le nom avec son icône, l'état coloré et la progression."""

    def __init__(self, theme, parent):
        super().__init__(parent)
        self._theme = theme

    def paint(self, painter, option, index):
        colors = self._theme.colors
        row = index.data(ROW_ROLE)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, QColor(colors["selection"]))
        painter.setPen(QColor(colors["border"]))
        painter.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())
        area = option.rect.adjusted(10, 0, -8, 0)
        key = COLUMNS[index.column()][0]
        if key == "name":
            self._paint_name(painter, area, row, colors)
        elif key == "status_label":
            self._paint_status(painter, area, row, colors)
        elif key == "percent":
            self._paint_progress(painter, area, row, colors)
        else:
            painter.setPen(QColor(colors["muted"]))
            self._paint_text(painter, area, str(index.data()))
        painter.restore()

    def sizeHint(self, option, index):
        """Largeur utile : double-clic sur le bord d'une colonne."""
        row, key = index.data(ROW_ROLE), COLUMNS[index.column()][0]
        if key == "percent":
            return QSize(PROGRESS_WIDTH, ROW_HEIGHT)
        texts = [str(index.data())]
        extra = CELL_MARGIN
        if key == "name":
            texts.append(row["error"])
            extra += ICON_SIZE + 12
        elif key == "status_label":
            extra += 14
        width = max(option.fontMetrics.horizontalAdvance(t) for t in texts)
        return QSize(width + extra, ROW_HEIGHT)

    @staticmethod
    def _paint_text(painter, area, text):
        painter.drawText(area, Qt.AlignVCenter, painter.fontMetrics().elidedText(
            text, Qt.ElideRight, area.width()))

    @staticmethod
    def _paint_name(painter, area, row, colors):
        target = QRect(area.left() + 2, area.center().y() - ICON_SIZE // 2,
                       ICON_SIZE, ICON_SIZE)
        painter.drawPixmap(target, icons.pixmap(
            icons.file_kind(row["name"]), colors["muted"]))
        text = area.adjusted(ICON_SIZE + 12, 0, 0, 0)
        if row["error"]:  # Deux lignes : le nom, puis la cause.
            half = text.height() // 2
            cause = text.adjusted(0, half - 2, 0, -4)
            text = text.adjusted(0, 4, 0, 2 - half)
            painter.setPen(QColor(colors["error"]))
            painter.drawText(cause, Qt.AlignVCenter,
                             painter.fontMetrics().elidedText(
                                 row["error"], Qt.ElideRight, cause.width()))
        painter.setPen(QColor(colors["text"]))
        painter.drawText(text, Qt.AlignVCenter, painter.fontMetrics().elidedText(
            row["name"], Qt.ElideMiddle, text.width()))

    @classmethod
    def _paint_status(cls, painter, area, row, colors):
        color = QColor(colors.get(row["status_color"], colors["muted"]))
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(area.left(), area.center().y() - 3, 7, 7)
        painter.setPen(color)
        cls._paint_text(painter, area.adjusted(14, 0, 0, 0),
                        row["status_label"])

    @staticmethod
    def _paint_progress(painter, area, row, colors):
        # Colonne étroite : le pourcentage seul.
        track = QRect(area.left(), area.center().y() - 2,
                      max(0, area.width() - PERCENT_WIDTH), 6)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(colors["track"]))
        painter.drawRoundedRect(track, 3, 3)
        if row["percent"] and track.width() > 6:
            done = QRect(track)
            done.setWidth(max(6, track.width() * row["percent"] // 100))
            painter.setBrush(QColor(colors.get(row["status"], colors["accent"])))
            painter.drawRoundedRect(done, 3, 3)
        painter.setPen(QColor(colors["muted"]))
        painter.drawText(area, Qt.AlignVCenter | Qt.AlignRight,
                         f"{row['percent']} %")


class DownloadsTable(QTableView):
    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self._source = DownloadsModel(self)
        self.filter = DownloadsFilter(self)
        self.filter.setSourceModel(self._source)
        self.setModel(self.filter)
        self.setItemDelegate(RowDelegate(theme, self))
        theme.changed.connect(self.viewport().update)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setShowGrid(False)
        self.setTextElideMode(Qt.ElideMiddle)
        self.setContextMenuPolicy(Qt.ActionsContextMenu)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.columns = ColumnLayout(self, [title for _, title, _ in COLUMNS],
                                    [width for *_, width in COLUMNS])

    def set_rows(self, rows):
        selected = {row["gid"] for row in self.selected_rows()}
        self._source.set_rows(rows)
        if selected and not self.selectionModel().hasSelection():
            self._select(selected)

    def _select(self, gids):
        model = self.selectionModel()
        for number in range(self.filter.rowCount()):
            index = self.filter.index(number, 0)
            if index.data(ROW_ROLE)["gid"] in gids:
                model.select(index, model.Select | model.Rows)

    def selected_rows(self):
        return [index.data(ROW_ROLE)
                for index in self.selectionModel().selectedRows()]
