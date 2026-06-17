"""
Resolve DAG dependencies for pipeline step execution order.
"""
from __future__ import annotations


class DependencyResolver:
    def resolve(self, dependencies: dict[str, list[str]]) -> list[str]:
        ordered: list[str] = []
        temporary: set[str] = set()
        permanent: set[str] = set()

        def visit(node: str) -> None:
            if node in permanent:
                return
            if node in temporary:
                raise ValueError(f"Cyclic dependency detected at: {node}")
            temporary.add(node)
            for dep in dependencies.get(node, []):
                visit(dep)
            temporary.remove(node)
            permanent.add(node)
            ordered.append(node)

        for step in dependencies:
            visit(step)
        return ordered
