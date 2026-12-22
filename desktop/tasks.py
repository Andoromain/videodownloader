"""Exécution d'appels bloquants hors du fil de l'interface."""
from PyQt5.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal

_running = set()


class _Signals(QObject):
    done = pyqtSignal(object)
    failed = pyqtSignal(str)


class _Task(QRunnable):
    def __init__(self, func):
        super().__init__()
        self.setAutoDelete(False)
        self._func = func
        self.signals = _Signals()

    def run(self):
        try:
            result = self._func()
        except Exception as err:  # Toute erreur doit atteindre l'interface.
            self.signals.failed.emit(str(err) or repr(err))
        else:
            self.signals.done.emit(result)


def run_async(func, on_done, on_failed):
    """Les fonctions de retour s'exécutent dans le fil de l'interface."""
    task = _Task(func)
    _running.add(task)  # Garde l'objet vivant jusqu'à la fin.

    def finish(callback, value):
        _running.discard(task)
        callback(value)

    task.signals.done.connect(lambda value: finish(on_done, value))
    task.signals.failed.connect(lambda text: finish(on_failed, text))
    QThreadPool.globalInstance().start(task)
