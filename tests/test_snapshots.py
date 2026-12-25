from datetime import timezone
from pathlib import Path
import os
import shutil
import subprocess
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

    def test_relative_storage_returns_the_same_snapshot(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            storage = Path(folder).relative_to(Path.cwd())
            snapshot = create_snapshot(self.saves, storage)
            self.assertEqual(list_snapshots(storage), [snapshot])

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

    def test_hard_link_to_external_file_is_rejected(self):
        outside = self.saves.parent / "outside.dat"
        outside.write_bytes(b"external")
        (self.saves / "link.dat").hardlink_to(outside)
        with self.assertRaises(ValueError):
            create_snapshot(self.saves, self.storage)
        self.assertEqual(list_snapshots(self.storage), [])

    @unittest.skipUnless(os.name == "nt", "Windows junctions")
    def test_junction_in_storage_parent_is_rejected(self):
        outside = self.saves.parent / "outside"
        outside.mkdir()
        link = self.saves.parent / "link"
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], check=True)
        with self.assertRaises(ValueError):
            create_snapshot(self.saves, link / "history")
        self.assertFalse((outside / "history").exists())
