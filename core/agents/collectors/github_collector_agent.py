from core.agents.agent_base import ExecutionMode
from core.agents.collectors.collector_agent_base import CollectorAgentBase
from core.collectors.github_collector import GitHubCollector


class GitHubCollectorAgent(CollectorAgentBase):
    collector_cls = GitHubCollector

    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "GitHubCollectorAgent",
            "Collects GitHub public user/repos via API into case data lake",
            mode,
        )
