from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import stat
from tempfile import TemporaryDirectory
from uuid import uuid4


_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
_SNAPSHOT_NAME = re.compile(r"([0-9]{8}T[0-9]{12}Z)-[0-9a-f]{32}")


@dataclass(frozen=True)
class Snapshot:
    path: Path
    created_at: datetime


def _check_links(path: Path) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    attributes = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"Links are not supported: {path}")
    if stat.S_ISREG(info.st_mode) and info.st_nlink > 1:
        raise ValueError(f"Hard links are not supported: {path}")


def _check_path(path: Path) -> None:
    absolute = path.absolute()
    for part in (*reversed(absolute.parents), absolute):
        _check_links(part)


def _check_entries(folder: str, names: list[str]) -> set[str]:
    for name in names:
        _check_links(Path(folder) / name)
    return set()


def _validate_folders(saves: Path, storage: Path) -> tuple[Path, Path]:
    _check_path(saves)
    _check_path(storage)
    source = saves.resolve(strict=True)
    root = storage.resolve()
    if source.is_relative_to(root) or root.is_relative_to(source):
        raise ValueError("Save and snapshot folders must be separate")
    if not source.is_dir():
        raise NotADirectoryError(source)
    return source, root


def _copy_tree(source: Path, destination: Path) -> None:
    _check_path(source)
    shutil.copytree(source, destination, ignore=_check_entries, copy_function=shutil.copy2)


def create_snapshot(saves: Path, storage: Path) -> Snapshot:
    source, root = _validate_folders(saves, storage)

    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root, prefix=".pending-") as pending:
        copy = Path(pending) / "saves"
        _copy_tree(source, copy)
        created_at = datetime.now(timezone.utc)
        name = f"{created_at:{_TIMESTAMP_FORMAT}}-{uuid4().hex}"
        destination = copy.rename(root / name)
    return Snapshot(destination, created_at)


def list_snapshots(storage: Path) -> list[Snapshot]:
    _check_path(storage)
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
