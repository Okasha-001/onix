from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class VoiceLocalAgent(BaseAgent):
    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "VoiceLocalAgent",
            "Local speech transcription (Whisper when installed)",
            mode,
        )

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        try:
            from core.media.voice_local import VoiceLocalAnalyzer
            report = VoiceLocalAnalyzer().transcribe(query)
            self._end_execution(True)
            return self._create_result(
                success=True,
                data=report,
                findings=[{
                    "type": "voice_transcript",
                    "summary": (report.get("transcript") or "")[:120] or report.get("method", ""),
                }],
            )
        except Exception as exc:
            self._end_execution(False)
            return self._create_result(success=False, errors=[str(exc)])
