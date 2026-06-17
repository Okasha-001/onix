from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class DossierAgent(BaseAgent):
    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "DossierAgent",
            "Composes full investigation dossier into case reports folder",
            mode,
        )

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        context = context or {}
        case_id = int(context.get("case_id") or 1)
        try:
            from core.reports.dossier_composer import DossierComposer
            result = DossierComposer(case_id).build(query=query)
            self._end_execution(True)
            return self._create_result(
                success=True,
                data=result,
                findings=[{
                    "type": "dossier",
                    "summary": f"Dossier saved: {result.get('html_path', '')}",
                }],
            )
        except Exception as exc:
            self._end_execution(False)
            return self._create_result(success=False, errors=[str(exc)])
