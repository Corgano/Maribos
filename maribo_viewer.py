"""
Maribo Pipeline Test Harness + Artifact Viewer
"""
import os
import sys
import glob
import subprocess
from pathlib import Path

from PIL import Image, ImageChops

from PySide6.QtCore import Qt, QTimer, QProcess, Signal
from PySide6.QtGui import QPixmap, QFont, QAction, QPainter, QWheelEvent, QColor, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QLabel, QPushButton, QComboBox, QCheckBox,
    QPlainTextEdit, QSplitter, QScrollArea, QGridLayout, QFrame,
    QSizePolicy, QStatusBar, QMenu, QGraphicsView, QGraphicsScene, QGraphicsPixmapItem
)

BASE_DIR = Path(r"C:\Modding\Palworld\Maribos")
BLENDER_EXE = r"C:\Program Files\Blender Foundation\Blender 4.3\blender.exe"
BLENDER_PYTHON = r"C:\Program Files\Blender Foundation\Blender 4.3\4.3\python\bin\python.exe"
BLENDER_SCRIPT = str(BASE_DIR / "blender_convert.py")


def load_pixmap(path, max_size=(800, 800)):
    if not path or not os.path.isfile(path):
        return None
    pix = QPixmap(path)
    if pix.isNull():
        return None
    return pix.scaled(max_size[0], max_size[1], Qt.KeepAspectRatio, Qt.SmoothTransformation)


class ZoomableImage(QGraphicsView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item = QGraphicsPixmapItem()
        self._scene.addItem(self._pixmap_item)
        self.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.StyledPanel)
        self._min_zoom = 0.1
        self._zoom = 1.0
        self._path = None
        self._sync_suppress = False
        self._sync_group = []

    def set_image(self, path):
        self._path = path
        pix = load_pixmap(path)
        if pix is None:
            self._pixmap_item.setPixmap(QPixmap())
            return
        self._pixmap_item.setPixmap(pix)
        self._scene.setSceneRect(self._pixmap_item.boundingRect())
        self._zoom = 1.0
        self.fit_in_view()

    def fit_in_view(self):
        rect = self._scene.sceneRect()
        if rect.isEmpty():
            return
        self.fitInView(rect, Qt.KeepAspectRatio)
        self._zoom = self.transform().m11()
        self._min_zoom = self._zoom * 0.9
        if not self._sync_suppress:
            for other in self._sync_group:
                if other is not self:
                    other._sync_state(self)

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        if not self._sync_suppress:
            for other in self._sync_group:
                if other is not self:
                    other._sync_state(self)

    def wheelEvent(self, event):
        factor = 1.15 ** (event.angleDelta().y() / 120.0)
        new_zoom = self._zoom * factor
        if new_zoom < self._min_zoom:
            factor = self._min_zoom / self._zoom
        self.scale(factor, factor)
        self._zoom *= factor
        if not self._sync_suppress:
            for other in self._sync_group:
                if other is not self:
                    other._sync_state(self)
        event.accept()

    def _sync_state(self, source):
        self._sync_suppress = True
        self.resetTransform()
        self.scale(source._zoom, source._zoom)
        self._zoom = source._zoom
        center = source.mapToScene(source.viewport().rect().center())
        self.centerOn(center)
        self._sync_suppress = False

    def mouseDoubleClickEvent(self, event):
        super().mouseDoubleClickEvent(event)
        if self._path:
            subprocess.Popen(['explorer', '/select,', self._path])


class ImageFrame(QFrame):
    def __init__(self, label_text, border_color=None, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        if border_color:
            self.setStyleSheet(f"QFrame {{ border: 3px solid {border_color}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.label = QLabel(label_text)
        self.label.setAlignment(Qt.AlignCenter)
        f = self.label.font()
        f.setBold(True)
        self.label.setFont(f)
        self.image = QLabel("(no image)")
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setMinimumSize(200, 200)
        self.image.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.image.setContextMenuPolicy(Qt.CustomContextMenu)
        self.image.customContextMenuRequested.connect(self._show_context_menu)
        self._path = None
        layout.addWidget(self.label)
        layout.addWidget(self.image)

    def set_image(self, path):
        self._path = path
        pix = load_pixmap(path)
        if pix:
            self.image.setPixmap(pix)
            self.image.setToolTip(str(path))
        else:
            self.image.setText(f"(no image)\n{os.path.basename(path) if path else ''}")
            self.image.setPixmap(QPixmap())

    def _show_context_menu(self, pos):
        if not self._path:
            return
        menu = QMenu(self)
        open_loc = QAction("Open location", self)
        open_loc.triggered.connect(self._open_location)
        menu.addAction(open_loc)
        menu.exec(self.image.mapToGlobal(pos))

    def _open_location(self):
        if self._path:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self._path)])


class UVCompareTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.header = QHBoxLayout()
        self.header.addWidget(QLabel("Mouth UV Overlay"), 1, Qt.AlignCenter)
        self.header.addWidget(QLabel("Eye UV Overlay"), 1, Qt.AlignCenter)
        layout.addLayout(self.header)
        self.splitter = QSplitter(Qt.Horizontal)
        self.mouth_view = ZoomableImage()
        self.mouth_view.setMinimumWidth(50)
        self.eye_view = ZoomableImage()
        self.eye_view.setMinimumWidth(50)
        self.splitter.addWidget(self.mouth_view)
        self.splitter.addWidget(self.eye_view)
        layout.addWidget(self.splitter, 1)

    def load(self, maribo_name, base_dir, debug_dir=None):
        def _find(keyword):
            for d in (debug_dir, base_dir):
                if not d:
                    continue
                pattern = os.path.join(d, f"*{keyword}*_debug_uv_overlay.png")
                files = sorted(glob.glob(pattern))
                if files:
                    return files[0]
            return None
        self.mouth_view.set_image(_find("Mouth_BC") or "")
        self.eye_view.set_image(_find("Eye_BC") or "")


class ScreenshotTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.header = QHBoxLayout()
        self.header.addWidget(QLabel("BEFORE"), 1, Qt.AlignCenter)
        self.header.addWidget(QLabel("AFTER"), 1, Qt.AlignCenter)
        self.header.addWidget(QLabel("DELTA"), 1, Qt.AlignCenter)
        layout.addLayout(self.header)
        self.viewer_row = QWidget()
        self.viewer_layout = QHBoxLayout(self.viewer_row)
        self.viewer_layout.setContentsMargins(0, 0, 0, 0)
        self.before_view = ZoomableImage()
        self.after_view = ZoomableImage()
        self.delta_view = ZoomableImage()
        self.viewer_layout.addWidget(self.before_view)
        self.viewer_layout.addWidget(self.after_view)
        self.viewer_layout.addWidget(self.delta_view)
        sync_group = [self.before_view, self.after_view, self.delta_view]
        for v in sync_group:
            v._sync_group = sync_group
        layout.addWidget(self.viewer_row, 1)

    def load(self, maribo_name, base_dir, debug_dir=None):
        def _find(name):
            for d in (debug_dir, base_dir):
                p = os.path.join(d, name) if d else None
                if p and os.path.isfile(p):
                    return p
            return None
        self.before_view.set_image(_find(f"TEST_{maribo_name}_BEFORE.png") or "")
        self.after_view.set_image(_find(f"TEST_{maribo_name}_AFTER.png") or "")
        self.delta_view.set_image(_find(f"TEST_{maribo_name}_DELTA.png") or "")


class ConsoleTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(QFont("Consolas", 9))
        self.log.setMaximumBlockCount(10000)
        self.log.setStyleSheet("QPlainTextEdit { background-color: #1e1e1e; color: #d4d4d4; }")
        layout.addWidget(self.log, 1)
        btn_layout = QHBoxLayout()
        self.clear_btn = QPushButton("Clear")
        self.clear_btn.clicked.connect(self._clear)
        btn_layout.addStretch()
        btn_layout.addWidget(self.clear_btn)
        layout.addLayout(btn_layout)
        self._buf = ""

        self._colors = {
            '?': (145, 61, 255),   # purple  — info
            '>': (61, 171, 255),   # blue    — step
            '~': (126, 199, 255),  # lt blue — detail
            '+': (57, 182, 57),    # green   — success
            '-': (219, 141, 38),   # orange  — warning
            '!': (194, 58, 58),    # red     — error
        }

    def _colorize(self, text):
        cursor = self.log.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        lines = text.split('\n')
        for i, line in enumerate(lines):
            if i > 0:
                cursor.insertBlock()
            key = line[0] if line else ''
            rgb = self._colors.get(key)
            if rgb:
                cf = QTextCharFormat()
                cf.setForeground(QColor(*rgb))
                cursor.insertText(line, cf)
            else:
                cursor.insertText(line)

    def _clear(self):
        self.log.clear()
        self._buf = ""

    def write(self, text):
        self._colorize(text)
        self._scroll_bottom()

    def _scroll_bottom(self):
        cursor = self.log.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.log.setTextCursor(cursor)

    def flush_buf(self):
        if self._buf.strip():
            self.write(self._buf)
        self._buf = ""

    def feed(self, chunk):
        self._buf += chunk
        lines = self._buf.split('\n')
        for line in lines[:-1]:
            self.write(line + '\n')
        self._buf = lines[-1]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Maribo Pipeline Viewer")
        self.resize(1200, 800)

        # Tabs
        tabs = QTabWidget()
        self.uv_compare_tab = UVCompareTab()
        self.screenshot_tab = ScreenshotTab()
        self.console_tab = ConsoleTab()
        tabs.addTab(self.uv_compare_tab, "UV Compare")
        tabs.addTab(self.screenshot_tab, "Screenshots")
        tabs.addTab(self.console_tab, "Console")
        self.setCentralWidget(tabs)
        self.tabs = tabs

        # Toolbar
        toolbar = self.addToolBar("Controls")
        toolbar.addWidget(QLabel("Maribo:"))
        self.maribo_selector = QComboBox()
        self.maribo_selector.setEditable(True)
        self.maribo_selector.setPlaceholderText("select or type maribo name...")
        self.maribo_selector.currentTextChanged.connect(self._on_maribo_changed)
        self._populate_list()
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("Ready")
        idx = self.maribo_selector.findText("wizbunny", Qt.MatchFixedString)
        if idx >= 0:
            self.maribo_selector.setCurrentIndex(idx)
        self.current_maribo = self.maribo_selector.currentText().strip()
        self.refresh_all()
        toolbar.addWidget(self.maribo_selector)

        self.show_blender_cb = QCheckBox(" Show Blender ")
        self.show_blender_cb.setChecked(False)
        cb_container = QWidget()
        cb_layout = QHBoxLayout(cb_container)
        cb_layout.setContentsMargins(8, 0, 8, 0)
        cb_layout.addWidget(self.show_blender_cb)
        toolbar.addWidget(cb_container)

        self.run_btn = QPushButton("Convert")
        self.run_btn.clicked.connect(self._run_test)
        toolbar.addWidget(self.run_btn)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self._cancel_test)
        self.cancel_btn.setVisible(False)
        toolbar.addWidget(self.cancel_btn)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh_all)
        toolbar.addWidget(self.refresh_btn)

        toolbar.addSeparator()
        self.all_btn = QPushButton("Process All")
        self.all_btn.clicked.connect(self._process_all)
        toolbar.addWidget(self.all_btn)

        # Process & timers
        self.process = None
        self.poll_timer = QTimer()
        self.poll_timer.setInterval(1000)
        self.poll_timer.timeout.connect(self._poll_artifacts)
        self.current_maribo = self.maribo_selector.currentText().strip() or ""
        self._tracked_mtimes = {}

    def _populate_list(self):
        for entry in sorted(os.listdir(BASE_DIR)):
            p = BASE_DIR / entry
            if p.is_dir() and not entry.startswith('.'):
                if (p / "mesh").is_dir() and list((p / "mesh").glob("*.psk")):
                    self.maribo_selector.addItem(entry)

    def _on_maribo_changed(self, name):
        self.current_maribo = name.strip()
        self.refresh_all()

    def _process_all(self):
        if self.process and self.process.state() == QProcess.Running:
            return
        self.console_tab.write(f"\n{'='*60}")
        self.console_tab.write(f"  Processing ALL maribos")
        self.console_tab.write(f"{'='*60}\n")
        self.tabs.setCurrentWidget(self.console_tab)
        QApplication.processEvents()

        import subprocess as sp
        sp.run([BLENDER_PYTHON, "-m", "pip", "install", "pillow"], capture_output=True)

        cmd = [BLENDER_EXE]
        if not self.show_blender_cb.isChecked():
            cmd.append("--background")
        cmd.extend(["--python", BLENDER_SCRIPT, "--", str(BASE_DIR), "--force", "--test"])
        self.console_tab.write(f"> {' '.join(cmd)}\n")

        self.process = QProcess()
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._on_proc_stdout)
        self.process.finished.connect(self._on_process_all_finished)
        self.process.start(cmd[0], cmd[1:])

        self.run_btn.setEnabled(False)
        self.all_btn.setEnabled(False)
        self.cancel_btn.setVisible(True)
        self.status.showMessage("Processing all maribos...")
        self._tracked_mtimes.clear()
        self.poll_timer.start()

    def _on_process_all_finished(self, exit_code):
        self.poll_timer.stop()
        self.console_tab.flush_buf()
        status = "SUCCESS" if exit_code == 0 else f"FAILED (exit code {exit_code})"
        self.console_tab.write(f"\n>>> All maribos {status} <<<")
        self.status.showMessage(f"Process all: {status}")
        self.process = None
        self.run_btn.setEnabled(True)
        self.all_btn.setEnabled(True)
        self.cancel_btn.setVisible(False)
        self.refresh_all()

    def _run_test(self):
        maribo = self.current_maribo
        if not maribo:
            self.status.showMessage("Select a maribo first")
            return
        if self.process and self.process.state() == QProcess.Running:
            return

        output_dir = BASE_DIR / maribo / "output"
        existing = list(output_dir.glob(f"{maribo}_*.png")) if output_dir.is_dir() else []
        if existing:
            from PySide6.QtWidgets import QMessageBox
            reply = QMessageBox.question(self, "Re-process?",
                f"{maribo} already has output files.\nRe-process and overwrite?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if reply != QMessageBox.Yes:
                return

        self.tabs.setCurrentWidget(self.console_tab)

        # If user confirmed re-process, tell Blender to force-regenerate
        force_flag = "--force" if existing else ""

        self.console_tab.write(f"\n{'='*60}")
        self.console_tab.write(f"  Starting test for: {maribo}")
        self.console_tab.write(f"{'='*60}\n")
        QApplication.processEvents()

        # Ensure packages
        self.status.showMessage("Ensuring Blender Python packages...")
        import subprocess
        subprocess.run([BLENDER_PYTHON, "-m", "pip", "install", "pillow"],
                       capture_output=True)

        cmd = [BLENDER_EXE]
        if not self.show_blender_cb.isChecked():
            cmd.append("--background")
        parts = [str(BASE_DIR), "--test", maribo]
        if force_flag:
            parts.insert(1, force_flag)
        cmd.extend(["--python", BLENDER_SCRIPT, "--"] + parts)

        self.console_tab.write(f"> {' '.join(cmd)}\n")

        self.process = QProcess()
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._on_proc_stdout)
        self.process.finished.connect(self._on_proc_finished)
        self.process.start(cmd[0], cmd[1:])

        self.run_btn.setEnabled(False)
        self.all_btn.setEnabled(False)
        self.cancel_btn.setVisible(True)
        self.status.showMessage(f"Running test for: {maribo}")

        self._tracked_mtimes.clear()
        self.poll_timer.start()

    def _on_proc_stdout(self):
        data = self.process.readAllStandardOutput().data().decode('utf-8', errors='replace')
        if data:
            self.console_tab.feed(data)

    def _on_proc_finished(self, exit_code):
        self.poll_timer.stop()
        self.console_tab.flush_buf()

        status = "SUCCESS" if exit_code == 0 else f"FAILED (exit code {exit_code})"
        self.console_tab.write(f"\n>>> Test {status} <<<")
        self.status.showMessage(f"Test {status}")

        self.process = None
        self.run_btn.setEnabled(True)
        self.all_btn.setEnabled(True)
        self.cancel_btn.setVisible(False)
        self.refresh_all()

    def _cancel_test(self):
        if self.process and self.process.state() == QProcess.Running:
            self.process.kill()
            self.console_tab.write("\n! Process cancelled by user")
            self.process = None
            self.run_btn.setEnabled(True)
            self.all_btn.setEnabled(True)
            self.cancel_btn.setVisible(False)
            self.poll_timer.stop()
            self.refresh_all()

    def _artifacts_base(self, maribo):
        return str(BASE_DIR / maribo / "output")

    def _artifacts_debug(self, maribo):
        d = BASE_DIR / maribo / "debug"
        return str(d) if d.is_dir() else None

    def _poll_artifacts(self):
        maribo = self.current_maribo
        if not maribo:
            return
        changed = False
        for folder in (BASE_DIR / maribo / "output", BASE_DIR / maribo / "debug"):
            if not folder.is_dir():
                continue
            for f in folder.glob(f"TEST_{maribo}_*.png"):
                mtime = os.path.getmtime(f)
                if self._tracked_mtimes.get(str(f)) != mtime:
                    self._tracked_mtimes[str(f)] = mtime
                    changed = True
            for f in folder.glob("*_debug_uv_overlay.png"):
                mtime = os.path.getmtime(f)
                if self._tracked_mtimes.get(str(f)) != mtime:
                    self._tracked_mtimes[str(f)] = mtime
                    changed = True
        if changed:
            self.refresh_artifacts(maribo)
            self.status.showMessage(f"Artifacts updated for: {maribo}")

    def refresh_all(self):
        maribo = self.current_maribo
        if not maribo:
            self.status.showMessage("Select a maribo to view artifacts")
            return
        has_output = (BASE_DIR / maribo / "output").is_dir()
        has_debug = (BASE_DIR / maribo / "debug").is_dir()
        if not has_output and not has_debug:
            self.status.showMessage(f"No output or debug directory for '{maribo}'")
            self.uv_compare_tab.load(maribo, str(BASE_DIR / maribo / "output"))
            self.screenshot_tab.load(maribo, str(BASE_DIR / maribo / "output"))
            return
        self.refresh_artifacts(maribo)
        n = 0
        for folder in (BASE_DIR / maribo / "output", BASE_DIR / maribo / "debug"):
            if folder.is_dir():
                n += len(list(folder.glob(f"TEST_{maribo}_*.png")))
        self.status.showMessage(f"{maribo}: {n} test artifacts loaded")

    def refresh_artifacts(self, maribo):
        base_dir = self._artifacts_base(maribo)
        debug_dir = self._artifacts_debug(maribo)
        self.uv_compare_tab.load(maribo, base_dir, debug_dir)
        self.screenshot_tab.load(maribo, base_dir, debug_dir)


