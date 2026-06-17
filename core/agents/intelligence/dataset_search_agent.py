from core.agents.agent_base import BaseAgent, AgentResult, ExecutionMode


class DatasetSearchAgent(BaseAgent):
    def __init__(self, mode: ExecutionMode = ExecutionMode.LOW_NOISE):
        super().__init__(
            "DatasetSearchAgent",
            "Searches authorized local datasets and SQLite index",
            mode,
        )

    def execute(self, query: str, context: dict = None, **kwargs) -> AgentResult:
        self._begin_execution()
        try:
            from core.engine.local_dataset_engine import LocalDatasetEngine
            from core.datasets.dataset_indexer import DatasetIndexer
            local = LocalDatasetEngine().search_all(query)
            indexed = DatasetIndexer().search(query, limit=30)
            combined = local + indexed
            self.write_shared("dataset_hits", combined)
            self._end_execution(True)
            return self._create_result(
                success=True,
                data={"hits": combined},
                findings=[{
                    "type": "dataset_match",
                    "summary": f"{len(combined)} local/indexed dataset hits",
                }],
            )
        except Exception as exc:
            self._end_execution(False)
            return self._create_result(success=False, errors=[str(exc)])
