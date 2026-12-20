"""DCC half of the site placement wrapper in a real background Blender (#296, opt-in `-m blender`).

Synthetic Ground and library meshes (generated here, never user files): facts -> engine -> plan -> Blender
instancing -> readback; the scene must equal the engine output, carry the seed and the run record, delete only
the proven bottom faces and sink every instance 10 cm at its pivot.
"""
import json
import subprocess
from pathlib import Path

import pytest

from dt_ai.placement import engine
from tools import placement_site as ps
from twinqa.scene import find_blender

pytestmark = pytest.mark.blender

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "blender" / "placement_instance.py"
OFFSET = [100.0, 200.0, 0.0]


def blender(*args):
    exe = find_blender()
    if exe is None:
        pytest.skip("Blender not installed")
    r = subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "1", "--python",
                        str(SCRIPT), "--", *map(str, args)], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]


def box(lo, hi):
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    v = [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1],
         [x0, y1, z1]]
    f = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    return {"vertices": v, "faces": f}


def hex_prism(r=0.3, h=0.45):
    """n-gon bottom and top (6 vertices each): the deleted bottom removes 4 triangles."""
    import math
    ring = [[r * math.cos(math.radians(60 * k)), r * math.sin(math.radians(60 * k))] for k in range(6)]
    v = [[x, y, 0.0] for x, y in ring] + [[x, y, h] for x, y in ring]
    f = [list(range(5, -1, -1)), list(range(6, 12))] + [[k, (k + 1) % 6, 6 + (k + 1) % 6, 6 + k] for k in range(6)]
    return {"vertices": v, "faces": f}


def ground_mesh(n=8, size=40.0, z0=10.0, slope=0.02):
    vs, fs = [], []
    for j in range(n + 1):
        for i in range(n + 1):
            x, y = 80.0 + size * i / n, 180.0 + size * j / n
            vs.append([x, y, z0 + slope * (x - 80.0)])
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            fs += [[a, a + 1, a + n + 2], [a, a + n + 2, a + n + 1]]
    return vs, fs


