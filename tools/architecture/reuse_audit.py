"""Index tracked scripts without importing them. Function matches are review leads only."""
from __future__ import annotations

import argparse
import ast
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
EXTENSIONS = {".py", ".ms", ".mcr", ".sh", ".ps1", ".mjs", ".js", ".cs", ".run"}


class _Literals(ast.NodeTransformer):
    def visit_Constant(self, node):
        if type(node.value) in (int, float, str):
            return ast.Constant(value=type(node.value).__name__)
        return node


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def functions(raw, path):
    tree = ast.parse(raw, filename=path)
    for fn in tree.body:
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if ast.get_docstring(fn) is not None:
            fn.body.pop(0)
        if not fn.body or sum(1 for _ in ast.walk(fn)) < 24:
            continue
        owner = dict(path=path, line=fn.lineno, name=fn.name)
        fn.name = "_"
        fn.returns = None
        for arg in ast.walk(fn.args):
            if isinstance(arg, ast.arg):
                arg.annotation = None
        exact = _hash(ast.dump(fn).encode())
        pattern = _hash(ast.dump(_Literals().visit(fn)).encode())
        yield exact, pattern, owner


def audit(root=ROOT):
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
    files, exact, skeleton = defaultdict(list), defaultdict(list), defaultdict(list)
    failures, inventory = [], {}
    python_count = count = 0
    for name in sorted(paths):
        path = root/name
        if path.suffix.lower() not in EXTENSIONS or name.startswith("tests/"):
            continue
        if path.is_symlink() or not path.is_file() or path.resolve() != path:
            failures.append(dict(path=name, reason="missing or linked"))
            continue
        raw = path.read_bytes()
        fingerprint = inventory[name] = _hash(raw)
        if raw.strip():
            files[fingerprint].append(name)
        if path.suffix.lower() == ".py":
            python_count += 1
            try:
                for key, pattern, item in functions(raw, name):
                    exact[key].append(item)
                    skeleton[pattern].append((key, item))
                    count += 1
            except (SyntaxError, ValueError, RecursionError) as exc:
                failures.append(dict(path=name, reason=type(exc).__name__))

    def repeated(groups):
        return [v for v in groups.values() if len(v) > 1]

    patterns = [[item for _, item in group] for group in skeleton.values()
                if len({k for k, _ in group}) > 1]
    return dict(schema="agr-reuse-audit/1", source_sha256=_hash(json.dumps(inventory).encode()),
                scanned=len(inventory), python_files=python_count, functions=count, failures=failures,
                duplicate_files=repeated(files), identical_ast=repeated(exact), differing_literals=patterns)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("output", type=Path)
    target = args.parse_args().output
    report = audit()
    with target.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
    print({k: len(v) if isinstance(v, list) else v for k, v in report.items()})


if __name__ == "__main__":
    main()
