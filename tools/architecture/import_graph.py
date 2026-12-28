"""new-case: Explicit Python imports in production code, including function-local imports.

Resolve module paths relative to the repository and src. Ignore TYPE_CHECKING
bodies, implicit parent initialization, runtime loaders and sys.path changes.
"""
import ast
from pathlib import Path


def modules(root: Path) -> dict[str, Path]:
    paths = {}
    for folder in ("src", "adapters", "tools"):
        base = root / folder if folder == "src" else root
        for path in sorted((root / folder).rglob("*.py")):
            name = ".".join(path.relative_to(base).with_suffix("").parts)
            paths[name.removesuffix(".__init__")] = path
    return paths


class _Imports(ast.NodeVisitor):
    def __init__(self, package, known):
        self.package = package
        self.known = known
        self.targets = set()

    def visit_If(self, node):
        if ast.unparse(node.test) in {"TYPE_CHECKING", "typing.TYPE_CHECKING"}:
            for statement in node.orelse:
                self.visit(statement)
        else:
            self.generic_visit(node)

    def visit_Import(self, node):
        self.targets.update(alias.name for alias in node.names if alias.name in self.known)

    def visit_ImportFrom(self, node):
        base = self.package[:len(self.package) + 1 - node.level] if node.level else []
        parent = ".".join(base + ([node.module] if node.module else []))
        for alias in node.names:
            child = f"{parent}.{alias.name}"
            if child in self.known:
                self.targets.add(child)
            elif parent in self.known:
                self.targets.add(parent)


def dependencies(root: Path) -> dict[str, set[str]]:
    files = modules(root)
    graph = {}
    for name, path in files.items():
        package = name.split(".")
        if path.name != "__init__.py":
            package.pop()
        visitor = _Imports(package, files)
        visitor.visit(ast.parse(path.read_bytes(), filename=str(path)))
        graph[name] = visitor.targets - {name}
    return graph


def cyclic_edges(graph: dict[str, set[str]]) -> set[tuple[str, str]]:
    """An edge is cyclic exactly when its target can reach its source."""
    result = set()
    for source, targets in graph.items():
        for target in targets:
            pending = [target]
            seen = set()
            while pending:
                node = pending.pop()
                if node == source:
                    result.add((source, target))
                    break
                if node not in seen:
                    seen.add(node)
                    pending.extend(graph.get(node, ()))
    return result
