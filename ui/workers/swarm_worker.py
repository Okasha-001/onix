"""
ONIX — Swarm Worker (Background Thread)
Executes the Agent Swarm in a background thread to keep the UI responsive.
"""
from PyQt6.QtCore import QObject, pyqtSignal
from core.agents.agent_swarm import AgentSwarm
from core.agents.agent_base import ExecutionMode
import traceback


class SwarmWorker(QObject):
    """Background worker for multi-agent swarm execution."""

    progress = pyqtSignal(str, str, float)  # agent_name, status, progress_pct
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, query: str, mode_str: str, search_results: list = None,
                 case_id: int = 1, parent=None):
        super().__init__(parent)
        self.query = query
        self.mode_str = mode_str
        self.search_results = search_results or []
        self.case_id = case_id
        
        if "Aggressive" in self.mode_str:
            self.mode = ExecutionMode.AGGRESSIVE
        elif "Stealth" in self.mode_str:
            self.mode = ExecutionMode.STEALTH
        else:
            self.mode = ExecutionMode.LOW_NOISE
        self._task = None

    def start(self):
        from core.dispatcher.task_dispatcher import TaskDispatcher, TaskType, TaskPriority
        self._task = TaskDispatcher.instance().submit(
            callable=self.run,
            task_type=TaskType.AGENT,
            priority=TaskPriority.HIGH,
            name=f"Swarm: {self.query}",
            retryable=False,
        )

    def run(self):
        try:
            swarm = AgentSwarm(mode=self.mode)
            swarm.set_progress_callback(self._on_swarm_progress)
            swarm.build_expanded_pipeline(self.query, self.search_results, case_id=self.case_id)
            
            result = swarm.execute(self.query)
            
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(f"{str(e)}\n{traceback.format_exc()}")

    def _on_swarm_progress(self, agent_name: str, status: str, progress_pct: float):
        self.progress.emit(agent_name, status, progress_pct)
