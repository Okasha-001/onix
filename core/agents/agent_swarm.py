"""
ONIX — Agent Swarm Orchestrator
Manages a swarm of 46+ specialized investigation agents with staged pipeline
execution, parallel processing, and inter-agent communication.
"""
import time
import asyncio
import threading
from datetime import datetime, timezone
from typing import Optional, Callable
from concurrent.futures import ThreadPoolExecutor, as_completed

from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode, AgentStatus


class SwarmStage:
    """A stage in the investigation pipeline."""
    def __init__(self, name: str, agents: list[BaseAgent], parallel: bool = True):
        self.name = name
        self.agents = agents
        self.parallel = parallel
        self.results: list[AgentResult] = []
        self.completed = False


class AgentSwarm:
    """
    Orchestrates a swarm of specialized agents in a staged pipeline.
    
    Architecture:
    Stage 1: Reconnaissance — Username checking, platform discovery
    Stage 2: Enrichment — Profile scraping, data correlation
    Stage 3: Analysis — Behavioral analysis, contradiction detection
    Stage 4: Intelligence — Lead generation, prediction, risk assessment
    Stage 5: Reporting — Evidence packaging, report generation
    """

    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE,
                 max_workers: int = 10):
        self.mode = mode
        self.max_workers = max_workers
        self._shared_memory: dict = {}
        self._stages: list[SwarmStage] = []
        self._all_agents: list[BaseAgent] = []
        self._progress_callback: Optional[Callable] = None
        self._status = "idle"
        self._total_findings = []
        self._total_leads = []

    def register_agent(self, agent: BaseAgent, stage_name: str = "default"):
        """Register an agent with the swarm."""
        agent.set_mode(self.mode)
        agent.set_shared_memory(self._shared_memory)
        self._all_agents.append(agent)

        # Find or create the stage
        stage = None
        for s in self._stages:
            if s.name == stage_name:
                stage = s
                break
        if stage is None:
            stage = SwarmStage(stage_name, [])
            self._stages.append(stage)
        stage.agents.append(agent)

    def set_progress_callback(self, callback: Callable):
        """Set callback for progress updates: callback(agent_name, status, progress_pct)"""
        self._progress_callback = callback

    def _notify_progress(self, agent_name: str, status: str, progress: float):
        if self._progress_callback:
            try:
                self._progress_callback(agent_name, status, progress)
            except Exception:
                pass

    # ═══════════════════════════════════════════
    # Pipeline Setup
    # ═══════════════════════════════════════════

    def build_default_pipeline(self, query: str, search_results: list[dict] = None, case_id: int = 1):
        """Build expanded multi-layer pipeline with all registered agents."""
        self.build_expanded_pipeline(query, search_results, case_id=case_id)

    def build_expanded_pipeline(self, query: str, search_results: list[dict] = None, case_id: int = 1):
        """Full 4-layer swarm using AgentRegistry."""
        self._stages = []
        self._shared_memory = {
            "query": query,
            "case_id": case_id,
            "search_results": search_results or [],
            "findings": [],
            "leads": [],
            "contradictions": [],
            "correlations": [],
        }
        try:
            from core.agents.agent_registry import AgentRegistry
            collectors = AgentRegistry.create_by_layer("collector", self.mode)
            media = AgentRegistry.create_by_layer("media", self.mode)
            intel = AgentRegistry.create_by_layer("intel", self.mode)
            fusion = AgentRegistry.create_by_layer("fusion", self.mode)

            self._stages = [
                SwarmStage("collectors", collectors, parallel=True),
                SwarmStage("media_understanding", media, parallel=True),
                SwarmStage("intelligence", intel, parallel=True),
                SwarmStage("fusion", fusion, parallel=False),
            ]
            self._all_agents = []
            for stage in self._stages:
                for agent in stage.agents:
                    agent.set_shared_memory(self._shared_memory)
                    self._all_agents.append(agent)
        except Exception as e:
            print(f"Agent registry warning: {e}")
            self.build_legacy_pipeline(query, search_results)

    def build_legacy_pipeline(self, query: str, search_results: list[dict] = None):
        """Fallback smaller pipeline if registry fails."""
        from core.agents.cybint_agent import CybintAgent
        from core.agents.social_media_agent import SocialMediaAgent
        from core.agents.username_correlation_agent import UsernameCorrelationAgent
        from core.agents.contradiction_agent import ContradictionAgent
        from core.agents.lead_generation_agent import LeadGenerationAgent
        self._shared_memory = {
            "query": query,
            "search_results": search_results or [],
            "findings": [],
            "leads": [],
            "contradictions": [],
            "correlations": [],
        }
        self._stages = [
            SwarmStage("reconnaissance", [CybintAgent(mode=self.mode), UsernameCorrelationAgent(mode=self.mode)], True),
            SwarmStage("social_intelligence", [SocialMediaAgent(mode=self.mode)], True),
            SwarmStage("analysis", [ContradictionAgent(mode=self.mode)], True),
            SwarmStage("lead_generation", [LeadGenerationAgent(mode=self.mode)], False),
        ]
        for stage in self._stages:
            for agent in stage.agents:
                agent.set_shared_memory(self._shared_memory)

    # ═══════════════════════════════════════════
    # Execution
    # ═══════════════════════════════════════════

    def execute(self, query: str, context: dict = None) -> dict:
        """Execute the full investigation pipeline synchronously."""
        self._status = "running"
        context = context or {}
        self._total_findings = []
        self._total_leads = []
        existing_results = list(self._shared_memory.get("search_results", context.get("search_results", [])))
        self._shared_memory = {
            "query": query,
            "search_results": existing_results,
            "findings": [],
            "leads": [],
            "contradictions": [],
            "correlations": [],
        }
        for stage in self._stages:
            stage.results = []
            stage.completed = False
            for agent in stage.agents:
                agent.set_shared_memory(self._shared_memory)
        start_time = time.time()

        all_results = []
        total_agents = sum(len(s.agents) for s in self._stages)
        completed_agents = 0

        for stage_idx, stage in enumerate(self._stages):
            self._notify_progress(
                stage.name, f"Starting stage: {stage.name}",
                completed_agents / max(total_agents, 1) * 100
            )

            if stage.parallel:
                stage_results = self._execute_parallel(stage, query, context)
            else:
                stage_results = self._execute_sequential(stage, query, context)

            stage.results = stage_results
            stage.completed = True
            all_results.extend(stage_results)
            completed_agents += len(stage.agents)

            # Aggregate findings and leads into shared memory
            for result in stage_results:
                self._shared_memory["findings"].extend(result.findings)
                self._shared_memory["leads"].extend(result.leads)
                self._total_findings.extend(result.findings)
                self._total_leads.extend(result.leads)

        elapsed = round(time.time() - start_time, 2)
        self._status = "completed"

        return {
            "status": "completed",
            "query": query,
            "execution_time": elapsed,
            "stages_completed": len(self._stages),
            "agents_executed": total_agents,
            "total_findings": len(self._total_findings),
            "total_leads": len(self._total_leads),
            "findings": self._total_findings,
            "leads": self._total_leads,
            "stage_results": [
                {
                    "stage": s.name,
                    "agents": len(s.agents),
                    "results": [r.to_dict() for r in s.results],
                }
                for s in self._stages
            ],
            "shared_memory_keys": list(self._shared_memory.keys()),
        }

    def _execute_parallel(self, stage: SwarmStage, query: str,
                          context: dict) -> list[AgentResult]:
        """Execute all agents in a stage in parallel."""
        results = []
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(self._run_agent, agent, query, context): agent
                for agent in stage.agents
            }
            for future in as_completed(futures):
                agent = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                    self._notify_progress(
                        agent.name, "completed", 100.0
                    )
                except Exception as e:
                    results.append(AgentResult(
                        agent_name=agent.name, success=False,
                        errors=[str(e)]
                    ))
        return results

    def _execute_sequential(self, stage: SwarmStage, query: str,
                            context: dict) -> list[AgentResult]:
        """Execute agents in a stage sequentially."""
        results = []
        for agent in stage.agents:
            try:
                result = self._run_agent(agent, query, context)
                results.append(result)
                self._notify_progress(agent.name, "completed", 100.0)
            except Exception as e:
                results.append(AgentResult(
                    agent_name=agent.name, success=False,
                    errors=[str(e)]
                ))
        return results

    def _run_agent(self, agent: BaseAgent, query: str, context: dict) -> AgentResult:
        """Run a single agent."""
        try:
            merged_context = {**context, **self._shared_memory}
            return agent.execute(query, merged_context)
        except Exception as e:
            return AgentResult(
                agent_name=agent.name, success=False,
                errors=[f"Agent execution failed: {str(e)}"]
            )

    # ═══════════════════════════════════════════
    # Status & Reporting
    # ═══════════════════════════════════════════

    def get_status(self) -> dict:
        return {
            "status": self._status,
            "mode": self.mode.value,
            "total_agents": len(self._all_agents),
            "stages": len(self._stages),
            "stages_completed": sum(1 for s in self._stages if s.completed),
            "findings": len(self._total_findings),
            "leads": len(self._total_leads),
        }

    def get_agent_roster(self) -> list[dict]:
        """Get the full roster of registered agents."""
        roster = []
        for stage in self._stages:
            for agent in stage.agents:
                roster.append({
                    "name": agent.name,
                    "stage": stage.name,
                    "status": agent.status.value,
                    "mode": agent.mode.value,
                    "description": agent.description,
                    "capabilities": agent.get_capabilities(),
                })
        return roster
