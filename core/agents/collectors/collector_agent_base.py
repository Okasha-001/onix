"""Base class for platform collector agents."""
from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class CollectorAgentBase(BaseAgent):
    collector_cls = None

    def __init__(self, name: str, description: str, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(name=name, description=description, mode=mode)

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        context = context or {}
        errors = []
        case_id = int(context.get("case_id") or kwargs.get("case_id") or 1)
        try:
            if not self.collector_cls:
                raise RuntimeError("collector_cls not set")
            collector = self.collector_cls(case_id=case_id)
            payload = collector.run(query)
            findings = [{
                "type": "platform_collection",
                "source": self.name,
                "summary": payload.get("summary", f"Collected {self.name}"),
                "data": {"saved_path": payload.get("saved_path"), "profile": payload.get("profile")},
            }]
            leads = []
            for item in payload.get("media_items", [])[:5]:
                if item.get("url"):
                    leads.append({
                        "type": "url",
                        "query": item["url"],
                        "reason": f"Media from {self.name}",
                        "priority": "medium",
                    })
            self.write_shared(f"{self.name}_payload", payload)
            self._end_execution(success=True)
            return self._create_result(success=True, data=payload, findings=findings, leads=leads)
        except Exception as exc:
            errors.append(str(exc))
            self._end_execution(success=False)
            return self._create_result(success=False, errors=errors)
