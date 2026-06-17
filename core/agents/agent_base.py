"""
ONIX — Base Agent Class
Abstract base for all investigation agents in the multi-agent swarm.
Defines execution modes, reporting, and inter-agent collaboration.
"""
import time
import hashlib
from abc import ABC, abstractmethod
from enum import Enum
from datetime import datetime, timezone
from typing import Optional, Any


class ExecutionMode(Enum):
    """Agent execution stealth levels."""
    AGGRESSIVE = "aggressive"    # Fast, no delays, maximum throughput
    LOW_NOISE = "low_noise"      # Moderate delays, randomized timing
    STEALTH = "stealth"          # Maximum delays, Tor routing, minimal footprint


class AgentStatus(Enum):
    IDLE = "idle"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED = "paused"


class AgentLayer(Enum):
    """Four-layer agent swarm architecture."""
    COLLECTOR = "collector"           # Layer 1: Data gathering from platforms
    MEDIA_UNDERSTANDING = "media"     # Layer 2: OCR, face matching, image analysis
    INTELLIGENCE_CORRELATION = "intel"  # Layer 3: Timeline, contradictions, patterns
    INTELLIGENCE_FUSION = "fusion"    # Layer 4: Scoring, reporting, briefing


class AgentResult:
    """Standardized result from an agent execution."""

    def __init__(self, agent_name: str, success: bool = True, data: dict = None,
                 findings: list = None, leads: list = None, errors: list = None):
        self.agent_name = agent_name
        self.success = success
        self.data = data or {}
        self.findings = findings or []
        self.leads = leads or []
        self.errors = errors or []
        self.timestamp = datetime.now(timezone.utc).isoformat()
        self.execution_time = 0.0

    def to_dict(self) -> dict:
        return {
            "agent_name": self.agent_name,
            "success": self.success,
            "data": self.data,
            "findings": self.findings,
            "leads": self.leads,
            "errors": self.errors,
            "timestamp": self.timestamp,
            "execution_time": self.execution_time,
        }


class BaseAgent(ABC):
    """
    Abstract base class for all investigation agents.
    
    Each agent specializes in a specific intelligence domain and can:
    - Execute tasks independently
    - Report findings to the swarm orchestrator
    - Collaborate with other agents through shared memory
    - Operate in different stealth modes
    """

    def __init__(self, name: str, description: str = "",
                 mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        self.name = name
        self.description = description
        self.mode = mode
        self.status = AgentStatus.IDLE
        self._start_time = 0
        self._shared_memory: dict = {}
        self._results: list[AgentResult] = []

    @abstractmethod
    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        """Execute the agent's primary task."""
        pass

    def get_capabilities(self) -> list[str]:
        """Return a list of this agent's capabilities."""
        return []

    def set_mode(self, mode: ExecutionMode):
        self.mode = mode

    def set_shared_memory(self, memory: dict):
        """Set the shared memory from the swarm orchestrator."""
        self._shared_memory = memory

    def read_shared(self, key: str, default=None) -> Any:
        """Read from shared swarm memory."""
        return self._shared_memory.get(key, default)

    def write_shared(self, key: str, value: Any):
        """Write to shared swarm memory."""
        self._shared_memory[key] = value

    def get_delay(self) -> float:
        """Get the appropriate delay based on execution mode."""
        import random
        if self.mode == ExecutionMode.AGGRESSIVE:
            return random.uniform(0.01, 0.05)
        elif self.mode == ExecutionMode.LOW_NOISE:
            return random.uniform(0.2, 1.0)
        else:  # STEALTH
            return random.uniform(1.0, 5.0)

    def report(self) -> dict:
        """Generate a status report for this agent."""
        return {
            "agent": self.name,
            "description": self.description,
            "status": self.status.value,
            "mode": self.mode.value,
            "results_count": len(self._results),
            "capabilities": self.get_capabilities(),
        }

    def _create_result(self, success: bool = True, data: dict = None,
                       findings: list = None, leads: list = None,
                       errors: list = None) -> AgentResult:
        result = AgentResult(
            agent_name=self.name,
            success=success, data=data,
            findings=findings, leads=leads, errors=errors,
        )
        result.execution_time = time.time() - self._start_time
        self._results.append(result)
        return result

    def _begin_execution(self):
        self.status = AgentStatus.RUNNING
        self._start_time = time.time()

    def _end_execution(self, success: bool = True):
        self.status = AgentStatus.COMPLETED if success else AgentStatus.FAILED
