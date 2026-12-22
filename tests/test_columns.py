"""Tests des colonnes réglables du tableau."""
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "desktop"))
try:
    from PyQt5.QtCore import QSettings
    from PyQt5.QtWidgets import QApplication, QTableWidget
    from columns import ColumnLayout
except ImportError:
    QApplication = None

TITLES, WIDTHS = ("Fichier", "État", "Taille"), (260, 105, 80)


@unittest.skipIf(QApplication is None, "PyQt5 absent")
class ColumnsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "reglages.ini")

    def open(self, width=800):
        table = QTableWidget(2, len(TITLES))
        table.resize(width, 300)
        layout = ColumnLayout(table, TITLES, WIDTHS,
                              QSettings(self.path, QSettings.IniFormat))
        table.show()
        self.app.processEvents()
        self.addCleanup(table.close)
        return table, layout, table.horizontalHeader()

    def test_file_column_follows_the_window(self):
        table, _layout, header = self.open()
        self.assertEqual(header.length(), table.viewport().width())
        table.resize(1000, 300)
        self.app.processEvents()
        self.assertEqual(header.length(), table.viewport().width())
        self.assertEqual(header.sectionSize(1), 105)

    def test_choices_are_kept(self):
        _table, layout, header = self.open()
        header.resizeSection(1, 200)
        header.resizeSection(0, 300)
        header.moveSection(2, 1)
        layout.set_visible(1, False)
        width = header.sectionSize(0)
        _table, layout, header = self.open()
        self.assertEqual(header.sectionSize(0), width)
        self.assertTrue(header.isSectionHidden(1))
        self.assertEqual(header.visualIndex(2), 1)
        layout.set_visible(1, True)
        self.assertEqual(header.sectionSize(1), 200)

    def test_reset(self):
        table, layout, header = self.open()
        header.moveSection(2, 0)
        header.resizeSection(1, 300)
        layout.set_visible(2, False)
        layout.reset()
        self.assertEqual([header.visualIndex(i) for i in range(3)], [0, 1, 2])
        self.assertEqual([header.sectionSize(i) for i in (1, 2)], [105, 80])
        self.assertEqual(header.length(), table.viewport().width())

    def test_damaged_settings_are_ignored(self):
        settings = QSettings(self.path, QSettings.IniFormat)
        settings.setValue("table/columns-3/state", "abc")
        settings.setValue("table/columns-3/gap", "x")
        settings.sync()
        _table, _layout, header = self.open()
        self.assertEqual(header.sectionSize(1), 105)


if __name__ == "__main__":
    unittest.main()
