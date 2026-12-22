"""Réglages Windows, vérifiés partout avec un faux registre."""
import contextlib
import os
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(__file__), "..")
for folder in ("backend", "desktop"):
    sys.path.insert(0, os.path.join(ROOT, folder))
import autostart  # noqa: E402
import backend_process  # noqa: E402
import system  # noqa: E402
import validation  # noqa: E402
import windows  # noqa: E402


class FakeRegistry(types.SimpleNamespace):
    """Clés sous forme de dictionnaire : chemin -> valeurs."""

    HKEY_CURRENT_USER, KEY_SET_VALUE, REG_SZ = "HKCU", 2, 1

    def __init__(self):
        super().__init__(keys={})

    @contextlib.contextmanager
    def OpenKey(self, _root, key, *_options):
        if key not in self.keys:
            raise FileNotFoundError(key)
        yield key

    @contextlib.contextmanager
    def CreateKey(self, _root, key):
        parts = key.split("\\")
        for size in range(1, len(parts) + 1):
            self.keys.setdefault("\\".join(parts[:size]), {})
        yield key

    def SetValueEx(self, key, name, _reserved, _kind, value):
        self.keys[key][name] = value

    def QueryValueEx(self, key, name):
        if name not in self.keys[key]:
            raise FileNotFoundError(name)
        return self.keys[key][name], self.REG_SZ

    def DeleteValue(self, key, name):
        if self.keys[key].pop(name, None) is None:
            raise FileNotFoundError(name)

    def _children(self, key):
        return [path[len(key) + 1:] for path in self.keys
                if path.startswith(key + "\\")
                and "\\" not in path[len(key) + 1:]]

    def QueryInfoKey(self, key):
        return len(self._children(key)), len(self.keys[key]), 0

    def EnumKey(self, key, index):
        return self._children(key)[index]

    def DeleteKey(self, _root, key):
        if self._children(key):
            raise PermissionError(key)
        del self.keys[key]


class RegistryTest(unittest.TestCase):
    def setUp(self):
        self.registry = FakeRegistry()
        for name, value in (("winreg", self.registry), ("ACTIVE", True)):
            patch = mock.patch.object(windows, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_autostart(self):
        self.assertFalse(autostart.is_enabled())
        autostart.set_enabled(True)
        self.assertTrue(autostart.is_enabled())
        self.assertEqual(
            self.registry.keys[windows.RUN_KEY][windows.VALUE_NAME],
            f'"{sys.executable}" --hidden')
        with self.registry.CreateKey(None, windows.APPROVED_KEY) as key:
            self.registry.keys[key][windows.VALUE_NAME] = b"\x03\x00"
        self.assertFalse(autostart.is_enabled())  # Gestionnaire des tâches.
        autostart.set_enabled(True)
        self.assertTrue(autostart.is_enabled())
        autostart.set_enabled(False)
        autostart.set_enabled(False)
        self.assertFalse(autostart.is_enabled())

    def test_uninstall_removes_only_our_settings(self):
        other = windows.CLASSES_KEY + r"magnet\shell\open\command"
        windows._write(other, "", "autre.exe")
        windows._write(windows.RUN_KEY, "Autre", "autre.exe")
        autostart.set_enabled(True)
        with mock.patch.object(os, "startfile", create=True) as opened:
            windows.register_links()
        opened.assert_called_once_with(windows.SETTINGS_URL)
        command = self.registry.keys[
            windows.CLASSES_KEY + windows.LINK_CLASS
            + r"\shell\open\command"][""]
        self.assertEqual(command, f'"{sys.executable}" "%1"')
        windows.unregister()
        windows.unregister()
        left = {key: values for key, values in self.registry.keys.items()
                if values}
        self.assertEqual(left, {other: {"": "autre.exe"},
                                windows.RUN_KEY: {"Autre": "autre.exe"}})

    def test_theme(self):
        self.assertFalse(windows.prefers_dark())
        windows._write(windows.THEME_KEY, "AppsUseLightTheme", 0)
        self.assertTrue(windows.prefers_dark())


class WindowsRulesTest(unittest.TestCase):
    def test_startup_folder_is_private(self):
        with mock.patch.object(system, "WINDOWS", True):
            for name in ("AppData", "appdata", "APPDATA. ", ".ssh"):
                self.assertTrue(validation._is_private(name), name)
            self.assertFalse(validation._is_private("Videos"))
            with mock.patch.dict(os.environ, {"SystemDrive": "C:"}):
                roots = validation._shared_roots()
        self.assertIn("D:\\", roots)
        self.assertNotIn("C:\\", roots)

    def test_mutex_matches_installer(self):
        path = os.path.join(ROOT, "scripts", "windows", "videodownloader.iss")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn(f"AppMutex={windows.MUTEX_NAME}\n", text)
        self.assertEqual(text.count(windows.APP_ID), 2)

    def test_clean_stop_falls_back(self):
        with mock.patch.object(backend_process, "verify_server",
                               side_effect=OSError("arrêté")):
            self.assertFalse(
                backend_process.BackendProcess._stop_cleanly(mock.Mock()))


if __name__ == "__main__":
    unittest.main()
