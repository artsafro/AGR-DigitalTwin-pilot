"""V004 piece split [D443] (#2172): crossings inside one piece fail, crossings between separate pieces are reported.

A piece is a connected group of polygons joined through shared 0.002 m vertex clusters (the #197 / #219
split). Controls: a known-bad single piece must still fail; a mesh whose only crossings join separate
pieces passes and reports the counts.
"""
import math

import numpy as np
import pytest

from twinqa.geometry.mesh import vertex_cluster_ids
from twinqa.geometry.topology import TOL_M, count_defects
from twinqa.scene import _topology_finding

from test_topology import _copies, _grid_box, _cat, _rigid_motion, _axis_cuts, two_cubes

PROFILE = {"geometry": {}}

# One triangle pierced by a fan that shares vertex 0 with it: one piece, one proper crossing.
SHARED = [(0, 0, 0), (2, 0, 0), (0, 2, 0), (1, 1, 1), (1, 1, -1)]
SHARED_FACES = [(0, 1, 2), (0, 3, 4)]
# A floor triangle pierced by a separate (unconnected) subdivided blade: two pieces, one crossing.
BLADE = [(-1, -1, 0), (1, -1, 0), (0, 1, 0), (0, -0.3, -0.5), (0, -0.1, 0.5), (0, -0.5, 0.5),
         (0, -0.2, 0), (0, -0.4, 0), (-2, -1, 0), (-1, -2, 0)]
BLADE_FACES = [(0, 1, 2), (3, 6, 7), (6, 4, 5), (6, 5, 7), (0, 8, 9)]


def _finding(counts, name="SM_Test_K_1_Main"):
    return _topology_finding([{"name": name, "topology": counts}], PROFILE, "synthetic.fbx")


def _split_ok(c):
    assert c["intra_piece_self_intersections"] + c["inter_piece_self_intersections"] == c["self_intersections"]
    dup = c["duplicate_vertices"] + c["duplicate_edges"] + c["duplicate_polygons"]
    assert c["duplicates_and_intra_piece_self_intersections"] == dup + c["intra_piece_self_intersections"]
    assert c["duplicates_and_self_intersections"] == dup + c["self_intersections"]


def test_inter_piece_crossings_are_reported_not_failed():
    counts = count_defects(*_copies(BLADE, BLADE_FACES))
    _split_ok(counts)
    assert counts["inter_piece_self_intersections"] >= 101
    assert counts["intra_piece_self_intersections"] == 0
    assert counts["pieces"] == 202
    assert counts["duplicates_and_self_intersections"] > 100  # raw regulatory count unchanged
    finding = _finding(counts)
    assert finding.status == "pass"
    assert "inter-piece" in finding.observed and "D443" in finding.observed
    assert finding.data["inter_piece_self_intersections"]["SM_Test_K_1_Main"] == counts["inter_piece_self_intersections"]


def test_intra_piece_self_intersection_control_still_fails():
    counts = count_defects(*_copies(SHARED, SHARED_FACES))
    _split_ok(counts)
    assert counts["intra_piece_self_intersections"] == 101
    assert counts["inter_piece_self_intersections"] == 0
    assert _finding(counts).status == "fail"


def test_duplicates_inside_a_piece_still_fail():
    verts, faces = _copies(SHARED, SHARED_FACES)
    counts = count_defects(verts, faces + faces[:101])  # 101 duplicated polygons, all in their own piece
    assert counts["duplicate_polygons"] >= 101
    assert _finding(counts).status == "fail"


@pytest.mark.parametrize("key", ["isolated_vertices", "isolated_edges", "isolated_polygons", "zero_length_edges"])
def test_element_defects_still_fail_with_inter_piece_only_crossings(key):
    counts = count_defects(*_copies(BLADE, BLADE_FACES))
    counts[key] = 1
    assert _finding(counts).status == "fail"


def test_mixed_intra_over_limit_fails_and_at_limit_passes():
    blade_v, blade_f = _copies(BLADE, BLADE_FACES, n=150)
    shared_v, shared_f = _copies(np.asarray(SHARED) + (0, 50, 0), SHARED_FACES, n=101)
    over = count_defects(*_cat(blade_v, blade_f, shared_v, shared_f))
    _split_ok(over)
    assert over["intra_piece_self_intersections"] == 101 and over["inter_piece_self_intersections"] >= 150
    assert _finding(over).status == "fail"
    shared_v, shared_f = _copies(np.asarray(SHARED) + (0, 50, 0), SHARED_FACES, n=100)
    at = count_defects(*_cat(blade_v, blade_f, shared_v, shared_f))
    assert at["duplicates_and_intra_piece_self_intersections"] == 100
    assert _finding(at).status == "pass"


def test_pieces_touching_within_tolerance_are_one_piece():
    """Conservative piece rule: a blade whose foot vertex lies within 2 mm of a floor vertex joins the floor."""
    verts = np.asarray(BLADE, dtype=np.float64).copy()
    verts[5] = verts[8] + (0, 0, TOL_M / 2)  # blade corner welded (within tol) onto the floor piece
    counts = count_defects(verts, BLADE_FACES)
    _split_ok(counts)
    assert counts["pieces"] == 1
    assert counts["inter_piece_self_intersections"] == 0


def test_overlapping_separate_cubes_are_inter_piece():
    counts = count_defects(*two_cubes((0.5, 0.5, 0.5)))
    _split_ok(counts)
    assert counts["pieces"] == 2
    assert counts["self_intersections"] > 0 and counts["intra_piece_self_intersections"] == 0


def test_empty_mesh_has_zero_pieces():
    counts = count_defects(np.zeros((0, 3)), [])
    assert counts["pieces"] == 0
    assert counts["intra_piece_self_intersections"] == counts["inter_piece_self_intersections"] == 0
    assert counts["duplicates_and_intra_piece_self_intersections"] == 0


