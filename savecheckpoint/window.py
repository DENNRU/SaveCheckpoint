from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QThread
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from savecheckpoint.snapshots import (
    RestoreError,
    Snapshot,
    create_snapshot,
    list_snapshots,
    restore_snapshot,
)


_STYLE = """
QWidget { background: #f3f6f8; color: #233346; font: 10pt "Segoe UI"; }
QLabel#title { font-size: 22pt; font-weight: 600; color: #14283d; }
QLabel#heading { font-size: 13pt; font-weight: 600; }
QLabel#status { color: #465e71; }
QLineEdit, QListWidget {
    background: white;
    border: 1px solid #cbd6df;
    border-radius: 6px;
    padding: 8px;
}
QListWidget::item { padding: 10px; border-bottom: 1px solid #e6edf2; }
QListWidget::item:selected { background: #d7efed; color: #124a49; }
QPushButton {
    background: white;
    border: 1px solid #b9c9d4;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 600;
}
QPushButton:hover { background: #e6eef4; }
QPushButton#primary { background: #096b65; color: white; border-color: #096b65; }
QPushButton#primary:hover { background: #07534f; }
QPushButton:focus, QListWidget:focus { border-color: #14837b; }
QPushButton:disabled, QPushButton#primary:disabled {
    color: #647585;
    background: #e5ebef;
    border-color: #d7e0e6;
}
"""


def _date(snapshot: Snapshot) -> str:
    return snapshot.created_at.astimezone().strftime("%d %b %Y, %H:%M:%S.%f")[:-3]


class SnapshotTask(QThread):
    def __init__(self, saves: Path, storage: Path, selected: Snapshot | None):
        super().__init__()
        self.saves = saves
        self.storage = storage
        self.selected = selected
        self.error = None

    def run(self):
        try:
            if self.selected is None:
                create_snapshot(self.saves, self.storage)
            else:
                restore_snapshot(self.saves, self.storage, self.selected, confirmed=True)
        except (OSError, ValueError, RestoreError) as error:
            self.error = error


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SaveCheckpoint")
        self.setMinimumSize(580, 440)
        self.resize(720, 540)
        self.setStyleSheet(_STYLE)
        self.settings = QSettings("SaveCheckpoint", "SaveCheckpoint")
        self.task = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)
        title = QLabel("SaveCheckpoint")
        title.setObjectName("title")
        layout.addWidget(title)

        folders = QGridLayout()
        folders.setSpacing(10)
        self.saves = self._folder(folders, 0, "Save folder", "saves")
        self.storage = self._folder(folders, 1, "Snapshot folder", "storage")
        layout.addLayout(folders)
        layout.addSpacing(6)

        actions = QHBoxLayout()
        heading = QLabel("Snapshot history")
        heading.setObjectName("heading")
        actions.addWidget(heading, 1)
        self.create = QPushButton("Create snapshot")
        self.create.setObjectName("primary")
        self.create.clicked.connect(self._create)
        actions.addWidget(self.create)
        layout.addLayout(actions)

        self.history = QListWidget()
        self.history.itemSelectionChanged.connect(self._update_actions)
        layout.addWidget(self.history, 1)

        footer = QHBoxLayout()
        self.status = QLabel()
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)
        self.restore = QPushButton("Restore selected")
        self.restore.clicked.connect(self._restore)
        footer.addWidget(self.restore)
        layout.addLayout(footer)
        self._refresh()

    def _folder(self, layout, row, label, key):
        field = QLineEdit(self.settings.value(key, "", type=str))
        field.setReadOnly(True)
        field.setAccessibleName(label)
        field.setPlaceholderText("Choose a folder")
        button = QPushButton("Browse...")
        button.setAccessibleName(f"Browse for {label.lower()}")
        button.clicked.connect(lambda: self._browse(field, key, label))
        layout.addWidget(QLabel(label), row, 0)
        layout.addWidget(field, row, 1)
        layout.addWidget(button, row, 2)
        return field

    def _browse(self, field, key, label):
        folder = QFileDialog.getExistingDirectory(self, label, field.text())
        if folder:
            field.setText(folder)
            self.settings.setValue(key, folder)
            self._refresh()

    def _update_actions(self):
        ready = bool(self.saves.text() and self.storage.text())
        self.create.setEnabled(ready)
        self.restore.setEnabled(ready and bool(self.history.selectedItems()))

    def _refresh(self):
        self.history.clear()
        if not self.saves.text() or not self.storage.text():
            self.status.setText("Choose separate folders for saves and snapshots.")
        else:
            try:
                snapshots = list_snapshots(Path(self.storage.text()))
            except (OSError, ValueError) as error:
                self.status.setText(str(error))
            else:
                for snapshot in snapshots:
                    item = QListWidgetItem(_date(snapshot))
                    item.setData(Qt.ItemDataRole.UserRole, snapshot)
                    item.setToolTip(str(snapshot.path))
                    self.history.addItem(item)
                self.status.setText("Select a snapshot to restore." if snapshots else "No snapshots yet.")
        self._update_actions()

    def _create(self):
        self._start(None)

    def _restore(self):
        snapshot = self.history.selectedItems()[0].data(Qt.ItemDataRole.UserRole)
        answer = QMessageBox.question(
            self,
            "Restore snapshot",
            f"Close the game before restoring.\n\nRestore the snapshot from {_date(snapshot)}? "
            "Your current saves will be backed up first, then replaced.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._start(snapshot)

    def _start(self, selected):
        self.task = SnapshotTask(Path(self.saves.text()), Path(self.storage.text()), selected)
        self.task.finished.connect(self._finished)
        self.status.setText("Restoring saves..." if selected else "Creating snapshot...")
        self.setEnabled(False)
        self.task.start()

    def _finished(self):
        task = self.task
        self.task = None
        self.setEnabled(True)
        self._refresh()
        if task.error:
            self.status.setText("Restore failed." if task.selected else "Snapshot failed.")
            QMessageBox.critical(self, "SaveCheckpoint", str(task.error))
        elif task.selected:
            self.status.setText("Saves restored. Your backup is at the top of the history.")
        else:
            self.status.setText("Snapshot created.")

    def closeEvent(self, event):
        if self.task is not None:
            event.ignore()
        else:
            super().closeEvent(event)
