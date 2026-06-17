"""
ONIX — Task Registry
=====================
Registry of all available task types with their execution contracts.
This enforces the Pipeline Execution Contract — every node in a pipeline
must declare its input type, output type, and execution constraints.
"""
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional, Callable, Any


@dataclass
class TaskContract:
    """
    Defines the contract for a task type.
    Used by the Pipeline Engine to validate connections between nodes.
    """
    task_name: str = ""
    task_type: str = "general"
    description: str = ""
    # I/O contract
    input_types: list = field(default_factory=list)    # e.g., ["str", "dict", "EntityPerson"]
    output_type: str = "dict"                          # e.g., "list[dict]", "EntityPerson"
    # Execution constraints
    is_async: bool = False
    is_retryable: bool = True
    default_timeout: float = 60.0
    max_retries: int = 2
    concurrency_group: str = ""    # Tasks in same group share a semaphore
    # Pipeline metadata
    category: str = "general"      # For UI grouping in Pipeline Composer
    icon: str = ""                 # Icon name for pipeline node
    color: str = "#64748b"         # Node color in pipeline editor


class TaskRegistry:
    """
    Singleton registry of all available tasks and their contracts.
    
    Usage:
        registry = TaskRegistry.instance()
        registry.register("username_search", TaskContract(
            task_name="username_search",
            input_types=["str"],
            output_type="list[dict]",
            category="search",
        ))
        contract = registry.get("username_search")
    """

    _instance = None

    @classmethod
    def instance(cls) -> "TaskRegistry":
        if cls._instance is None:
            cls._instance = cls()
            cls._instance._register_builtin_tasks()
        return cls._instance

    def __init__(self):
        self._contracts: dict[str, TaskContract] = {}

    def register(self, name: str, contract: TaskContract):
        """Register a task contract."""
        contract.task_name = name
        self._contracts[name] = contract

    def get(self, name: str) -> Optional[TaskContract]:
        """Get a task contract by name."""
        return self._contracts.get(name)

    def get_all(self) -> dict[str, TaskContract]:
        """Get all registered contracts."""
        return self._contracts.copy()

    def get_by_category(self, category: str) -> list[TaskContract]:
        """Get all tasks in a category."""
        return [c for c in self._contracts.values() if c.category == category]

    def get_categories(self) -> list[str]:
        """Get all unique categories."""
        return list(set(c.category for c in self._contracts.values()))

    def validate_connection(self, source_name: str, target_name: str) -> tuple[bool, str]:
        """
        Validate that a pipeline connection between two nodes is compatible.
        Returns (is_valid, error_message).
        """
        source = self._contracts.get(source_name)
        target = self._contracts.get(target_name)

        if not source:
            return False, f"Unknown source task: {source_name}"
        if not target:
            return False, f"Unknown target task: {target_name}"

        # Check type compatibility
        if source.output_type in target.input_types or "any" in target.input_types:
            return True, ""

        # Check for generic dict compatibility
        if "dict" in target.input_types and "dict" in source.output_type:
            return True, ""

        return False, (
            f"Type mismatch: {source_name} outputs {source.output_type} "
            f"but {target_name} accepts {target.input_types}"
        )

    def _register_builtin_tasks(self):
        """Register all built-in task contracts."""

        # ── Search Tasks ──
        self.register("username_search", TaskContract(
            description="Search for a username across 50+ platforms",
            input_types=["str"],
            output_type="list[dict]",
            is_async=True,
            category="search",
            icon="search",
            color="#06b6d4",
        ))
        self.register("email_search", TaskContract(
            description="Email enrichment and breach checking",
            input_types=["str"],
            output_type="list[dict]",
            is_async=True,
            category="search",
            icon="mail",
            color="#06b6d4",
        ))
        self.register("domain_search", TaskContract(
            description="Domain WHOIS, DNS, and subdomain analysis",
            input_types=["str"],
            output_type="list[dict]",
            category="search",
            icon="globe",
            color="#06b6d4",
        ))
        self.register("phone_search", TaskContract(
            description="Phone number analysis and carrier lookup",
            input_types=["str"],
            output_type="list[dict]",
            category="search",
            icon="phone",
            color="#06b6d4",
        ))
        self.register("keyword_search", TaskContract(
            description="Keyword OSINT across 11+ sources",
            input_types=["str"],
            output_type="list[dict]",
            is_async=True,
            category="search",
            icon="key",
            color="#06b6d4",
        ))

        # ── Analysis Tasks ──
        self.register("profile_analysis", TaskContract(
            description="Build aggregated profile from search results",
            input_types=["list[dict]", "dict"],
            output_type="dict",
            category="analysis",
            icon="user",
            color="#8b5cf6",
        ))
        self.register("sentiment_analysis", TaskContract(
            description="Analyze sentiment of text content",
            input_types=["str", "list[str]"],
            output_type="dict",
            category="analysis",
            icon="heart",
            color="#8b5cf6",
        ))
        self.register("entity_extraction", TaskContract(
            description="Extract named entities from text",
            input_types=["str", "list[dict]"],
            output_type="list[dict]",
            category="analysis",
            icon="tag",
            color="#8b5cf6",
        ))

        # ── Media Tasks ──
        self.register("ocr_extraction", TaskContract(
            description="Extract text from images using OCR",
            input_types=["str", "bytes"],    # filepath or raw bytes
            output_type="str",
            category="media",
            icon="eye",
            color="#f59e0b",
        ))
        self.register("face_matching", TaskContract(
            description="Detect and match faces across images",
            input_types=["str", "list[str]"],  # filepaths
            output_type="dict",
            category="media",
            icon="users",
            color="#f59e0b",
        ))
        self.register("media_verification", TaskContract(
            description="Verify media authenticity (AI detection, ELA)",
            input_types=["str"],
            output_type="dict",
            category="media",
            icon="shield",
            color="#f59e0b",
        ))

        # ── Geo Tasks ──
        self.register("geo_resolve", TaskContract(
            description="Resolve location names to coordinates",
            input_types=["str", "list[str]"],
            output_type="list[dict]",
            category="geo",
            icon="map-pin",
            color="#22c55e",
        ))
        self.register("geo_heatmap", TaskContract(
            description="Generate a heatmap from location data",
            input_types=["list[dict]"],
            output_type="str",       # HTML
            category="geo",
            icon="map",
            color="#22c55e",
        ))

        # ── Graph Tasks ──
        self.register("graph_build", TaskContract(
            description="Build relationship graph from entities",
            input_types=["list[dict]", "dict"],
            output_type="dict",
            category="graph",
            icon="git-branch",
            color="#ec4899",
        ))
        self.register("graph_community_detection", TaskContract(
            description="Detect communities in relationship graph",
            input_types=["dict"],
            output_type="list[list[str]]",
            category="graph",
            icon="users",
            color="#ec4899",
        ))

        # ── Intelligence Tasks ──
        self.register("contradiction_detection", TaskContract(
            description="Find contradictions across profiles",
            input_types=["list[dict]"],
            output_type="list[dict]",
            category="intelligence",
            icon="alert-triangle",
            color="#ef4444",
        ))
        self.register("timeline_correlation", TaskContract(
            description="Build and correlate activity timeline",
            input_types=["list[dict]"],
            output_type="dict",
            category="intelligence",
            icon="clock",
            color="#ef4444",
        ))
        self.register("behavioral_analysis", TaskContract(
            description="Analyze behavioral patterns and indicators",
            input_types=["list[dict]", "dict"],
            output_type="dict",
            category="intelligence",
            icon="activity",
            color="#ef4444",
        ))

        # ── Export Tasks ──
        self.register("report_generation", TaskContract(
            description="Generate investigation report",
            input_types=["dict", "list[dict]"],
            output_type="dict",
            category="export",
            icon="file-text",
            color="#64748b",
        ))
        self.register("evidence_export", TaskContract(
            description="Export forensic evidence package",
            input_types=["list[dict]"],
            output_type="dict",
            category="export",
            icon="download",
            color="#64748b",
        ))
