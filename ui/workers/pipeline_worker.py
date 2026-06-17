"""
ONIX pipeline worker.

Runs named investigation pipelines in a background Qt thread so the desktop UI
stays responsive while results stream back into the workspace.
"""
from PyQt6.QtCore import QObject, pyqtSignal
import traceback


class PipelineWorker(QObject):
    """Background worker for core.intelligence PipelineExecutor presets."""

    progress = pyqtSignal(str, int, int)  # label, current, total
    stage = pyqtSignal(dict)              # per-stage telemetry (status/runtime/…)
    result_found = pyqtSignal(dict)
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, pipeline_id: str, query: str, case_id: int = 1, parent=None):
        super().__init__(parent)
        self.pipeline_id = pipeline_id
        self.query = query
        self.case_id = case_id
        self._task = None

    def start(self):
        from core.dispatcher.task_dispatcher import TaskDispatcher, TaskType, TaskPriority
        self._task = TaskDispatcher.instance().submit(
            callable=self.run,
            task_type=TaskType.PIPELINE,
            priority=TaskPriority.HIGH,
            name=f"Pipeline: {self.pipeline_id}",
            retryable=False,
        )

    def run(self):
        try:
            from core.pipeline.custom_pipeline_store import load_pipeline

            doc = load_pipeline(self.pipeline_id)
            if doc and doc.get("manual_only"):
                from core.pipeline.wired_pipeline_executor import WiredPipelineExecutor
                try:
                    from core.db.repository import Repository
                    cases = Repository().get_investigation_cases()
                    case_id = cases[0]["id"] if cases else 1
                except Exception:
                    case_id = 1
                executor = WiredPipelineExecutor(case_id=case_id)
                results = executor.execute(
                    self.pipeline_id,
                    self.query,
                    progress_callback=self.progress.emit,
                    result_callback=self.result_found.emit,
                )
            else:
                from core.intelligence.pipeline_engine import PipelineExecutor
                executor = PipelineExecutor()
                results = executor.execute_pipeline(
                    self.pipeline_id,
                    self.query,
                    progress_callback=self.progress.emit,
                    result_callback=self.result_found.emit,
                    case_id=self.case_id,
                    stage_callback=self.stage.emit,
                )
            self.finished.emit(results)
        except Exception as e:
            self.error.emit(f"{e}\n{traceback.format_exc()}")