# --- scene finding: fail-closed on legacy, inconsistent or malformed split ------------------------

def _topo(**kw):
    base = {"duplicate_vertices": 0, "duplicate_edges": 0, "duplicate_polygons": 0, "self_intersections": 500,
            "isolated_vertices": 0, "isolated_edges": 0, "isolated_polygons": 0, "zero_length_edges": 0,
            "duplicates_and_self_intersections": 500, "tol_m": 0.002, "pieces": 7,
            "intra_piece_self_intersections": 0, "inter_piece_self_intersections": 500,
            "duplicates_and_intra_piece_self_intersections": 0}
    base.update(kw)
    return base


def test_valid_split_passes_with_report():
    finding = _finding(_topo())
    assert finding.status == "pass"
    assert "500" in finding.observed


@pytest.mark.parametrize("bad", [
    {"intra_piece_self_intersections": None, "inter_piece_self_intersections": None,
     "duplicates_and_intra_piece_self_intersections": None},          # legacy readback: no split keys
    {"inter_piece_self_intersections": 400},                          # intra + inter != self_intersections
    {"duplicates_and_intra_piece_self_intersections": 5},             # dup + intra mismatch
    {"inter_piece_self_intersections": -1, "intra_piece_self_intersections": 501,
     "duplicates_and_intra_piece_self_intersections": 501},           # negative count
    {"inter_piece_self_intersections": float("nan")},                 # NaN
    {"inter_piece_self_intersections": math.inf},                     # inf
    {"inter_piece_self_intersections": "500"},                        # alternate form (string)
    {"inter_piece_self_intersections": 500.5},                        # truncated / non-integer
    {"inter_piece_self_intersections": True},                         # bool is not a count
])
def test_malformed_split_falls_back_to_raw_count_and_fails(bad):
    topo = _topo(**bad)
    for key, value in bad.items():
        if value is None:
            topo.pop(key)
    finding = _finding(topo)
    assert finding.status == "fail"
    assert "piece split" in finding.observed


def test_valid_and_malformed_meshes_mixed():
    good = {"name": "SM_A_Main", "topology": _topo()}
    bad = {"name": "SM_B_Main", "topology": _topo(inter_piece_self_intersections=499)}
    finding = _topology_finding([good, bad], PROFILE, "synthetic.fbx")
    assert finding.status == "fail"
    assert "SM_B_Main" in finding.observed and "SM_A_Main" not in finding.observed.split("inter-piece")[0]


# --- probes: split invariants on generated meshes ------------------------------------------------

def _pieces_by_bfs(verts, faces):
    """Independent piece labelling (BFS over a cluster adjacency) for the probe."""
    cl = vertex_cluster_ids(np.asarray(verts, dtype=np.float64), TOL_M)
    by_cluster = {}
    for p, f in enumerate(faces):
        for v in f:
            by_cluster.setdefault(int(cl[v]), []).append(p)
    label = [-1] * len(faces)
    cur = 0
    for start in range(len(faces)):
        if label[start] >= 0:
            continue
        stack = [start]
        label[start] = cur
        while stack:
            p = stack.pop()
            for v in faces[p]:
                for q in by_cluster[int(cl[v])]:
                    if label[q] < 0:
                        label[q] = cur
                        stack.append(q)
        cur += 1
    return label, cur


@pytest.mark.parametrize("seed", range(40))
def test_probe_split_matches_restricted_candidates(seed):
    """intra == count over intra-piece candidate pairs only (#219 method); pieces == BFS count;
    moving one piece far away keeps intra and drops the inter count to 0."""
    rng = np.random.default_rng(seed)
    cuts = [_axis_cuts(rng) for _ in range(3)]
    verts, faces = _grid_box(0.0, 1.0, 0.0, 1.0, 0.0, 1.0, *cuts)
    depth = float(rng.uniform(0.1, 0.4))
    sunk_v, sunk_f = _grid_box(0.1, 0.9, 0.1, 0.9, 1.0 - depth, 1.5 - depth, [], [], [1.0])
    n_sunk = len(sunk_v)
    if seed % 2:  # odd seeds: add a single-piece self-crossing (shared-vertex fan) far from the boxes
        sv, sf = _copies(np.asarray(SHARED) + (10, 0, 0), SHARED_FACES, n=int(rng.integers(1, 5)))
        sunk_v, sunk_f = _cat(sunk_v, sunk_f, sv, sf)
    rotation, translation = _rigid_motion(rng)
    mv, mf = _cat(verts, faces, sunk_v, sunk_f)
    mv = np.asarray(mv) @ rotation.T + translation
    counts = count_defects(mv, mf)
    _split_ok(counts)
    label, n_pieces = _pieces_by_bfs(mv, mf)
    assert counts["pieces"] == n_pieces
    all_pairs = [(i, j) for i in range(len(mf)) for j in range(i + 1, len(mf))]
    intra_pairs = [(i, j) for i, j in all_pairs if label[i] == label[j]]
    restricted = count_defects(mv, mf, candidate_pairs=intra_pairs)["self_intersections"]
    assert counts["intra_piece_self_intersections"] == restricted
    assert counts["inter_piece_self_intersections"] > 0
    assert (counts["intra_piece_self_intersections"] > 0) == bool(seed % 2)
    far_v = np.asarray(mv).copy()
    far_v[len(verts):len(verts) + n_sunk] += (0, 0, 100.0)
    far = count_defects(far_v, mf)
    assert far["inter_piece_self_intersections"] == 0
    assert far["intra_piece_self_intersections"] == counts["intra_piece_self_intersections"]
