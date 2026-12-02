r"""Run the native overlay: .venv\Scripts\python.exe run_overlay.py"""
import sys


def main():
    try:
        from PySide6.QtCore import QLockFile, QStandardPaths
        from PySide6.QtWidgets import QApplication, QMessageBox
    except ImportError:
        print('Cài môi trường overlay trước: python -m pip install -r requirements-overlay.txt')
        return 1
    from pathlib import Path
    from overlay.window import OverlayWindow
    app = QApplication(sys.argv)
    app.setOrganizationName('TFTCopilot'); app.setApplicationName('Overlay')
    app.setQuitOnLastWindowClosed(False)
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    folder.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(folder / 'overlay.lock'))
    if not lock.tryLock(0):
        QMessageBox.information(None, 'TFT Copilot', 'Overlay đã chạy. Nhấn Ctrl+Alt+T hoặc mở biểu tượng T ở khay hệ thống.'); return 0
    try:
        window = OverlayWindow(); window.show()
    except Exception as exc:
        QMessageBox.critical(None, 'Không mở được overlay', str(exc)); return 1
    app.aboutToQuit.connect(lock.unlock)
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
