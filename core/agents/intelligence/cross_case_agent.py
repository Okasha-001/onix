from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class CrossCaseAgent(BaseAgent):
    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "CrossCaseAgent",
            "Finds entity overlaps across investigation cases",
            mode,
        )

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        context = context or {}
        case_id = int(context.get("case_id") or 1)
        try:
            from core.intelligence.cross_case_memory import CrossCaseMemory
            overlaps = CrossCaseMemory(case_id).find_overlaps(query)
            self._end_execution(True)
            return self._create_result(
                success=True,
                data={"overlaps": overlaps},
                findings=[{
                    "type": "cross_case",
                    "summary": f"{len(overlaps)} cross-case overlap(s)",
                    "data": overlaps,
                }] if overlaps else [],
            )
        except Exception as exc:
            self._end_execution(False)
            return self._create_result(success=False, errors=[str(exc)])
