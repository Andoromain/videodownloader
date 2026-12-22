"""Icônes au trait, colorées selon le thème."""
import os
from functools import lru_cache

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QPixmap

ICONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
APP_ICON_PATH = os.path.join(ICONS_DIR, "videodownloader.svg")
RENDER_SIZE = 64  # Rendu en grand, puis réduit : net sur écran haute densité.
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
       'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
       'stroke-linecap="round" stroke-linejoin="round">{shape}</svg>')
SHAPES = {
    "add": '<path d="M12 5v14M5 12h14"/>',
    "pause": '<path d="M9 5v14M15 5v14"/>',
    "resume": '<path d="M7 4.5l12 7.5-12 7.5z"/>',
    "retry": '<path d="M19 12a7 7 0 1 1-2-5M19 4v4h-4"/>',
    "update": '<path d="M12 19V8M7 12l5-5 5 5M5 4h14"/>',
    "files": '<path d="M9 6h11M9 12h11M9 18h11M3.5 6l1 1 2-2M3.5 12l1 1 2-2'
             'M3.5 18l1 1 2-2"/>',
    "shield": '<path d="M12 3l7.5 3v5.5c0 4.5-3 7.5-7.5 9.5-4.5-2-7.5-5'
              '-7.5-9.5V6zM8.5 12l2.5 2.5 4.5-5"/>',
    "remove": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
    "folder": '<path d="M3 6h6l2 2h10v11H3z"/>',
    "clean": '<path d="M4 6h10M4 12h7M4 18h5M14 16l3 3 5-6"/>',
    "search": '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>',
    "all": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "active": '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>',
    "complete": '<circle cx="12" cy="12" r="8.5"/><path d="M8 12l3 3 5-6"/>',
    "error": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v5M12 16v.2"/>',
    "tag": '<path d="M4 4h8l8 8-8 8-8-8z"/><path d="M8 8v.2"/>',
    "globe": '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5'
             'c5 5 5 12 0 17M12 3.5c-5 5-5 12 0 17"/>',
    "speed": '<path d="M4 17a8.5 8.5 0 1 1 16 0M12 15l4-5"/>',
    "link": '<path d="M10 14a4 4 0 0 0 6 .5l3-3a4 4 0 0 0-5.5-5.5l-1 1'
            'M14 10a4 4 0 0 0-6-.5l-3 3a4 4 0 0 0 5.5 5.5l1-1"/>',
    "quit": '<path d="M6 6l12 12M18 6L6 18"/>',
    "video": '<rect x="3" y="5" width="18" height="14" rx="2"/>'
             '<path d="M10 9l5 3-5 3z"/>',
    "audio": '<path d="M9 17V5l10-2v12"/><circle cx="6.5" cy="17" r="2.5"/>'
             '<circle cx="16.5" cy="15" r="2.5"/>',
    "image": '<rect x="3" y="5" width="18" height="14" rx="2"/>'
             '<path d="M4 17l5-5 4 4 3-3 4 4"/>',
    "archive": '<path d="M4 4h16v4H4zM5 8v12h14V8M10 12h4"/>',
    "file": '<path d="M6 3h8l4 4v14H6zM14 3v4h4"/>',
}
EXTENSIONS = {
    "video": "mp4 mkv webm avi mov m4v ts m3u8 mpd flv",
    "audio": "mp3 flac ogg wav m4a aac opus",
    "image": "jpg jpeg png gif webp svg bmp ico",
    "archive": "zip rar 7z tar gz xz bz2 zst deb rpm iso",
}
_KIND_BY_EXTENSION = {ext: kind for kind, names in EXTENSIONS.items()
                      for ext in names.split()}


def file_kind(name):
    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return _KIND_BY_EXTENSION.get(extension, "file")


@lru_cache(maxsize=256)
def pixmap(name, color, size=RENDER_SIZE):
    result = QPixmap()
    svg = SVG.format(size=size, color=color, shape=SHAPES[name])
    result.loadFromData(svg.encode("utf-8"), "SVG")
    return result


def icon(name, color, disabled=None):
    result = QIcon(pixmap(name, color))
    if disabled:
        result.addPixmap(pixmap(name, disabled), QIcon.Disabled)
    return result


def app_icon():
    return QIcon(APP_ICON_PATH)


def app_pixmap(size):
    return app_icon().pixmap(size, size).scaled(
        size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
