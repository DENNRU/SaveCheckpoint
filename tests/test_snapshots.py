from datetime import timezone
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from savecheckpoint.snapshots import create_snapshot, list_snapshots


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.saves = Path(workspace.name) / "saves"
        self.storage = Path(workspace.name) / "history"
        (self.saves / "slot").mkdir(parents=True)
        self.save = self.saves / "slot" / "game.dat"
        self.save.write_bytes(b"level 1")

    def test_history_preserves_versions_and_dates(self):
        self.assertEqual(list_snapshots(self.storage), [])
        first = create_snapshot(self.saves, self.storage)
        self.save.write_bytes(b"level 2")
        second = create_snapshot(self.saves, self.storage)

        self.assertEqual(list_snapshots(self.storage), [second, first])
        self.assertEqual(first.created_at.tzinfo, timezone.utc)
        self.assertEqual((first.path / "slot/game.dat").read_bytes(), b"level 1")
        self.assertEqual((second.path / "slot/game.dat").read_bytes(), b"level 2")

    def test_partial_write_stays_out_of_history(self):
        first = create_snapshot(self.saves, self.storage)
        interrupted = self.storage / ".pending-interrupted"
        interrupted.mkdir()

        def fail_write(source, destination, **kwargs):
            Path(destination).write_bytes(b"partial")
            self.assertEqual(list_snapshots(self.storage), [first])
            raise OSError("Disk full")

        with patch.object(shutil, "copy2", side_effect=fail_write):
            with self.assertRaisesRegex(OSError, "Disk full"):
                create_snapshot(self.saves, self.storage)

        self.assertEqual(list_snapshots(self.storage), [first])
        self.assertEqual(list(self.storage.glob(".pending-*")), [interrupted])

    def test_overlapping_folders_are_rejected(self):
        for storage in (self.saves, self.saves / "history", self.saves.parent):
            with self.subTest(storage=storage), self.assertRaises(ValueError):
                create_snapshot(self.saves, storage)
