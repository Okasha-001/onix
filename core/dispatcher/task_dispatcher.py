"""
ONIX — Central Task Dispatcher
================================
Centralized prioritized task queue for all desktop background work.

The TaskDispatcher is a singleton that:
  - Manages all async operations across the application
  - Supports priority queuing (HIGH > MEDIUM > LOW)
  - Enforces concurrency limits per task type
  - Provides progress reporting via Qt signals
  - Supports cancel/pause operations
  - Routes tasks to the appropriate executor (thread pool or asyncio)

Architecture:
  GUI Thread → TaskDispatcher.submit() → Internal Queue → Worker Pool → Result Signal
"""
import time
import asyncio
import logging
import threading
import queue
import itertools
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional, Callable, Any
from concurrent.futures import ThreadPoolExecutor, Future
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

try:
    from PyQt6.QtCore import QObject, pyqtSignal
    HAS_PYQT = True
except ImportError:
    HAS_PYQT = False

if HAS_PYQT:
    class TaskDispatcherBridge(QObject):
        task_progress = pyqtSignal(str, object, object, str)  # task_id, current, total, message
        task_result = pyqtSignal(str, object)        # task_id, result
        task_error = pyqtSignal(str, str)            # task_id, error_str
        task_completed = pyqtSignal(str)             # task_id

        def __init__(self, dispatcher):
            super().__init__()
            self.dispatcher = dispatcher
            self.task_progress.connect(self._handle_progress)
            self.task_result.connect(self._handle_result)
            self.task_error.connect(self._handle_error)
            self.task_completed.connect(self._handle_complete)

        def _handle_progress(self, task_id, current, total, message):
            task = self.dispatcher.get_task(task_id)
            if task and task.on_progress:
                try:
                    task.on_progress(current, total, message)
                except Exception as e:
                    logger.warning("Error in progress callback: %s", e)

        def _handle_result(self, task_id, result):
            task = self.dispatcher.get_task(task_id)
            if task and task.on_result:
                try:
                    task.on_result(result)
                except Exception as e:
                    logger.warning("Error in result callback: %s", e)

        def _handle_error(self, task_id, error_str):
            task = self.dispatcher.get_task(task_id)
            if task and task.on_error:
                try:
                    task.on_error(error_str)
                except Exception as e:
                    logger.warning("Error in error callback: %s", e)

        def _handle_complete(self, task_id):
            task = self.dispatcher.get_task(task_id)
            if task and task.on_complete:
                try:
                    task.on_complete()
                except Exception as e:
                    logger.warning("Error in complete callback: %s", e)
else:
    TaskDispatcherBridge = None


# ═══════════════════════════════════════════════════════════════
# Task Types and Priorities
# ═══════════════════════════════════════════════════════════════

class TaskType(str, Enum):
    """Categories of tasks managed by the dispatcher."""
    SEARCH = "search"
    DOWNLOAD = "download"
    OCR = "ocr"
    GEO = "geo"
    GRAPH = "graph"
    AGENT = "agent"
    PIPELINE = "pipeline"
    ANALYSIS = "analysis"
    EXPORT = "export"
    FORENSIC = "forensic"
    EVIDENCE = "evidence"
    GENERAL = "general"


class TaskPriority(int, Enum):
    """Task execution priority (lower number = higher priority)."""
    CRITICAL = 0
    HIGH = 1
    MEDIUM = 2
    LOW = 3
    BACKGROUND = 4


