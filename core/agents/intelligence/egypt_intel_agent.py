from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class EgyptIntelAgent(BaseAgent):
    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "EgyptIntelAgent",
            "Egypt phone carrier and local catalog intelligence",
            mode,
        )

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        try:
            from core.intelligence.egypt_intel import EgyptIntelEngine
            engine = EgyptIntelEngine()
            data = engine.analyze_phone(query) if any(c.isdigit() for c in query) else {"status": "skipped"}
            self._end_execution(True)
            return self._create_result(
                success=True,
                data=data,
                findings=[{"type": "egypt_intel", "summary": str(data)[:200], "data": data}],
            )
        except Exception as exc:
            self._end_execution(False)
            return self._create_result(success=False, errors=[str(exc)])
