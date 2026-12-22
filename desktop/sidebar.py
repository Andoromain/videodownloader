"""Barre latérale : filtres par état avec compteurs."""
from PyQt5.QtCore import QRect, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import (QHBoxLayout, QLabel, QListWidget,
                             QListWidgetItem, QStyle, QStyledItemDelegate,
                             QVBoxLayout, QWidget)

import icons

FILTERS = (("Tous", "all", None),
           ("En cours", "active", ("active", "waiting", "paused")),
           ("Terminés", "complete", ("complete",)),
           ("Erreurs", "error", ("error", "removed")))
COUNT_ROLE = Qt.UserRole
ICON_ROLE = Qt.UserRole + 1
SIDEBAR_WIDTH = 210
ROW_HEIGHT = 38
ICON_SIZE = 18


class _FilterDelegate(QStyledItemDelegate):
    def __init__(self, theme, parent):
        super().__init__(parent)
        self._theme = theme

    def sizeHint(self, _option, _index):
        return QSize(0, ROW_HEIGHT)

    def paint(self, painter, option, index):
        colors = self._theme.colors
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        area = option.rect.adjusted(8, 2, -8, -2)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        if selected or hovered:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(colors["selection" if selected else "hover"]))
            painter.drawRoundedRect(area, 6, 6)
        tint = colors["accent" if selected else "muted"]
        painter.drawPixmap(
            QRect(area.left() + 10, area.center().y() - ICON_SIZE // 2 + 1,
                  ICON_SIZE, ICON_SIZE), icons.pixmap(index.data(ICON_ROLE), tint))
        font = option.font
        font.setBold(selected)
        painter.setFont(font)
        painter.setPen(QColor(colors["text"]))
        painter.drawText(area.adjusted(38, 0, -40, 0), Qt.AlignVCenter,
                         index.data(Qt.DisplayRole))
        painter.setPen(QColor(tint))
        painter.drawText(area.adjusted(0, 0, -12, 0),
                         Qt.AlignVCenter | Qt.AlignRight,
                         str(index.data(COUNT_ROLE) or ""))
        painter.restore()


class Sidebar(QWidget):
    filter_changed = pyqtSignal(object)

    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setFixedWidth(SIDEBAR_WIDTH)
        logo = QLabel()
        logo.setPixmap(icons.app_pixmap(30))
        brand = QLabel("VideoDownloader")
        brand.setObjectName("brand")
        header = QHBoxLayout()
        header.setContentsMargins(16, 16, 12, 12)
        header.setSpacing(10)
        header.addWidget(logo)
        header.addWidget(brand, 1)
        self._list = QListWidget()
        self._list.setObjectName("filters")
        self._list.setMouseTracking(True)
        self._list.setItemDelegate(_FilterDelegate(theme, self._list))
        for title, icon_name, _statuses in FILTERS:
            item = QListWidgetItem(title, self._list)
            item.setData(ICON_ROLE, icon_name)
        self._list.setCurrentRow(0)
        self._list.currentRowChanged.connect(
            lambda row: self.filter_changed.emit(FILTERS[row][2]))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 1, 0)
        layout.setSpacing(0)
        layout.addLayout(header)
        layout.addWidget(self._list, 1)

    def set_rows(self, rows):
        for number, (_title, _icon, statuses) in enumerate(FILTERS):
            count = sum(1 for row in rows
                        if statuses is None or row["status"] in statuses)
            self._list.item(number).setData(COUNT_ROLE, count)
