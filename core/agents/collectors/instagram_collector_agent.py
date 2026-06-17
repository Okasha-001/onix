from core.agents.agent_base import ExecutionMode
from core.agents.collectors.collector_agent_base import CollectorAgentBase
from core.collectors.instagram_collector import InstagramCollector


class InstagramCollectorAgent(CollectorAgentBase):
    collector_cls = InstagramCollector

    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "InstagramCollectorAgent",
            "Collects Instagram public profile data into case data lake",
            mode,
        )
