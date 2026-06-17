from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class PostNlpAgent(BaseAgent):
    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "PostNlpAgent",
            "NLP analysis of posts/bios (spaCy, VADER, Arabic dialect)",
            mode,
        )

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        try:
            from core.intelligence.post_nlp_profiler import PostNlpProfiler
            report = PostNlpProfiler().analyze_text(query)
            self._end_execution(True)
            return self._create_result(
                success=True,
                data=report,
                findings=[{
                    "type": "nlp",
                    "summary": f"Entities: {len(report.get('entities', []))}, keywords: {len(report.get('keywords', []))}",
                }],
            )
        except Exception as exc:
            self._end_execution(False)
            return self._create_result(success=False, errors=[str(exc)])
