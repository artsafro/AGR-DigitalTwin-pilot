"""Pattern: new-case. Assemble a review mesh from explicit metre-space AGR components.

Children instantiate geometry. Extra dependencies invalidate consumers without
instantiating the prerequisite twice. No implicit placement or delivery approval.
"""

from functools import partial
from graphlib import TopologicalSorter
from pathlib import Path
import sys
import tempfile
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat

from dt_ai.core.incremental import BuildRun
from dt_ai.core.io import digest, inside, json_bytes, read_json, write_json
from dt_ai.core.provenance import Name
from dt_ai.core.publication import rename_new
from dt_ai.geometry import smoothing_rule
from dt_ai.parts.gate1 import require_bound_write


class Component(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    kind: Literal["site", "building", "floor", "facade", "ground", "maf", "flora"]
    source: str | None = Field(default=None, min_length=1)
    children: list[Name] = Field(default_factory=list)
    depends_on: list[Name] = Field(default_factory=list)
    offset_m: tuple[StrictFloat, StrictFloat, StrictFloat] = (0.0, 0.0, 0.0)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal["agr-model/1"] = Field(alias="schema")
    root: Name
    nodes: dict[Name, Component]

    def order(self):
        if self.root not in self.nodes:
            raise ValueError("unknown model root")
        edges = {}
        for name, node in self.nodes.items():
            if bool(node.source) == bool(node.children):
                raise ValueError(f"{name}: supply either source or children")
            refs = node.children + node.depends_on
            if len(set(refs)) != len(refs) or any(ref not in self.nodes for ref in refs):
                raise ValueError(f"{name}: duplicate or unknown dependency")
            edges[name] = refs
        order = list(TopologicalSorter(edges).static_order())
        used = {self.root}
        for name in reversed(order):
            if name in used:
                used.update(self.nodes[name].children)
        if used != self.nodes.keys():
            raise ValueError(f"unplaced nodes: {sorted(self.nodes.keys() - used)}")
        return order


def _mesh(data):
    if data["units"] != "m" or not isinstance(data["meshes"], list) or not data["meshes"]:
        raise ValueError("expected a nonempty AGR mesh in metres")
    names = set()
    for part in data["meshes"] + data.get("helpers", []):
        name = part["name"]
        if not isinstance(name, str) or not name.strip() or "/" in name or name in names:
            raise ValueError("invalid or duplicate object name")
        names.add(name)
    for part in data["meshes"]:
        faces = part["triangles"]
        smoothing_rule.validate_mesh(part["vertices"], faces)
        if any(len(f) != 3 or len(set(f)) != 3 or any(type(i) is not int for i in f) for f in faces):
            raise ValueError("invalid triangles")
        ids = part["material_ids"]
        if len(ids) != len(faces) or any(type(i) is not int or i < 1 for i in ids):
            raise ValueError("expected a positive material ID per triangle")
        if "polygons" in part:
            smoothing_rule.validate_mesh(part["vertices"], part["polygons"])
    return dict(meshes=data["meshes"], helpers=data.get("helpers", []))


def _plus(a, b):
    return [x + y for x, y in zip(a, b, strict=True)]


def _compose(name, node, children):
    return [
        (f"{name}/{path}", leaf, _plus(offset, node.offset_m))
        for child in node.children
        for path, leaf, offset in children[child]
    ]


def _place(data, prefix, offset):
    return dict(
        meshes=[
            dict(m, name=f"{prefix}/{m['name']}", vertices=[_plus(v, offset) for v in m["vertices"]])
            for m in data["meshes"]
        ],
        helpers=[
            dict(h, name=f"{prefix}/{h['name']}", location=_plus(h["location"], offset))
            for h in data["helpers"]
        ],
    )


def _checked(path, hashes):
    raw = path.read_bytes()
    if digest(raw) != hashes[path]:
        raise ValueError(f"input changed before caching: {path}")
    return read_json(raw)


def _load(node, path, hashes, standard, run):
    data = _checked(path, hashes)
    if data.get("schema") == "agr-building/1":
        if node.kind != "facade":
            raise ValueError("building measurements require a facade component")
        from dt_ai.geometry import facade
        from dt_ai.intake import transfer_review

        building, panels, identity = transfer_review._building(path)
        if identity != hashes[path] or building != data:
            raise ValueError("facade measurements changed before caching")
        data, _ = facade.build(
            list(panels.values()), building["parameters"], _checked(standard, hashes), run=run
        )
    return _mesh(data)


def _assemble(model, order, sources, hashes, run, standard, measured):
    from dt_ai.geometry import facade
    from dt_ai.intake import transfer_review

    owners = (__file__, smoothing_rule.__file__)
    if standard:
        from adapters.max.agr_tools import windowgen_core

        engine = [
            digest(Path(p).read_bytes())
            for p in (facade.__file__, transfer_review.__file__, windowgen_core.__file__)
        ]
    graph, plans, geometry = {}, {}, {}
    uses = {}
    # Count references before expanding a shared DAG into individual instances.
    for name in order:
        node = model.nodes[name]
        uses[name] = 1 if node.source else sum(uses[c] for c in node.children)
        if uses[name] > 100_000:
            raise ValueError("review scene exceeds 100000 instances")
    for name in order:
        node = model.nodes[name]
        info = node.model_dump(mode="json", exclude_none=True)
        if node.source:
            path = sources[name]
            info["source_sha256"] = hashes[path]
            if name in measured:
                info["standard_sha256"] = hashes[standard]
                info["generator_sha256"] = digest(json_bytes(engine))
        deps = {key: graph[key]["fingerprint"] for key in node.children + node.depends_on}
        fingerprint = digest(json_bytes([name, info, deps]))
        graph[name] = dict(info, fingerprint=fingerprint)
        if node.source:
            load = partial(_load, node, path, hashes, standard, run)
            geometry[name] = run.cached("component", name, fingerprint, owners, load)
            plans[name] = [(name, name, node.offset_m)]
        else:
            plans[name] = run.cached(
                "component", name, fingerprint, owners, partial(_compose, name, node, plans)
            )
    scene = dict(source="model-review", units="m", meshes=[], helpers=[])
    for prefix, leaf, offset in plans[model.root]:
        placed = run.cached(
            "instance",
            prefix,
            [graph[leaf]["fingerprint"], prefix, offset],
            owners,
            partial(_place, geometry[leaf], prefix, offset),
        )
        for field in ("meshes", "helpers"):
            scene[field].extend(placed[field])
    return scene, dict(schema="agr-model-graph/1", root=model.root, nodes=graph, delivery_passed=False)


def assemble(root: Path, manifest: Path, output: Path, *, cache_dir=None, profile_run=False):
    """Validate the complete DAG before any cache writes. Always publish a fresh review directory."""
    run = BuildRun("dt build --model", output, cache_dir, profile_run)
    require_bound_write(manifest, outputs=run.outputs)
    if output.exists() or output.is_symlink():
        raise ValueError(f"expected new output: {output}")
    raw = manifest.read_bytes()
    model = Model.model_validate(read_json(raw))
    order = model.order()
    sources = {
        name: inside(manifest.parent, node.source) for name, node in model.nodes.items() if node.source
    }
    paths = set(sources.values())
    require_bound_write(manifest, *paths, outputs=run.outputs)
    run.check_inputs([manifest, *paths])
    hashes = {path: digest(path.read_bytes()) for path in paths}
    hashes[manifest] = digest(raw)
    standard = None
    measured = set()
    for name, path in sources.items():
        if model.nodes[name].kind == "facade":
            data = _checked(path, hashes)
            if isinstance(data, dict) and data.get("schema") == "agr-building/1":
                measured.add(name)
    if measured:
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        standard = root / "library/windows/standard.json"
        require_bound_write(standard, outputs=run.outputs)
        hashes[standard] = digest(standard.read_bytes())
    try:
        scene, graph = _assemble(model, order, sources, hashes, run, standard, measured)
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        raise ValueError(f"invalid model source: {exc}") from exc
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        staging = Path(tmp) / "result"
        with run.stage("publish"):
            write_json(staging / "mesh.json", scene)
            write_json(staging / "model-graph.json", graph)
        run.finish(staging)
        require_bound_write(*hashes, outputs=run.outputs)
        if any(digest(p.read_bytes()) != h for p, h in hashes.items()):
            raise ValueError("model inputs changed during assembly")
        rename_new(staging, output)
    return len(scene["meshes"])
