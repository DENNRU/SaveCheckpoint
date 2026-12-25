from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from uuid import uuid4


_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
_SNAPSHOT_NAME = re.compile(r"([0-9]{8}T[0-9]{12}Z)-[0-9a-f]{32}")


@dataclass(frozen=True)
class Snapshot:
    path: Path
    created_at: datetime


def _check_links(path: Path) -> None:
    if path.is_symlink() or path.is_junction():
        raise ValueError(f"Links are not supported: {path}")


def _check_entries(folder: str, names: list[str]) -> set[str]:
    for name in names:
        _check_links(Path(folder) / name)
    return set()


def create_snapshot(saves: Path, storage: Path) -> Snapshot:
    _check_links(saves)
    _check_links(storage)
    source = saves.resolve(strict=True)
    root = storage.resolve()
    if source.is_relative_to(root) or root.is_relative_to(source):
        raise ValueError("Save and snapshot folders must be separate")

    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root, prefix=".pending-") as pending:
        copy = Path(pending) / "saves"
        shutil.copytree(source, copy, ignore=_check_entries, copy_function=shutil.copy2)
        created_at = datetime.now(timezone.utc)
        name = f"{created_at:{_TIMESTAMP_FORMAT}}-{uuid4().hex}"
        destination = copy.rename(root / name)
    return Snapshot(destination, created_at)


def list_snapshots(storage: Path) -> list[Snapshot]:
    _check_links(storage)
    if not storage.exists():
        return []

    history = []
    for path in storage.iterdir():
        match = _SNAPSHOT_NAME.fullmatch(path.name)
        if not match:
            continue
        try:
            created_at = datetime.strptime(match[1], _TIMESTAMP_FORMAT)
        except ValueError:
            continue
        if path.is_symlink() or path.is_junction() or not path.is_dir():
            continue
        history.append(Snapshot(path, created_at.replace(tzinfo=timezone.utc)))
    return sorted(history, key=lambda snapshot: snapshot.created_at, reverse=True)
