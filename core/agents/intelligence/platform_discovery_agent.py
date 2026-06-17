from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class PlatformDiscoveryAgent(BaseAgent):
    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "PlatformDiscoveryAgent",
            "Discovers multiple social candidates from search pages",
            mode,
        )

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        try:
            from core.engine.platform_discovery import PlatformDiscoveryEngine
            from core.security.proxy_manager import ProxyManager
            cards = []
            PlatformDiscoveryEngine(proxy_manager=ProxyManager()).discover_with_callback(
                query, emit=cards.append, max_per_platform=8, egypt_first=True
            )
            self.write_shared("discovery_candidates", cards)
            self._end_execution(True)
            return self._create_result(
                success=True,
                data={"candidates": cards},
                findings=[{
                    "type": "discovery",
                    "summary": f"Found {len(cards)} platform candidates for review",
                    "data": cards[:10],
                }],
            )
        except Exception as exc:
            self._end_execution(False)
            return self._create_result(success=False, errors=[str(exc)])
