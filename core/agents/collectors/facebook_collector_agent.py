from core.agents.agent_base import ExecutionMode
from core.agents.collectors.collector_agent_base import CollectorAgentBase
from core.collectors.facebook_collector import FacebookCollector


class FacebookCollectorAgent(CollectorAgentBase):
    collector_cls = FacebookCollector

    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "FacebookCollectorAgent",
            "Collects Facebook public profile/page data into case data lake",
            mode,
        )
