# SaveCheckpoint

SaveCheckpoint is a Windows desktop app built with Python and PySide6.
It keeps dated snapshots of game saves in a separate folder and restores an earlier version.

## First release

The app remembers one local profile. Choose separate folders for saves and snapshots.
Neither folder may contain the other. Snapshots are manual, and the history shows the newest first.
Before restoring, close the game. After confirmation, the app backs up the current saves before replacing them.

Cloud storage, Steam Cloud integration, automatic game detection, and background monitoring are outside the first release.

## Run from source

Use Python 3.12 or later. Run these commands in PowerShell from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m savecheckpoint
```

## Build for Windows

Create the virtual environment as above, then install the build tools and run the script.

```powershell
.\.venv\Scripts\python.exe -m pip install ".[build]"
.\build.ps1
.\dist\SaveCheckpoint\SaveCheckpoint.exe
```

The script replaces the previous build in `dist\SaveCheckpoint`. Keep the entire folder together when moving the app. Launch `SaveCheckpoint.exe` from that folder.

## Try a restore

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
