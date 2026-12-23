#!/usr/bin/env python3
"""Application de bureau VideoDownloader (Qt 5)."""
import getpass
import os
import signal
import sys

from PyQt5.QtCore import QTimer
from PyQt5.QtNetwork import QLocalServer, QLocalSocket
from PyQt5.QtWidgets import (QApplication, QMenu, QMessageBox,
                             QSystemTrayIcon)

import addresses
import autostart
import icons
import self_update
from backend_process import BACKEND_PORT, BackendProcess
from main_window import MainWindow
from tasks import run_async
from theme import Theme

APP_NAME = "VideoDownloader"
DESKTOP_NAME = "videodownloader"
USER = os.getuid() if hasattr(os, "getuid") else getpass.getuser()
INSTANCE_NAME = f"videodownloader-{USER}-{BACKEND_PORT}"
CONNECT_TIMEOUT_MS = 500
SIGNAL_POLL_MS = 300
TRAY_RETRY_MS = 3000
TRAY_ATTEMPTS = 10


def show_existing_instance(values=()):
    """Demande à l'instance déjà lancée d'afficher sa fenêtre."""
    socket = QLocalSocket()
    socket.connectToServer(INSTANCE_NAME)
    found = socket.waitForConnected(CONNECT_TIMEOUT_MS)
    if found and values:
        socket.write(addresses.encode(values))
        socket.waitForBytesWritten(CONNECT_TIMEOUT_MS)
    socket.disconnectFromServer()
    return found


class Application(QApplication):
    def __init__(self, argv):
        super().__init__(argv)
        self.setApplicationName(DESKTOP_NAME)
        self.setApplicationDisplayName(APP_NAME)
        self.setDesktopFileName(DESKTOP_NAME)
        self.setQuitOnLastWindowClosed(False)
        self.setWindowIcon(icons.app_icon())
        self._theme = Theme(self)
        self._backend = BackendProcess()
        self._server = QLocalServer(self)
        self._window = None
        self._tray = None
        self.update_path = ""  # Nouvelle version à lancer après l'arrêt.

    def start(self, hidden=False, values=()):
        QLocalServer.removeServer(INSTANCE_NAME)
        self._server.setSocketOptions(QLocalServer.UserAccessOption)
        if not self._server.listen(INSTANCE_NAME):
            print(f"[desktop] {self._server.errorString()}", file=sys.stderr)
        self._server.newConnection.connect(self._on_new_connection)
        self._window = MainWindow(self._backend, self._theme)
        self._window.quit_requested.connect(self.quit)
        self._window.download_completed.connect(self._notify)
        self._window.update_ready.connect(self._leave_for_update)
        self._window.open_addresses(values)
        self._build_tray()
        self._handle_signals()
        if self_update.supported():
            self_update.clean()
        if not hidden:
            self._window.show()
        run_async(self._start_when_online if hidden
                  else self._backend.ensure_started,
                  lambda _result: self._window.start(), self._on_failed)

    def _start_when_online(self):
        autostart.wait_for_network()
        self._backend.ensure_started()

    def _leave_for_update(self, path):
        self.update_path = path
        self.quit()

    def stop(self):
        self._backend.stop()

    def show_window(self):
        self._window.show()
        self._window.raise_()
        self._window.activateWindow()

    def _on_new_connection(self):
        socket = self._server.nextPendingConnection()
        message = bytearray()

        def read():
            message.extend(bytes(socket.readAll()))
            if len(message) > addresses.MAX_MESSAGE_BYTES:
                socket.abort()

        def finish():
            read()
            socket.deleteLater()
            self._window.open_addresses(addresses.decode(bytes(message)))

        self.show_window()
        socket.readyRead.connect(read)
        if socket.state() == QLocalSocket.UnconnectedState:
            finish()
        else:
            socket.disconnected.connect(finish)

    def _build_tray(self, attempts=TRAY_ATTEMPTS):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            # À l'ouverture de session, la barre peut arriver après nous.
            if attempts > 1:
                QTimer.singleShot(TRAY_RETRY_MS,
                                  lambda: self._build_tray(attempts - 1))
            return
        menu = QMenu(self._window)
        menu.addAction("Afficher", self.show_window)
        menu.addAction("Quitter", self._window.close)
        self._tray = QSystemTrayIcon(self.windowIcon(), self)
        self._tray.setContextMenu(menu)
        self._tray.setToolTip(APP_NAME)
        self._tray.activated.connect(lambda _reason: self.show_window())
        self._tray.show()

    def _notify(self, name):
        if self._tray:
            self._tray.showMessage("Téléchargement terminé", name)

    def _handle_signals(self):
        for number in (signal.SIGINT, signal.SIGTERM):
            signal.signal(number, lambda *_args: self.quit())
        # Rend régulièrement la main à Python pour traiter les signaux.
        self._signal_timer = QTimer(self)
        self._signal_timer.timeout.connect(lambda: None)
        self._signal_timer.start(SIGNAL_POLL_MS)

    def _on_failed(self, message):
        print(f"[desktop] {message}", file=sys.stderr)
        QMessageBox.critical(self._window, "Démarrage impossible", message)
        self.quit()


def main():
    app = Application(sys.argv)
    values = addresses.clean([
        value for value in sys.argv[1:] if value != autostart.HIDDEN_OPTION])
    if show_existing_instance(values):
        return 0
    app.start(hidden=autostart.HIDDEN_OPTION in sys.argv[1:], values=values)
    try:
        code = app.exec_()
    finally:
        app.stop()
    if app.update_path:
        self_update.reopen(app.update_path)
    return code


if __name__ == "__main__":
    sys.exit(main())
