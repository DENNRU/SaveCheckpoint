# SaveCheckpoint

SaveCheckpoint is a Windows desktop app for creating and restoring local game save snapshots. It uses Python and PySide6 and remembers one game profile.

![SaveCheckpoint showing three snapshots for a fictional game](docs/savecheckpoint.png)

## Features

- Copy an entire save folder into a separate snapshot folder on demand.
- Browse completed snapshots by local date and time, newest first.
- Back up current saves before restoring a selected version.
- Recover from a failed restore using the backup path and instructions in the error dialog.

## Quick start

**Windows release**

Download the Windows x64 ZIP from [Releases](https://github.com/DENNRU/SaveCheckpoint/releases/latest). Extract the entire archive and run `SaveCheckpoint.exe` inside the `SaveCheckpoint` folder. Keep `_internal` beside the executable.

**From source**

Install Python 3.12 or later and run these commands in PowerShell.

```powershell
git clone https://github.com/DENNRU/SaveCheckpoint.git
cd SaveCheckpoint
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m savecheckpoint
```

## Usage

1. Use **Browse** to choose the game's save folder and a dedicated snapshot folder. Keep the two folders separate. Neither may contain the other.
2. Click **Create snapshot**. Wait for the new entry in **Snapshot history**.
3. Close the game before restoring. Select the desired entry and click **Restore selected**.
4. Review the date and confirm with **Yes**. The app backs up the current folder and then replaces its contents with the selected version. Files added since that snapshot remain in the backup.

For a manual recovery, close the game, move the current save folder aside and copy the backup folder to the original save path. Hover over a history entry to see its folder path.

SaveCheckpoint works with local folders. Cloud storage, Steam Cloud integration, automatic game detection and background monitoring are outside the first release.

## Architecture

The PySide6 window stores the two folder paths with QSettings. A worker thread handles copying and restoring while the window displays progress. The filesystem holds both the save data and the history.

| Path | Responsibility |
| --- | --- |
| `savecheckpoint/__main__.py` | Start the Qt application and event loop |
| `savecheckpoint/window.py` | Folder selection, history, confirmation and worker thread |
| `savecheckpoint/snapshots.py` | Path checks, snapshot storage, backups and recovery |
| `tests/` | Filesystem tests with temporary save folders |
| `pyproject.toml`, `requirements*.txt` | Package metadata and dependencies |
| `build.ps1` | Package the Windows application with PyInstaller |
| `.github/workflows/build.yml` | Run tests and build on Windows |

Each snapshot is a directory named with a UTC timestamp and a unique ID. The app copies files into a temporary directory, then renames the completed copy. History ignores unfinished copies. The app rejects overlapping paths, symbolic links, junctions and hard-linked files.

During restore, the app stages the chosen version next to the save folder. If the replacement fails, it attempts to put the original folder back. A failed backup stops the operation before any saves are changed.

## Tests

Run the automated checks from the repository root after setting up the virtual environment.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests cover snapshot history, partial writes, cancellation, recovery and path validation. Windows may skip the symbolic link test if the account lacks permission to create links.

### Try a restore

Create two empty folders and a sample save in PowerShell.

```powershell
$demo = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid()))
New-Item -ItemType Directory -Path "$demo\Saves", "$demo\Snapshots"
Set-Content "$demo\Saves\game.txt" "Level 1"
$demo.FullName
```

1. In SaveCheckpoint, browse to the demo's **Saves** and **Snapshots** folders.
2. Click **Create snapshot** and wait for the dated entry.
3. Run `Set-Content "$demo\Saves\game.txt" "Level 2"` in the same PowerShell session.
4. Select the entry, click **Restore selected**, and confirm with **Yes**.
5. Run `Get-Content "$demo\Saves\game.txt"` to verify that it reads `Level 1`. The newest snapshot contains the backup with `Level 2`.

## Build for Windows

Use the virtual environment from the source setup. The build script replaces the previous output in `dist\SaveCheckpoint`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\build.ps1
.\dist\SaveCheckpoint\SaveCheckpoint.exe
```

To share the build, archive the entire `dist\SaveCheckpoint` folder. It contains the executable, Python runtime and Qt libraries.
