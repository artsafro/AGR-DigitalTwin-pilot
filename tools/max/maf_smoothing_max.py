"""new-case: 3ds Max batch dump of per-face smoothing groups (dataset + FBX readback) for #2252.

3dsmaxbatch only (tools via ~/hermes_kanban/scripts/dcc_batch.py); works on a COPY of the scene, never saves.
Environment:
  AGR_SMOOTH_OUT     NEW folder (must not exist) for the outputs.
  AGR_SMOOTH_LAYER   layer whose nodes are dumped in export mode (default MAF; sub-layers included).
  AGR_SMOOTH_IMPORT  optional FBX path: readback mode - reset, import that FBX, dump every geometry node.
Outputs:
  meshes.jsonl       one JSON line per node: name, layer, instance group, world-space verts, triangle faces
                     (0-based), per-face smoothing-group bitmask (unsigned 32-bit) and material ID.
  maf_layer.fbx      export mode only: the layer's nodes exported with SmoothingGroups on.
  summary.json       counts (nodes, faces, groups used) and errors.
"""
import json
import os
from pathlib import Path

from pymxs import runtime as rt

OUT = Path(os.environ["AGR_SMOOTH_OUT"])
OUT.mkdir(parents=True, exist_ok=False)
LAYER = os.environ.get("AGR_SMOOTH_LAYER", "MAF")
IMPORT = os.environ.get("AGR_SMOOTH_IMPORT", "")
PICKED = []

DUMP_MS = r"""
fn agrSmoothDump obj path = (
    local m = snapshotAsMesh obj
    local fs = createFile path encoding:#utf8
    for i = 1 to m.numverts do (local p = getVert m i; format "v % % %\n" p.x p.y p.z to:fs)
    for i = 1 to m.numfaces do (
        local f = getFace m i
        format "f % % % % %\n" ((f.x as integer) - 1) ((f.y as integer) - 1) ((f.z as integer) - 1) \
            (getFaceSmoothGroup m i) (getFaceMatID m i) to:fs
    )
    close fs
    delete m
    ok
)
"""
rt.execute(DUMP_MS)


def layer_nodes(name):
    layers = [rt.LayerManager.getLayer(i) for i in range(rt.LayerManager.count)]
    names = [str(x.name) for x in layers]
    (OUT / "layers.json").write_text(json.dumps(names, ensure_ascii=False, indent=0), encoding="utf-8")
    picked = [x for x in layers if str(x.name).lower() == name.lower()]
    if not picked:  # e.g. "MAF" inside a longer layer name; every pick is listed in summary.json
        picked = [x for x in layers if name.lower() in str(x.name).lower()]
    if not picked:
        raise RuntimeError("layer not found: %s (layers: %s)" % (name, names))
    PICKED.extend(str(x.name) for x in picked)
    todo, nodes = list(picked), []
    while todo:
        cur = todo.pop()
        refs = rt.execute("fn agrLayerNodes l = (local a = #(); l.nodes &a; a)")(cur)
        nodes.extend(list(refs))
        for k in range(1, cur.getNumChildren() + 1):
            todo.append(cur.getChild(k))
    seen, unique = set(), []
    for n in nodes:
        if n.inode.handle not in seen:
            seen.add(n.inode.handle)
            unique.append(n)
    return unique


def dump(nodes, errors):
    groups_used, n_faces = {}, 0
    tmp = OUT / "_mesh.txt"
    with (OUT / "meshes.jsonl").open("w", encoding="utf-8") as fh:
        for node in nodes:
            if not rt.isKindOf(node, rt.GeometryClass) or rt.isKindOf(node, rt.TargetObject):
                continue
            try:
                rt.agrSmoothDump(node, str(tmp))
            except Exception as exc:  # report, never drop silently
                errors.append({"node": str(node.name), "error": str(exc)})
                continue
            verts, faces, sg, mat = [], [], [], []
            for line in tmp.read_text(encoding="utf-8-sig").splitlines():
                parts = line.split()
                if parts[0] == "v":
                    verts.append([float(x) for x in parts[1:4]])
                elif parts[0] == "f":
                    faces.append([int(x) for x in parts[1:4]])
                    sg.append(int(parts[4]) & 0xFFFFFFFF)
                    mat.append(int(parts[5]))
            inst = rt.execute("fn agrInst n = (local a = #(); InstanceMgr.GetInstances n &a; a)")(node)
            group = sorted(str(x.name) for x in inst)
            for g in sg:
                groups_used[g] = groups_used.get(g, 0) + 1
            n_faces += len(faces)
            fh.write(json.dumps({"name": str(node.name), "layer": str(node.layer.name), "class":
                                 str(rt.classOf(node.baseObject)), "instances": group, "verts": verts,
                                 "faces": faces, "sg": sg, "mat": mat}) + "\n")
    if tmp.exists():
        tmp.unlink()
    return n_faces, groups_used


errors = []
if IMPORT:
    rt.resetMaxFile(rt.Name("noPrompt"))
    rt.FBXImporterSetParam("SmoothingGroups", True)
    rt.importFile(IMPORT, rt.Name("noPrompt"), using=rt.FBXIMP)
    nodes = list(rt.objects)
    mode = "readback"
else:
    nodes = layer_nodes(LAYER)
    mode = "export"
n_faces, used = dump(nodes, errors)
if mode == "export":
    rt.clearSelection()
    rt.select(rt.Array(*[n for n in nodes if rt.isKindOf(n, rt.GeometryClass)]))
    rt.FBXExporterSetParam("SmoothingGroups", True)
    rt.FBXExporterSetParam("Triangulate", False)
    rt.FBXExporterSetParam("ConvertUnit", "m")
    rt.FBXExporterSetParam("UpAxis", "Z")
    rt.exportFile(str(OUT / "maf_layer.fbx"), rt.Name("noPrompt"), selectedOnly=True, using=rt.FBXEXP)
top = sorted(used.items(), key=lambda kv: -kv[1])[:20]
(OUT / "summary.json").write_text(json.dumps({
    "mode": mode, "layer": LAYER, "layers_picked": PICKED, "import": IMPORT, "max_file": str(rt.maxFilePath) + str(rt.maxFileName),
    "nodes": len(nodes), "faces": n_faces, "groups_top": top, "distinct_groups": len(used),
    "errors": errors}, indent=1), encoding="utf-8")
print("AGR_SMOOTH_DONE", mode, len(nodes), n_faces)