@pytest.mark.usefixtures("staged_writer")
def test_blender_scene_equals_engine_output(tmp_path):
    vs, fs = ground_mesh()
    libs = [{"id": "TREE", "mesh": box([-1, -1, 0.5], [1, 1, 5.5]), "base_scale": 1.0},
            {"id": "BUSH", "mesh": box([-0.5, -0.5, 0], [0.5, 0.5, 0.9]), "base_scale": 1.12},
            {"id": "BENCH", "mesh": box([-0.9, -0.25, 0], [0.9, 0.25, 0.8])},
            {"id": "STOOL", "mesh": hex_prism()}]
    spec = {"libraries": libs,
            "ground": {"mesh": {"vertices": [[x - OFFSET[0], y - OFFSET[1], z - OFFSET[2]] for x, y, z in vs],
                                "faces": fs}}}
    (tmp_path / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    blender("facts", tmp_path / "spec.json", tmp_path / "facts.json")
    facts = json.loads((tmp_path / "facts.json").read_text(encoding="utf-8"))
    assert facts["BUSH"]["bbox_max"][2] == pytest.approx(0.9 * 1.12, abs=1e-5)
    assert [f["index"] for f in facts["BENCH"]["bottom_faces"]] == [0]
    lib = [ps.flora_entry("TREE", facts["TREE"], (4.5, 5.5)), ps.flora_entry("BUSH", facts["BUSH"], (1.0, 1.5)),
           ps.maf_entry("BENCH", facts["BENCH"], [1.8, 0.5, 0.8]),
           ps.maf_entry("STOOL", facts["STOOL"], [0.6, 0.52, 0.45])]
    pts = [{"x": 88.0 + 2.5 * k, "y": 190.0 + 2 * (k % 5), "z": 0.0, "label": ["T", "B", "M", "S"][k % 4],
            "handle": f"P{k:02d}", "inside": True, "rotation": 17.0 * k, "position": None} for k in range(12)]
    assign = {"T": "TREE", "B": "BUSH", "M": "BENCH", "S": "STOOL"}
    keep, excl = ps.select_points(pts, assign)
    rep = engine.place(keep, vs, fs, lib, 4242, label_map=assign)
    plan = ps.make_plan(rep, facts, OFFSET)
    assert any(it["delete_polygons"] for it in plan["instances"])
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    spec["run_record"] = {"seed": rep["seed"], "engine_report_sha256": ps.report_sha256(rep),
                          "input_hashes": rep["input_hashes"]}
    (tmp_path / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    blend = tmp_path / "out_v001.blend"
    blender("instance", tmp_path / "spec.json", tmp_path / "plan.json", blend, tmp_path / "rb.json")
    rb = json.loads((tmp_path / "rb.json").read_text(encoding="utf-8"))
    assert blend.is_file()
    assert ps.compare_scene(rep, rb, facts, OFFSET, tol=1e-4) == []
    assert rb["seed"] == 4242 and rb["run_record"]["engine_report_sha256"] == ps.report_sha256(rep)
    s = ps.sinking(rb, kind_of={"TREE": "flora", "BUSH": "flora", "BENCH": "maf", "STOOL": "maf"})
    assert s["ok"], s
    assert s["measured"] == 12
    # placed triangles after the proven bottom deletion: box 12 -> 10 (quad), hex prism 20 -> 16 (n-gon)
    assert rb["library_triangles"] == {"TREE": 12, "BUSH": 12, "BENCH": 12, "STOOL": 20}
    by = {r["handle"]: r for r in rb["instances"]}
    want = {"BENCH": 10, "STOOL": 16, "TREE": 12, "BUSH": 12}
    for it in plan["instances"]:
        lid = it["library_id"]
        assert by[it["handle"]]["triangles"] == (want[lid] if it["delete_polygons"] else rb["library_triangles"][lid])
    assert {it["library_id"] for it in plan["instances"] if it["delete_polygons"]} == {"BENCH", "STOOL"}
    tri = ps.scene_triangles(rb)
    assert tri["STOOL"]["total"] == 16 * 3 and tri["BENCH"]["total"] == 10 * 3
    # a second save onto the same path is refused (new versioned paths only)
    r = subprocess.run([find_blender(), "--background", "--factory-startup", "--python-exit-code", "1",
                        "--python", str(SCRIPT), "--", "instance", str(tmp_path / "spec.json"),
                        str(tmp_path / "plan.json"), str(blend), str(tmp_path / "rb2.json")],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode != 0 and not (tmp_path / "rb2.json").exists()


# --- #2094: Ground height under the pivot in scene coordinates for a transformed FBX Ground -------------------

GEN_FBX = r"""
import bpy, json, sys
cases = json.loads(sys.argv[sys.argv.index("--") + 1])
for c in cases:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    h = c["half"]
    me = bpy.data.meshes.new("Ground")
    me.from_pydata([(-h, -h, 0.0), (h, -h, 0.0), (h, h, 0.0), (-h, h, 0.0)], [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new("Ground", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = c["location"]
    ob.rotation_euler = c["rotation"]
    ob.scale = c["scale"]
    bpy.ops.export_scene.fbx(filepath=c["fbx"], use_selection=False, object_types={"MESH"})
"""

READ_BLEND = r"""
import bpy, json, sys
g = bpy.data.objects["Ground"]
print("GROUND_JSON=" + json.dumps({"matrix": [list(r) for r in g.matrix_world],
                                   "vertices": [list(v.co) for v in g.data.vertices]}))
"""


def _plane_z(case, x, y):
    """Known scene Z of the generated plane (local z = 0) under (x, y): R = Rz Ry Rx, Ry = 0 here."""
    import math
    ax, ay, az = case["rotation"]
    assert ay == 0.0
    n = (math.sin(az) * math.sin(ax), -math.cos(az) * math.sin(ax), math.cos(ax))
    lx, ly, lz = case["location"]
    return lz - (n[0] * (x - lx) + n[1] * (y - ly)) / n[2]


def _probe_plan(points, z_of):
    """One unit box per probe pivot, its bottom placed 10 cm below the expected Ground z (a miss: at 0)."""
    inst = []
    for k, (x, y) in enumerate(points):
        z = z_of(x, y)
        base = (z if z is not None else 0.0) - 0.1
        inst.append({"name": f"I{k:02d}", "handle": f"H{k:02d}", "library_id": "BOX", "delete_polygons": [],
                     "scene_pivot": [x, y, base + 0.1],
                     "matrix": [[1, 0, 0, x], [0, 1, 0, y], [0, 0, 1, base], [0, 0, 0, 1]]})
    return {"seed": 1, "engine_schema": "test", "instances": inst}


def _run_instance(tmp_path, tag, ground, plan):
    spec = {"libraries": [{"id": "BOX", "mesh": box([-0.5, -0.5, 0.0], [0.5, 0.5, 1.0])}], "ground": ground}
    sp, pp = tmp_path / f"{tag}_spec.json", tmp_path / f"{tag}_plan.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    pp.write_text(json.dumps(plan), encoding="utf-8")
    blend, rb = tmp_path / f"{tag}_v001.blend", tmp_path / f"{tag}_rb.json"
    blender("instance", sp, pp, blend, rb)
    return blend, json.loads(rb.read_text(encoding="utf-8"))


def _blend_ground(blend):
    exe = find_blender()
    assert exe is not None
    r = subprocess.run([exe, "--background", str(blend), "--python-exit-code", "1",
                        "--python-expr", READ_BLEND], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    line = next(x for x in r.stdout.splitlines() if x.startswith("GROUND_JSON="))
    return json.loads(line[len("GROUND_JSON="):])


TRANSFORMED = [
    # XY shift (main: the scene-space ray misses the object-space plane -> None)
    {"tag": "xy", "location": [20.0, 0.0, 5.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0],
     "half": 5.0, "inside": [(20.0, 0.0), (23.0, -2.5), (16.0, 4.0)], "outside": [(0.0, 0.0), (26.0, 0.0)]},
    # Z shift only (main: local hit z 0 reported as scene z instead of 5)
    {"tag": "z", "location": [0.0, 0.0, 5.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0],
     "half": 5.0, "inside": [(0.0, 0.0), (3.0, -4.0)], "outside": [(7.0, 7.0)]},
    # rotated about Z, tilted about X, scaled: the scene Z varies across the footprint
    {"tag": "rot", "location": [-30.0, 10.0, 3.0], "rotation": [0.2, 0.0, 0.5], "scale": [2.0, 2.0, 2.0],
     "half": 5.0, "inside": [(-30.0, 10.0), (-25.0, 12.0), (-33.0, 4.0)], "outside": [(-30.0, 25.0)]},
]


@pytest.mark.usefixtures("staged_writer")
def test_ground_height_in_scene_coordinates_for_transformed_fbx(tmp_path):
    """#2094: ground_z_at_pivot is the scene Z of the Ground hit, whatever the imported FBX node transform;
    a pivot outside the footprint stays a miss; Ground geometry and transform are kept."""
    cases = [{**c, "fbx": str(tmp_path / f"ground_{c['tag']}.fbx")} for c in TRANSFORMED]
    exe = find_blender()
    if exe is None:
        pytest.skip("Blender not installed")
    r = subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "1", "--python-expr",
                        GEN_FBX, "--", json.dumps(cases)], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    report, bad, runs = [], [], []
    for c in cases:
        pts = c["inside"] + c["outside"]
        n_in = len(c["inside"])
        plan = _probe_plan(pts, lambda x, y, c=c: _plane_z(c, x, y) if (x, y) in c["inside"] else None)
        blend, rb = _run_instance(tmp_path, c["tag"], {"fbx": c["fbx"]}, plan)
        by = {row["name"]: row for row in rb["instances"]}
        runs.append((c, n_in, blend, rb, by))
        for k, (x, y) in enumerate(pts):
            got = by[f"I{k:02d}"]["ground_z_at_pivot"]
            want = _plane_z(c, x, y) if k < n_in else None
            ok = got is None if want is None else (got is not None and abs(got - want) <= 1e-4)
            report.append(f"{c['tag']} ({x}, {y}): actual {got} expected {want} {'ok' if ok else 'WRONG'}")
            if not ok:
                bad.append(report[-1])
    print("\n".join(report))
    assert not bad, "\n".join(bad)
    for c, n_in, blend, rb, by in runs:
        # the known scene height feeds the unchanged sinking comparison: 10 cm at every inside pivot
        inside = {**rb, "instances": [by[f"I{k:02d}"] for k in range(n_in)]}
        s = ps.sinking(inside)
        assert s["ok"] and s["measured"] == n_in, s
        # a miss stays a miss: fail-closed, never a measured sink
        s_all = ps.sinking(rb)
        assert not s_all["ok"] and s_all["measured"] == n_in
        assert [b["sink_m"] for b in s_all["out_of_tol"]] == [None] * len(c["outside"])
        # Ground geometry and its non-identity transform are preserved in the saved scene
        g = _blend_ground(blend)
        ident = [[float(i == j) for j in range(4)] for i in range(4)]
        assert max(abs(g["matrix"][i][j] - ident[i][j]) for i in range(4) for j in range(4)) > 0.1
        assert len(g["vertices"]) == 4 and all(abs(v[2]) < 1e-5 for v in g["vertices"])


@pytest.mark.usefixtures("staged_writer")
def test_ground_height_inline_identity_unchanged(tmp_path):
    """Control: inline Ground mesh (identity) at a known height keeps its scene z; outside is a miss."""
    vs = [[-5.0, -5.0, 2.0], [5.0, -5.0, 2.0], [5.0, 5.0, 3.0], [-5.0, 5.0, 3.0]]
    pts = [(0.0, 0.0), (2.0, -5.0 + 1.0), (9.0, 0.0)]
    z_of = {pts[0]: 2.5, pts[1]: 2.1, pts[2]: None}
    _blend, rb = _run_instance(tmp_path, "inline", {"mesh": {"vertices": vs, "faces": [[0, 1, 2, 3]]}},
                               _probe_plan(pts, lambda x, y: z_of[(x, y)]))
    got = [row["ground_z_at_pivot"] for row in sorted(rb["instances"], key=lambda r: r["name"])]
    assert got[0] == pytest.approx(2.5, abs=1e-5) and got[1] == pytest.approx(2.1, abs=1e-5) and got[2] is None
    print(f"inline: actual {got} expected [2.5, 2.1, None]")


@pytest.fixture
def staged_writer(native_writer, monkeypatch):
    import sys
    monkeypatch.setattr(sys.modules[__name__], "SCRIPT", native_writer / "tools/blender/placement_instance.py")