def launch_viewer(maribo_name=None, block=True):
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    app.setApplicationName("Maribo Viewer")
    app.setStyleSheet("""
        QMainWindow, QWidget { background-color: #2d2d30; color: #d4d4d4; }
        QTabWidget::pane { background-color: #1e1e1e; border: 1px solid #3c3c3c; }
        QTabBar::tab { background-color: #2d2d30; color: #d4d4d4; padding: 6px 14px; border: 1px solid #3c3c3c; border-bottom: none; }
        QTabBar::tab:selected { background-color: #1e1e1e; }
        QComboBox { background-color: #3c3c3c; color: #d4d4d4; border: 1px solid #555; padding: 3px; }
        QComboBox QAbstractItemView { background-color: #3c3c3c; color: #d4d4d4; selection-background-color: #094771; }
        QPushButton { background-color: #3c3c3c; color: #d4d4d4; border: 1px solid #555; padding: 4px 12px; }
        QPushButton:hover { background-color: #505050; }
        QPushButton:disabled { color: #666; }
        QCheckBox { color: #d4d4d4; spacing: 6px; }
        QLabel { color: #d4d4d4; }
        QStatusBar { background-color: #007acc; color: white; }
        QFrame { border-color: #3c3c3c; }
        QPlainTextEdit { background-color: #1e1e1e; color: #d4d4d4; border: 1px solid #3c3c3c; }
        QScrollBar:vertical { background: #1e1e1e; width: 10px; }
        QScrollBar::handle:vertical { background: #555; min-height: 20px; }
        QScrollBar:horizontal { background: #1e1e1e; height: 10px; }
        QScrollBar::handle:horizontal { background: #555; min-width: 20px; }
    """)
    win = MainWindow()
    if maribo_name:
        idx = win.maribo_selector.findText(maribo_name)
        if idx >= 0:
            win.maribo_selector.setCurrentIndex(idx)
        else:
            win.maribo_selector.setCurrentText(maribo_name)
        win.current_maribo = maribo_name
        win.refresh_all()
    win.show()
    if block:
        sys.exit(app.exec())
    return win


if __name__ == "__main__":
    maribo_arg = sys.argv[1] if len(sys.argv) > 1 else None
    launch_viewer(maribo_arg)
