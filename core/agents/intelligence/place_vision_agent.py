from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class PlaceVisionAgent(BaseAgent):
    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "PlaceVisionAgent",
            "Matches text/EXIF context to local landmark catalog",
            mode,
        )

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        try:
            from core.geo.place_from_image import PlaceFromImage
            report = PlaceFromImage().analyze(text_context=query)
            self._end_execution(True)
            return self._create_result(
                success=True,
                data=report,
                findings=[{
                    "type": "places",
                    "summary": f"{report.get('count', 0)} landmark match(es)",
                    "data": report.get("matches", []),
                }] if report.get("matches") else [],
            )
        except Exception as exc:
            self._end_execution(False)
            return self._create_result(success=False, errors=[str(exc)])
