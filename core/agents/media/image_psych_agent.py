from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class ImagePsychAgent(BaseAgent):
    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "ImagePsychAgent",
            "Local image behavioral observation profiler",
            mode,
        )

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        try:
            from core.media.image_psych_profiler import ImagePsychProfiler
            report = ImagePsychProfiler().analyze(query)
            self._end_execution(True)
            return self._create_result(
                success=True,
                data=report,
                findings=[{
                    "type": "image_psych",
                    "summary": "; ".join(report.get("observations", [])[:3]) or "Image analyzed",
                    "data": report,
                }],
            )
        except Exception as exc:
            self._end_execution(False)
            return self._create_result(success=False, errors=[str(exc)])
