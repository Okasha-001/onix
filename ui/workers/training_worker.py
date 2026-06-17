"""
ONIX — Training Worker (Background Thread)

Runs a ModelTrainer job off the UI thread and streams live log lines, progress,
and the final result back to the training dialog. Stop is cooperative for the
simple mode and terminates the subprocess for the advanced mode.
"""
import logging
import threading

from PyQt6.QtCore import QObject, QThread, pyqtSignal, pyqtSlot

logger = logging.getLogger(__name__)


class TrainingRunnable(QObject):
    log = pyqtSignal(str)
    progress = pyqtSignal(int)
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, config: dict):
        super().__init__()
        self._config = config
        self._cancel_event = threading.Event()
        self._trainer = None

    def cancel(self):
        self._cancel_event.set()
        if self._trainer:
            self._trainer.cancel()

    @pyqtSlot()
    def run(self):
        import traceback
        try:
            from core.ai.model_trainer import ModelTrainer
            self._trainer = ModelTrainer(self._config, cancel_event=self._cancel_event)
            result = self._trainer.run(
                log_cb=self.log.emit,
                progress_cb=self.progress.emit,
            )
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(f"{e}\n{traceback.format_exc()}")
            self.finished.emit({"status": "failed", "error": str(e)})


class TrainingWorker(QObject):
    log = pyqtSignal(str)
    progress = pyqtSignal(int)
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self._config = config
        self._thread = None
        self._runnable = None

    def start(self):
        if self._thread and self._thread.isRunning():
            return
        self._thread = QThread()
        self._runnable = TrainingRunnable(self._config)
        self._runnable.moveToThread(self._thread)

        self._thread.started.connect(self._runnable.run)
        self._runnable.log.connect(self.log)
        self._runnable.progress.connect(self.progress)
        self._runnable.error.connect(self.error)
        self._runnable.finished.connect(self.finished)

        self._runnable.finished.connect(self._thread.quit)
        self._runnable.finished.connect(self._runnable.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)

        self._thread.start()

    def stop(self):
        if self._runnable:
            self._runnable.cancel()
        if self._thread and self._thread.isRunning():
            self._thread.quit()
            self._thread.wait(3000)
