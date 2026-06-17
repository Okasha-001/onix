from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class VideoSegmentAgent(BaseAgent):
    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "VideoSegmentAgent",
            "Splits video into segments and analyzes each locally",
            mode,
        )

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        try:
            from core.media.video_segment_analyzer import VideoSegmentAnalyzer
            reports = VideoSegmentAnalyzer().analyze(query)
            self.write_shared("video_segments", reports)
            self._end_execution(True)
            return self._create_result(
                success=True,
                data={"segments": reports},
                findings=[{
                    "type": "video_segments",
                    "summary": f"Analyzed {len(reports)} video segment(s)",
                }],
            )
        except Exception as exc:
            self._end_execution(False)
            return self._create_result(success=False, errors=[str(exc)])
