"""
ONIX — Pipeline Engine
=======================
Executes investigation pipelines defined as directed acyclic graphs (DAGs).
Each node has a strict contract: input_type, output_type, is_async, is_retryable.
Pipeline execution is routed through the TaskDispatcher.

Architecture:
  Pipeline Definition (JSON) → PipelineEngine → Node Execution → Result Aggregation
  
  Each pipeline is a DAG of PipelineNodes connected by typed edges.
  The engine validates connections, resolves execution order (topological sort),
  and executes nodes respecting data dependencies.
"""
import json
import logging
import threading
from enum import Enum
from collections import defaultdict, deque
from typing import Optional, Callable, Any
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class PipelineStatus(str, Enum):
    """Pipeline execution status."""
    IDLE = "idle"
    VALIDATING = "validating"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class PipelineEngine:
    """
    Executes investigation pipelines defined as node graphs.
    
    Usage:
        engine = PipelineEngine(case_id=1)
        engine.load_pipeline(pipeline_uuid)
        engine.execute(initial_input={"query": "john_doe"})
    """

    def __init__(self, case_id: int = None):
        self.case_id = case_id
        self.status = PipelineStatus.IDLE
        self._nodes: dict[str, dict] = {}       # node_id -> node definition
        self._edges: list[dict] = []             # list of {source, target, source_port, target_port}
        self._node_results: dict[str, Any] = {}  # node_id -> execution result
        self._node_status: dict[str, str] = {}   # node_id -> status
        self._progress_callback: Optional[Callable] = None
        self._cancel_event = threading.Event()
        self._pipeline_uuid = ""
        self._pipeline_name = ""

    def set_progress_callback(self, callback: Callable):
        """Set callback for progress updates: callback(node_id, status, progress_pct)"""
        self._progress_callback = callback

    # ═══════════════════════════════════════════
    # Pipeline Loading
    # ═══════════════════════════════════════════

    def load_from_definition(self, nodes: list[dict], edges: list[dict],
                               name: str = "Custom Pipeline"):
        """Load a pipeline from node/edge definitions."""
        self._nodes = {n["id"]: n for n in nodes}
        self._edges = edges
        self._pipeline_name = name
        self._node_results = {}
        self._node_status = {nid: "pending" for nid in self._nodes}
        self.status = PipelineStatus.IDLE

    def load_pipeline(self, pipeline_uuid: str):
        """Load a saved pipeline from the database."""
        from core.db.repository import Repository
        repo = Repository()
        pipelines = repo.get_pipelines(case_id=self.case_id)
        for p in pipelines:
            if p["uuid"] == pipeline_uuid:
                self.load_from_definition(
                    nodes=p["nodes"],
                    edges=p["edges"],
                    name=p["name"],
                )
                self._pipeline_uuid = pipeline_uuid
                return
        raise ValueError(f"Pipeline not found: {pipeline_uuid}")

    def save_pipeline(self, name: str = None, description: str = "",
                       is_template: bool = False) -> dict:
        """Save the current pipeline to the database."""
        from core.db.repository import Repository
        repo = Repository()
        return repo.save_pipeline(
            name=name or self._pipeline_name,
            nodes=list(self._nodes.values()),
            edges=self._edges,
            case_id=self.case_id,
            description=description,
            is_template=is_template,
        )

    # ═══════════════════════════════════════════
    # Validation
    # ═══════════════════════════════════════════

    def validate(self) -> tuple[bool, list[str]]:
        """
        Validate the pipeline:
          1. Check for cycles (must be a DAG)
          2. Validate node type compatibility at edges
          3. Check all required inputs are connected
          
        Returns:
            (is_valid, list_of_error_messages)
        """
        self.status = PipelineStatus.VALIDATING
        errors = []

        # Check 1: Cycle detection (Kahn's algorithm)
        if self._has_cycle():
            errors.append("Pipeline contains a cycle — must be a DAG")

        # Check 2: Type compatibility at edges
        from core.dispatcher.task_registry import TaskRegistry
        registry = TaskRegistry.instance()

        for edge in self._edges:
            source_node = self._nodes.get(edge.get("source"))
            target_node = self._nodes.get(edge.get("target"))
            if not source_node or not target_node:
                errors.append(
                    f"Edge references unknown node: {edge.get('source')} -> {edge.get('target')}"
                )
                continue

            source_type = source_node.get("task_name", "")
            target_type = target_node.get("task_name", "")
            if source_type and target_type:
                is_valid, err = registry.validate_connection(source_type, target_type)
                if not is_valid:
                    errors.append(err)

        # Check 3: No orphan nodes (only when there are edges)
        # Single-node pipelines are valid. Root nodes (source-only) are valid.
        if self._edges:
            target_nodes = {e["target"] for e in self._edges}
            source_nodes = {e["source"] for e in self._edges}
            all_connected = target_nodes | source_nodes
            for nid in self._nodes:
                if nid not in all_connected:
                    errors.append(f"Orphan node (no connections): {nid}")

        self.status = PipelineStatus.IDLE if not errors else PipelineStatus.FAILED
        return (len(errors) == 0, errors)

    def _has_cycle(self) -> bool:
        """Detect cycles using Kahn's topological sort algorithm."""
        in_degree = defaultdict(int)
        adj = defaultdict(list)

        for nid in self._nodes:
            in_degree[nid] = 0

        for edge in self._edges:
            src = edge.get("source")
            tgt = edge.get("target")
            adj[src].append(tgt)
            in_degree[tgt] += 1

        queue = deque([n for n in self._nodes if in_degree[n] == 0])
        visited = 0

        while queue:
            node = queue.popleft()
            visited += 1
            for neighbor in adj[node]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        return visited != len(self._nodes)

    # ═══════════════════════════════════════════
    # Execution
    # ═══════════════════════════════════════════

    def execute(self, initial_input: dict = None,
                on_complete: Callable = None,
                on_error: Callable = None) -> dict:
        """
        Execute the pipeline synchronously.
        
        Args:
            initial_input: Input data for root nodes (nodes with no incoming edges)
            on_complete: Called with final results on success
            on_error: Called with error string on failure
            
        Returns:
            Dict of all node results
        """
        self._cancel_event.clear()
        self.status = PipelineStatus.RUNNING
        self._node_results = {}

        # Validate first
        is_valid, errors = self.validate()
        if not is_valid:
            self.status = PipelineStatus.FAILED
            error_msg = "; ".join(errors)
            if on_error:
                on_error(error_msg)
            return {"error": error_msg}

        # Topological sort for execution order
        execution_order = self._topological_sort()

        # Build adjacency for input resolution
        incoming = defaultdict(list)  # node_id -> list of source node_ids
        for edge in self._edges:
            incoming[edge["target"]].append(edge["source"])

        try:
            for node_id in execution_order:
                if self._cancel_event.is_set():
                    self.status = PipelineStatus.CANCELLED
                    return {"error": "Pipeline cancelled"}

                node_def = self._nodes[node_id]
                self._node_status[node_id] = "running"
                self._notify_progress(node_id, "running")

                # Resolve input from predecessors
                node_input = initial_input or {}
                predecessors = incoming.get(node_id, [])
                if predecessors:
                    # Merge results from all predecessors
                    merged = {}
                    for pred_id in predecessors:
                        pred_result = self._node_results.get(pred_id, {})
                        if isinstance(pred_result, dict):
                            merged.update(pred_result)
                        else:
                            merged["input"] = pred_result
                    node_input = merged

                # Execute the node
                try:
                    result = self._execute_node(node_def, node_input)
                    self._node_results[node_id] = result
                    self._node_status[node_id] = "completed"
                    self._notify_progress(node_id, "completed")
                except Exception as e:
                    self._node_results[node_id] = {"error": str(e)}
                    self._node_status[node_id] = "failed"
                    self._notify_progress(node_id, "failed")
                    logger.warning("Pipeline node %s failed: %s", node_id, e)

            self.status = PipelineStatus.COMPLETED
            if on_complete:
                on_complete(self._node_results)
            return self._node_results

        except Exception as e:
            self.status = PipelineStatus.FAILED
            if on_error:
                on_error(str(e))
            return {"error": str(e)}

    def execute_async(self, initial_input: dict = None,
                       on_complete: Callable = None,
                       on_error: Callable = None):
        """Execute the pipeline through the TaskDispatcher."""
        from core.dispatcher.task_dispatcher import TaskDispatcher, TaskType, TaskPriority
        dispatcher = TaskDispatcher.instance()
        dispatcher.submit(
            callable=self.execute,
            kwargs={
                "initial_input": initial_input,
                "on_complete": on_complete,
                "on_error": on_error,
            },
            task_type=TaskType.PIPELINE,
            priority=TaskPriority.HIGH,
            name=f"Pipeline: {self._pipeline_name}",
            case_id=self.case_id,
        )

    def cancel(self):
        """Cancel pipeline execution."""
        self._cancel_event.set()

    def _execute_node(self, node_def: dict, node_input: dict) -> Any:
        """Execute a single pipeline node."""
        task_name = node_def.get("task_name", "")
        node_config = node_def.get("config", {})

        # Get the node's execution function from the catalog
        from core.pipeline.pipeline_nodes import NodeCatalog
        catalog = NodeCatalog.instance()
        executor = catalog.get_executor(task_name)

        if executor:
            return executor(node_input, node_config)
        else:
            logger.warning("No executor found for node type: %s", task_name)
            return {"warning": f"No executor for {task_name}", "input": node_input}

    def _topological_sort(self) -> list[str]:
        """Return nodes in topological order using Kahn's algorithm."""
        in_degree = defaultdict(int)
        adj = defaultdict(list)

        for nid in self._nodes:
            in_degree[nid] = 0

        for edge in self._edges:
            src = edge.get("source")
            tgt = edge.get("target")
            adj[src].append(tgt)
            in_degree[tgt] += 1

        queue = deque(sorted(
            [n for n in self._nodes if in_degree[n] == 0]
        ))
        result = []

        while queue:
            node = queue.popleft()
            result.append(node)
            for neighbor in adj[node]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        return result

    def _notify_progress(self, node_id: str, status: str):
        """Notify progress callback."""
        if self._progress_callback:
            total = len(self._nodes)
            done = sum(1 for s in self._node_status.values()
                       if s in ("completed", "failed"))
            pct = int((done / total) * 100) if total > 0 else 0
            try:
                self._progress_callback(node_id, status, pct)
            except Exception:
                pass

    def get_results(self) -> dict:
        """Get all node results."""
        return self._node_results.copy()

    def get_node_status(self) -> dict:
        """Get status of all nodes."""
        return self._node_status.copy()
