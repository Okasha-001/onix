from core.agents.agent_base import ExecutionMode
from core.agents.collectors.collector_agent_base import CollectorAgentBase
from core.collectors.youtube_collector import YouTubeCollector


class YouTubeCollectorAgent(CollectorAgentBase):
    collector_cls = YouTubeCollector

    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "YouTubeCollectorAgent",
            "Collects YouTube channel metadata into case data lake",
            mode,
        )
