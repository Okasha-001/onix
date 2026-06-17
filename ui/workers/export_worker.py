"""
ONIX — Export Worker (Background Thread)
Generates reports in background
"""
import json
from pathlib import Path
from PyQt6.QtCore import QObject, pyqtSignal
from core.config.settings import REPORTS_DIR
from core.dispatcher.task_dispatcher import TaskDispatcher, TaskPriority, TaskType


class ExportWorker(QObject):
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, title, fmt, results, analysis, parent=None):
        super().__init__(parent)
        self._title = title
        self._fmt = fmt
        self._results = results
        self._analysis = analysis

    def start(self):
        TaskDispatcher.instance().submit(
            callable=self.run,
            task_type=TaskType.EXPORT,
            priority=TaskPriority.MEDIUM,
            name="report_export",
            retryable=False,
        )

    def run(self):
        try:
            from core.reports.report_generator import ReportGenerator
            gen = ReportGenerator()
            result = gen.generate(
                case_name=self._title,
                query=self._analysis.get("query", "") if isinstance(self._analysis, dict) else "",
                search_type="export",
                results=self._results,
                analysis=self._analysis,
                fmt=self._fmt,
            )
            result["title"] = self._title
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))
            self.finished.emit({"preview": f"Error: {e}", "path": "", "title": self._title, "format": self._fmt})
