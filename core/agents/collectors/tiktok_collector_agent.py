from core.agents.agent_base import ExecutionMode
from core.agents.collectors.collector_agent_base import CollectorAgentBase
from core.collectors.tiktok_collector import TikTokCollector


class TikTokCollectorAgent(CollectorAgentBase):
    collector_cls = TikTokCollector

    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "TikTokCollectorAgent",
            "Collects TikTok public profile data into case data lake",
            mode,
        )
