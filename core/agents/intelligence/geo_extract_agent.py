from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class GeoExtractAgent(BaseAgent):
    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "GeoExtractAgent",
            "Extracts places from text for map/Nota workflows",
            mode,
        )

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        try:
            from core.geo.place_extractor import PlaceExtractor
            places = PlaceExtractor().extract_from_text(query)
            self.write_shared("extracted_places", places)
            self._end_execution(True)
            return self._create_result(
                success=True,
                data={"places": places},
                findings=[{
                    "type": "geo",
                    "summary": f"{sum(1 for p in places if p.get('status')=='found')} place(s) extracted",
                }],
            )
        except Exception as exc:
            self._end_execution(False)
            return self._create_result(success=False, errors=[str(exc)])