class TaskStatus(str, Enum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PAUSED = "paused"


# ═══════════════════════════════════════════════════════════════
# Task Definition
# ═══════════════════════════════════════════════════════════════

@dataclass
class TaskDefinition:
    """A task submitted to the dispatcher."""
    task_id: str = ""
    task_type: str = TaskType.GENERAL
    priority: int = TaskPriority.MEDIUM
    name: str = ""
    description: str = ""
    callable: Optional[Callable] = None
    args: tuple = ()
    kwargs: dict = field(default_factory=dict)
    # Callbacks
    on_progress: Optional[Callable] = None   # (current, total, message)
    on_result: Optional[Callable] = None     # (result_data)
    on_error: Optional[Callable] = None      # (error_string)
    on_complete: Optional[Callable] = None   # ()
    # Metadata
    case_id: Optional[int] = None
    entity_uuid: str = ""
    retryable: bool = True
    max_retries: int = 2
    timeout: float = 60.0
    # Internal state
    status: str = TaskStatus.PENDING
    result: Any = None
    error: str = ""
    created_at: str = ""
    started_at: str = ""
    completed_at: str = ""
    retries: int = 0
    _future: Optional[Future] = field(default=None, repr=False)
    _cancelled: bool = False

    def __post_init__(self):
        if not self.task_id:
            import uuid
            self.task_id = str(uuid.uuid4())[:12]
        if not self.created_at:
            self.created_at = datetime.now(timezone.utc).isoformat()

    def __lt__(self, other):
        """For priority queue ordering."""
        return self.priority < other.priority

    def cancel(self):
        """Request cancellation of this task."""
        self._cancelled = True
        if self._future and not self._future.done():
            self._future.cancel()

    @property
    def is_cancelled(self) -> bool:
        return self._cancelled


# ═══════════════════════════════════════════════════════════════
# Task Dispatcher (Singleton)
# ═══════════════════════════════════════════════════════════════

class TaskDispatcher:
    """
    Central task queue managing all async operations.
    
    Usage:
        dispatcher = TaskDispatcher.instance()
        task = dispatcher.submit(
            callable=my_function,
            args=(query,),
            task_type=TaskType.SEARCH,
            priority=TaskPriority.HIGH,
            on_result=handle_result,
            on_error=handle_error,
        )
        # Or cancel it:
        dispatcher.cancel(task.task_id)
    """

    _instance = None
    _lock = threading.Lock()

    USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
    ]

    # Concurrency limits per task type
    DEFAULT_CONCURRENCY = {
        TaskType.SEARCH: 3,
        TaskType.DOWNLOAD: 5,
        TaskType.OCR: 2,
        TaskType.GEO: 2,
        TaskType.GRAPH: 1,
        TaskType.AGENT: 4,
        TaskType.PIPELINE: 1,
        TaskType.ANALYSIS: 2,
        TaskType.EXPORT: 1,
        TaskType.FORENSIC: 1,
        TaskType.EVIDENCE: 2,
        TaskType.GENERAL: 4,
    }

    @classmethod
    def instance(cls) -> "TaskDispatcher":
        """Get or create the singleton instance."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def __init__(self, max_workers: int = 16):
        self._pool = ThreadPoolExecutor(max_workers=max_workers)
        # Pool semaphore to enforce PriorityQueue ordering
        self._pool_semaphore = threading.Semaphore(max_workers)
        self._tasks: dict[str, TaskDefinition] = {}
        self._task_lock = threading.Lock()
        self._type_semaphores: dict[str, threading.Semaphore] = {}
        self._progress_callbacks: list[Callable] = []
        self._queue = queue.PriorityQueue()
        self._counter = itertools.count()
        self._scheduler_stop = threading.Event()
        self._scheduler = threading.Thread(target=self._scheduler_loop, daemon=True)
        self._scheduler.start()
        self._total_submitted = 0
        self._total_completed = 0
        self._total_failed = 0

        # Create semaphores for concurrency control
        for task_type, limit in self.DEFAULT_CONCURRENCY.items():
            self._type_semaphores[task_type] = threading.Semaphore(limit)

        # Initialize PyQt signals bridge if a QApplication is running
        self.signals = None
        if HAS_PYQT:
            try:
                from PyQt6.QtWidgets import QApplication
                if QApplication.instance() is not None:
                    self.signals = TaskDispatcherBridge(self)
            except Exception:
                pass

    def submit(self, callable: Callable, args: tuple = (),
               kwargs: dict = None, task_type: str = TaskType.GENERAL,
               priority: int = TaskPriority.MEDIUM, name: str = "",
               on_progress: Callable = None, on_result: Callable = None,
               on_error: Callable = None, on_complete: Callable = None,
               case_id: int = None, entity_uuid: str = "",
               retryable: bool = True, timeout: float = 60.0) -> TaskDefinition:
        """
        Submit a task to the dispatcher.
        
        Args:
            callable: The function to execute
            args: Positional arguments
            kwargs: Keyword arguments
            task_type: Category for concurrency control
            priority: Execution priority
            name: Human-readable task name
            on_progress: Progress callback (current, total, message)
            on_result: Success callback (result_data)
            on_error: Error callback (error_string)
            on_complete: Completion callback ()
            case_id: Associate with investigation case
            entity_uuid: Associate with entity
            retryable: Whether to retry on failure
            timeout: Timeout in seconds
            
        Returns:
            TaskDefinition with task_id for tracking
        """
        task = TaskDefinition(
            task_type=task_type,
            priority=priority,
            name=name or f"{task_type}_{self._total_submitted}",
            callable=callable,
            args=args,
            kwargs=kwargs or {},
            on_progress=on_progress,
            on_result=on_result,
            on_error=on_error,
            on_complete=on_complete,
            case_id=case_id,
            entity_uuid=entity_uuid,
            retryable=retryable,
            timeout=timeout,
        )

        with self._task_lock:
            self._tasks[task.task_id] = task
            self._total_submitted += 1

        task.status = TaskStatus.QUEUED
        self._queue.put((int(task.priority), next(self._counter), task))

        logger.info("Task submitted: %s [%s] priority=%s",
                     task.name, task.task_type, task.priority)
        self._notify_global_progress()
        return task

    def _scheduler_loop(self):
        while not self._scheduler_stop.is_set():
            try:
                _, _, task = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            if self._scheduler_stop.is_set():
                break
            if task.is_cancelled:
                task.status = TaskStatus.CANCELLED
                self._queue.task_done()
                continue
            self._pool_semaphore.acquire()
            task._future = self._pool.submit(self._execute_task, task)
            self._queue.task_done()

    def submit_async(self, coroutine_func: Callable, args: tuple = (),
                     kwargs: dict = None, **submit_kwargs) -> TaskDefinition:
        """
        Submit an async coroutine as a task.
        Wraps the coroutine in a sync wrapper that creates a new event loop.
        """
        def _async_wrapper(*a, **kw):
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(coroutine_func(*a, **kw))
            finally:
                loop.close()

        return self.submit(
            callable=_async_wrapper,
            args=args,
            kwargs=kwargs,
            **submit_kwargs,
        )

    def update_task_progress(self, task_id: str, current: Any, total: Any, message: str = ""):
        """Update task progress and fire callbacks safely."""
        task = self.get_task(task_id)
        if task:
            if hasattr(self, 'signals') and self.signals:
                self.signals.task_progress.emit(task_id, current, total, message)
            elif task.on_progress:
                try:
                    task.on_progress(current, total, message)
                except Exception as e:
                    logger.warning("Error in direct progress callback: %s", e)

    def _execute_task(self, task: TaskDefinition):
        """Execute a single task with concurrency control and retry logic."""
        sem = self._type_semaphores.get(task.task_type)
        if sem:
            sem.acquire()

        try:
            if task.is_cancelled:
                task.status = TaskStatus.CANCELLED
                return

            task.status = TaskStatus.RUNNING
            task.started_at = datetime.now(timezone.utc).isoformat()

            while task.retries <= task.max_retries:
                try:
                    if task.is_cancelled:
                        task.status = TaskStatus.CANCELLED
                        return

                    # Inject User-Agent rotation and Smart Jitter for search/download tasks
                    if task.task_type in (TaskType.SEARCH, TaskType.DOWNLOAD):
                        import random
                        # Apply jitter delay to resemble human browsing behaviour
                        jitter = random.uniform(0.1, 0.5)  # Safe low delay for tests/active run
                        time.sleep(jitter)
                        
                        # Add user-agent header to task kwargs
                        selected_ua = random.choice(self.USER_AGENTS)
                        if "headers" not in task.kwargs:
                            task.kwargs["headers"] = {}
                        if isinstance(task.kwargs["headers"], dict):
                            task.kwargs["headers"]["User-Agent"] = selected_ua

                    result = task.callable(*task.args, **task.kwargs)
                    task.result = result
                    task.status = TaskStatus.COMPLETED
                    task.completed_at = datetime.now(timezone.utc).isoformat()

                    with self._task_lock:
                        self._total_completed += 1

                    # Fire success callback via bridge if active, else directly
                    if hasattr(self, 'signals') and self.signals:
                        self.signals.task_result.emit(task.task_id, result)
                    else:
                        if task.on_result:
                            try:
                                task.on_result(result)
                            except Exception as cb_err:
                                logger.warning("Task result callback error: %s", cb_err)

                    break

                except Exception as e:
                    task.retries += 1
                    if task.retries > task.max_retries or not task.retryable:
                        task.error = str(e)
                        task.status = TaskStatus.FAILED
                        task.completed_at = datetime.now(timezone.utc).isoformat()

                        with self._task_lock:
                            self._total_failed += 1

                        if hasattr(self, 'signals') and self.signals:
                            self.signals.task_error.emit(task.task_id, str(e))
                        else:
                            if task.on_error:
                                try:
                                    task.on_error(str(e))
                                except Exception:
                                    pass
                        break
                    else:
                        time.sleep(min(2 ** task.retries, 10))

        finally:
            if sem:
                sem.release()

            # Fire completion callback via bridge if active, else directly
            if hasattr(self, 'signals') and self.signals:
                self.signals.task_completed.emit(task.task_id)
            else:
                if task.on_complete:
                    try:
                        task.on_complete()
                    except Exception:
                        pass

            self._notify_global_progress()
            # Release pool worker slot semaphore
            self._pool_semaphore.release()

    # ═══════════════════════════════════════════
    # Task Management
    # ═══════════════════════════════════════════

    def cancel(self, task_id: str) -> bool:
        """Cancel a task by ID."""
        task = self._tasks.get(task_id)
        if task:
            task.cancel()
            logger.info("Task cancelled: %s", task_id)
            return True
        return False

    def cancel_all(self, task_type: str = None):
        """Cancel all tasks, optionally filtered by type."""
        with self._task_lock:
            for task in self._tasks.values():
                if task_type and task.task_type != task_type:
                    continue
                if task.status in (TaskStatus.PENDING, TaskStatus.QUEUED, TaskStatus.RUNNING):
                    task.cancel()

    def get_task(self, task_id: str) -> Optional[TaskDefinition]:
        return self._tasks.get(task_id)

    def get_active_tasks(self, task_type: str = None) -> list[dict]:
        """Get all active tasks as dicts."""
        result = []
        for task in self._tasks.values():
            if task.status not in (TaskStatus.RUNNING, TaskStatus.QUEUED):
                continue
            if task_type and task.task_type != task_type:
                continue
            result.append({
                "task_id": task.task_id,
                "name": task.name,
                "type": task.task_type,
                "priority": task.priority,
                "status": task.status,
                "created_at": task.created_at,
                "started_at": task.started_at,
            })
        return result

    # ═══════════════════════════════════════════
    # Statistics & Progress
    # ═══════════════════════════════════════════

    def get_stats(self) -> dict:
        """Get dispatcher statistics."""
        active = sum(1 for t in self._tasks.values()
                     if t.status in (TaskStatus.RUNNING, TaskStatus.QUEUED))
        by_type = {}
        for t in self._tasks.values():
            if t.status in (TaskStatus.RUNNING, TaskStatus.QUEUED):
                by_type[t.task_type] = by_type.get(t.task_type, 0) + 1

        return {
            "total_submitted": self._total_submitted,
            "total_completed": self._total_completed,
            "total_failed": self._total_failed,
            "active_tasks": active,
            "active_by_type": by_type,
            "pool_threads": self._pool._max_workers,
        }

    def add_progress_listener(self, callback: Callable):
        """Register a global progress listener: callback(stats_dict)."""
        self._progress_callbacks.append(callback)

    def _notify_global_progress(self):
        stats = self.get_stats()
        for cb in self._progress_callbacks:
            try:
                cb(stats)
            except Exception:
                pass

    def cleanup(self, max_age_seconds: int = 3600):
        """Remove completed/failed tasks older than max_age_seconds."""
        now = time.time()
        to_remove = []
        for task_id, task in self._tasks.items():
            if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
                if task.completed_at:
                    try:
                        completed = datetime.fromisoformat(task.completed_at)
                        age = now - completed.timestamp()
                        if age > max_age_seconds:
                            to_remove.append(task_id)
                    except Exception:
                        to_remove.append(task_id)

        with self._task_lock:
            for task_id in to_remove:
                del self._tasks[task_id]

    def shutdown(self, wait: bool = True):
        """Shutdown the dispatcher and all workers."""
        self.cancel_all()
        self._scheduler_stop.set()
        self._pool.shutdown(wait=wait)
        logger.info("TaskDispatcher shutdown")
