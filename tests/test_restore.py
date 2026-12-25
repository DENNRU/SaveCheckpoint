from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from savecheckpoint.snapshots import (
    RestoreError,
    create_snapshot,
    list_snapshots,
    restore_snapshot,
)


class RestoreTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()
        self.saves = self.root / "saves"
        self.storage = self.root / "history"
        self.saves.mkdir()
        self.game = self.saves / "game.dat"
        self.game.write_bytes(b"level 1")
        self.selected = create_snapshot(self.saves, self.storage)
        self.game.write_bytes(b"level 2")
        self.extra = self.saves / "extra.dat"
        self.extra.write_bytes(b"new")

    def restore(self, confirmed=True):
        return restore_snapshot(self.saves, self.storage, self.selected, confirmed=confirmed)

    def test_restore_replaces_tree_and_preserves_backup(self):
        backup = self.restore()
        self.assertEqual(self.game.read_bytes(), b"level 1")
        self.assertFalse(self.extra.exists())
        self.assertEqual((backup.path / "game.dat").read_bytes(), b"level 2")
        self.assertEqual((backup.path / "extra.dat").read_bytes(), b"new")
        self.assertEqual(list_snapshots(self.storage), [backup, self.selected])

    def test_cancel_and_failed_backup_leave_saves_untouched(self):
        self.assertIsNone(self.restore(confirmed=False))
        with patch.object(shutil, "copy2", side_effect=OSError("Disk full")):
            with self.assertRaisesRegex(OSError, "Disk full"):
                self.restore()
        self.assertEqual(self.game.read_bytes(), b"level 2")
        self.assertEqual(self.extra.read_bytes(), b"new")
        self.assertEqual(list_snapshots(self.storage), [self.selected])

    def test_failed_install_rolls_back_and_reports_recovery(self):
        rename = Path.rename

        def fail_install(path, target):
            if target == self.saves and path.name == "saves":
                raise PermissionError("Folder locked")
            return rename(path, target)

        with patch.object(Path, "rename", fail_install):
            with self.assertRaises(RestoreError) as failure:
                self.restore()

        backup = failure.exception.backup
        self.assertIn(str(backup.path), str(failure.exception))
        self.assertIn(str(self.saves), str(failure.exception))
        self.assertEqual(self.game.read_bytes(), b"level 2")
        self.assertEqual(self.extra.read_bytes(), b"new")
        self.assertEqual(list_snapshots(self.storage), [backup, self.selected])
        self.saves.rename(self.root / "old")
        shutil.copytree(backup.path, self.saves)
        self.assertEqual(self.game.read_bytes(), b"level 2")
        self.assertEqual(self.extra.read_bytes(), b"new")

    def test_invalid_folders_and_foreign_snapshot_are_rejected(self):
        for storage in (self.saves, self.saves / "history", self.root, self.root / "other"):
            with self.subTest(storage=storage), self.assertRaises(ValueError):
                restore_snapshot(self.saves, storage, self.selected, confirmed=True)
        self.assertEqual(self.game.read_bytes(), b"level 2")
        self.assertEqual(list_snapshots(self.storage), [self.selected])

    def test_external_link_in_snapshot_is_rejected(self):
        outside = self.root / "external.dat"
        outside.write_bytes(b"external")
        (self.selected.path / "link.dat").hardlink_to(outside)
        with self.assertRaises(RestoreError) as failure:
            self.restore()
        self.assertIsInstance(failure.exception.__cause__, ValueError)
        self.assertEqual(outside.read_bytes(), b"external")
        self.assertEqual(self.game.read_bytes(), b"level 2")
        self.assertFalse((self.saves / "link.dat").exists())

    def test_external_symlink_in_saves_is_rejected(self):
        outside = self.root / "external.dat"
        outside.write_bytes(b"external")
        link = self.saves / "link.dat"
        try:
            link.symlink_to(outside)
        except OSError as error:
            if getattr(error, "winerror", None) == 1314:
                self.skipTest("Windows does not grant symlink creation")
            raise
        with self.assertRaises(ValueError):
            self.restore()
        self.assertTrue(link.is_symlink())
        self.assertEqual(outside.read_bytes(), b"external")
        self.assertEqual(list_snapshots(self.storage), [self.selected])

    def test_failed_restore_copy_keeps_original_tree(self):
        copy_file = shutil.copy2

        def fail_copy(source, destination):
            if self.selected.path in Path(source).parents:
                Path(destination).write_bytes(b"partial")
                raise OSError("Disk full")
            return copy_file(source, destination)

        with patch.object(shutil, "copy2", fail_copy):
            with self.assertRaises(RestoreError) as failure:
                self.restore()
        self.assertEqual(self.game.read_bytes(), b"level 2")
        self.assertEqual(self.extra.read_bytes(), b"new")
        self.assertEqual(list_snapshots(self.storage), [failure.exception.backup, self.selected])
        self.assertFalse(list(self.root.glob(".restore-*")))
