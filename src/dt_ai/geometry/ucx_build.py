"""Shared UCX collision builder for the Main and Ground targets (reg p.36-37 §13; docs/domain/areas/ucx.md).

Pattern: none - generalises the job-local KPP1 / PSU275 `vpm_ucx.py` hand-placed boxes into one tool
(REVIEW_CHECKLIST Q1: new-case: UCX construction from an accepted mesh, Main + Ground).

numpy only (no bpy), so the same code runs inside Blender (`tools/blender/ucx_build.py`) and under pytest.
Input is a triangle mesh in world metres (`verts` (N, 3), `tris` (M, 3)); output is a list of convex,
closed, triangulated pieces (Main: boxes with 8 vertices / 12 triangles, the
primitive of 350 of 354 delivered pieces, docs/research/ucx-etalon-analysis.md; Ground: prisms over convex
polygons), no UV and no material slots by construction.

Main (OKS): the mesh is rotated into its dominant facade frame (pieces follow the facade, analysis rule 2),
its surface is voxelised conservatively (`cell` metres), the exterior is flood-filled from the padded grid
border so courtyards and passages wider than a cell stay open, and the solid cells are merged greedily
into boxes. Every box is shrunk by gap/2 per side, so two pieces are always at least `gap` apart in the
facade frame: no intersection and no touch (R09) by construction, gap inside the [D098] band (R10).
Every surface point lies in a solid cell, so the Main -> UCX deviation is at most the gap/2 shrink plus
the sampling spacing; an exposed UCX face belongs to a cell crossed by the surface, so UCX -> Main is at
most one cell diagonal. When the boxes exceed the [D012] triangle budget the cell grows and the build
repeats (`budget_mode="fit"`, default); a build that still exceeds it keeps the coarsest attempt and reports
`over_budget_by` - never a refusal [D433] (#2050: form first; the file fits by raising render-mesh triangles).
`budget_mode="form"` keeps the given cell and only reports the budget.

Ground (#326): binary space partition of the covered plan into convex prisms (2k vertices, 4k - 4
triangles over a convex k-gon) with planar tops. The covered-region outline (overlapping layer edges of a
method-C layered surface are not outline), steep-face traces and layer edges serve as cut lines; a leaf is
cut until its top is within `tol` of the surface envelope (R11: 10 cm) or `min_cell` is reached; the
achieved maximum is exact over the leaf and returned, never hidden. Pieces stay inside the covered plan
(voids stay open) and are shrunk by gap/2 per edge.
R11-R13 use one-sided model -> UCX deviation [D134]; exposed UCX -> model distance and Ground
footprint overhang are diagnostics only, not tolerance gates. Coverage and functional voids still apply.

Thin-element exclusion (R04), target inventory (R01-R03) and stair shape (R14) are the caller's choice of
input objects; this module does not classify them.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np

# [D012] budget owner (#1962); stdlib, so it loads inside Blender (the drivers put src/ on sys.path).
from twinqa.geometry.ucx_audit import d012_budget_report, ucx_triangle_limit  # noqa: F401 - re-exported

BUDGET_MODES = ("fit", "form")  # [D433]: fit = grow the cell toward [D012]; form = keep the cell, report only
MAIN_METHODS = ("section-boxes", "kernel-boxes")  # [D440]: section-boxes default, kernel-boxes for strict budgets
DEFAULT_MAIN_METHOD = "section-boxes"  # [D440] (#2115)
SEAT_MODES = ("wall", "none")  # [D441]: section-boxes faces on the main wall / roof plane (wall) or outermost (none)

TARGETS = ("Main", "Ground")
GAP_M = 0.004  # analysis rule 4: 3-6 mm keeps float32 read-back inside the [D098] band 2 mm - 1 cm
GAP_BAND_M = (0.002, 0.01)
GAP_BUILD_M = (0.003, 0.006)  # builder accepts only the analysis target band: a 2 mm or 1 cm gap may read back outside [D098]
GROUND_TOL_M = 0.10  # R11, reg p.36 §13.5
PEDESTRIAN_TOL_M = 0.30  # R12
OKS_TOL_M = 1.0  # R13
MAX_PIECES = 999  # reg p.34 §4.2: index 001..999
_MAX_NAME_CHARS = 254  # R08; standards/VPM_STANDARD.yaml, naming.max_characters
_ADDRESS = re.compile(r"[A-Za-z0-9_]+")

# hexahedron: corners 0-3 bottom (x0y0, x1y0, x1y1, x0y1), 4-7 the same on top
_BOX_TRIS = np.array([
    (0, 2, 1), (0, 3, 2),  # bottom, normal -z
    (4, 5, 6), (4, 6, 7),  # top, normal +z
    (0, 1, 5), (0, 5, 4),  # y0
    (1, 2, 6), (1, 6, 5),  # x1
    (2, 3, 7), (2, 7, 6),  # y1
    (3, 0, 4), (3, 4, 7),  # x0
], dtype=np.int64)


class UcxBuildError(ValueError):
    """The input cannot give a valid UCX (empty, non-finite, too many pieces). Over [D012] budget is reported,
    never raised [D433]."""


@dataclass
class Piece:
    verts: np.ndarray  # (V, 3) world metres; Main: 8 (box), Ground: 2k (prism over a convex k-gon)
    tris: np.ndarray  # (2V - 4, 3)
    label: str = ""
    plan: np.ndarray | None = None  # Ground: convex CCW plan polygon (k, 2)
    plane: tuple | None = None  # Ground: planar top z = a x + b y + c


@dataclass
class UcxResult:
    target: str
    pieces: list[Piece]
    cell_m: float
    gap_m: float
    angle_deg: float = 0.0
    budget: int | None = None  # triangles available to this build = file limit - reserved_triangles
    reserved_triangles: int = 0  # kept UCX of the same file counted against [D012]
    attempts: list[dict] = field(default_factory=list)
    max_vertical_dev_m: float | None = None  # Ground only: exact max |surface z - piece top|
    tol_m: float | None = None  # Ground only: requested vertical tolerance
    boxes_frame: np.ndarray | None = None  # Main only: (K, 2, 3) lo/hi in the facade frame
    footprint_overhang_bound_m: float | None = None  # Ground only: plan bound of a piece top over no surface
    uncovered_strip_m: float | None = None  # Ground only: widest covered strip left without a piece
    method: str | None = None  # Main [D440]: section-boxes | kernel-boxes
    seat_report: dict | None = None  # Main section-boxes [D441]: wall-plane seating counts

    @property
    def within_tol(self) -> bool:
        """Ground: model -> UCX vertical deviation and uncovered strip within `tol_m`.
        Reverse footprint overhang is diagnostic only [D134]; Main is bounded by construction.
        """
        if self.target != "Ground":
            return True
        vals = (self.max_vertical_dev_m, self.uncovered_strip_m)
        return (self.tol_m is not None and math.isfinite(self.tol_m) and self.tol_m > 0
                and all(v is not None and math.isfinite(v) and 0 <= v <= self.tol_m for v in vals))

    @property
    def triangles(self) -> int:
        return sum(len(p.tris) for p in self.pieces)

    @property
    def over_budget_by(self) -> int:
        """Triangles over the [D012] room of this build (0 when within); reported, never refused [D433]."""
        return 0 if self.budget is None else max(0, self.triangles - int(self.budget))


def _reserved(value) -> int:
    """Triangles of UCX already in the file and kept (other targets/addresses): a non-negative int."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 0:
        raise UcxBuildError(f"reserved_triangles must be a non-negative integer, got {value!r}")
    return int(value)


def file_budget_available(model_triangles: int, kept_triangles: int) -> int:
    """[D012] is a whole-file limit: triangles left for new UCX after the kept UCX. May be < 12 or negative:
    the build still runs and reports `over_budget_by`, never refused [D433] (#2050)."""
    return ucx_triangle_limit(int(model_triangles)) - _reserved(kept_triangles)


def check_file_budget(model_triangles: int, ucx_triangles: int) -> dict:
    """All UCX of the file (kept + new) against the [D012] limit, before export: a report with the
    'over D012 budget by N tris, allowed by [D433] when form needs it' line, never a refusal (#2050)."""
    return d012_budget_report(int(model_triangles), _reserved(ucx_triangles))


def ucx_names(address: str, target: str, count: int) -> list[str]:
    """UCX_SM_{Address}_{Main|Ground}_{001..999} (reg p.34 §4.2, R08), contiguous from 001."""
    if target not in TARGETS:
        raise UcxBuildError(f"target must be one of {TARGETS}, got {target!r}")
    if not address or not _ADDRESS.fullmatch(address):
        raise UcxBuildError(f"address must be A-Z a-z 0-9 _ only, got {address!r}")
    if not 1 <= count <= MAX_PIECES:
        raise UcxBuildError(f"piece count {count} outside 1..{MAX_PIECES}")
    prefix = f"UCX_SM_{address}_{target}_"
    name_chars = len(prefix) + 3  # every index in 001..999 has the same width
    if name_chars > _MAX_NAME_CHARS:
        raise UcxBuildError(f"{target} UCX name would have {name_chars} characters; maximum is {_MAX_NAME_CHARS}")
    return [f"{prefix}{k:03d}" for k in range(1, count + 1)]


def select_inputs(names, target: str, object: str | None = None, with_=None) -> tuple[str, list[str], str]:
    """Resolve the build inputs among the scene's non-UCX mesh names, independent of their order.

    Returns (target object, extra objects in the requested order, address). The target object is `object`
    or the single `SM_<Address>_<Target>`; every requested extra must exist exactly once, differ from the
    target object and not be a UCX; anything else raises before a build or a write."""
    if target not in TARGETS:
        raise UcxBuildError(f"target must be one of {TARGETS}, got {target!r}")
    names = list(names)
    if object is not None:
        cand = [n for n in names if n == object]
    else:
        cand = [n for n in names if n.startswith("SM_") and n.endswith("_" + target)]
    if len(cand) != 1:
        raise UcxBuildError(f"need exactly one {target} object{f' named {object!r}' if object else ''}, found {cand}")
    main = cand[0]
    extra = list(with_ or [])
    bad = [n for n in extra if not n or n.upper().startswith("UCX") or n == main]
    missing = [n for n in extra if n not in names]
    if bad or missing or len(set(extra)) != len(extra):
        raise UcxBuildError(f"bad extra objects {extra}: invalid {bad}, missing {missing}")
    sfx = "_" + target
    address = main[3:-len(sfx)] if main.startswith("SM_") and main.endswith(sfx) else main
    return main, extra, address


_UCX_OWNED = re.compile(r"^UCX_(.+)_(\d{3})(\.\d+)?$", re.IGNORECASE)


def ucx_replace_plan(ucx_names, input_names, model_names) -> tuple[list[str], list[str]]:
    """Split the scene's UCX into (replaced, kept): a UCX named `UCX_<object>_NNN` is replaced when <object>
    is one of the build inputs and kept when it is another model object (e.g. the Ground collision during a
    Main rebuild). A UCX that names no model object cannot be attributed to a target and is refused."""
    inputs, model = set(input_names), set(model_names)
    replace, keep, orphan = [], [], []
    for n in ucx_names:
        m = _UCX_OWNED.match(n)
        owner = m.group(1) if m and n[:4] == "UCX_" else None
        (replace if owner in inputs else keep if owner in model else orphan).append(n)
    if orphan:
        raise UcxBuildError(f"UCX not attributable to a model object (UCX_<object>_NNN): {orphan}")
    return replace, keep


def _check_mesh(verts, tris) -> tuple[np.ndarray, np.ndarray]:
    v = np.asarray(verts, dtype=float).reshape(-1, 3)
    t = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    if len(v) == 0 or len(t) == 0:
        raise UcxBuildError("empty mesh")
    if not np.isfinite(v).all():
        raise UcxBuildError("mesh has NaN/inf coordinates")
    if t.min() < 0 or t.max() >= len(v):
        raise UcxBuildError("triangle index out of range")
    area = 0.5 * np.linalg.norm(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]), axis=1)
    if area.sum() <= 1e-9:
        raise UcxBuildError("mesh has zero surface area")
    return v, t


def _positive(name, value):
    if not (isinstance(value, (int, float)) and math.isfinite(value) and value > 0):
        raise UcxBuildError(f"{name} must be a finite positive number, got {value!r}")


def facade_angle(verts, tris) -> float:
    """Dominant facade direction (degrees, -45..45): area-weighted 4-fold circular mean of the plan
    normals of near-vertical faces. 0 when the mesh has no vertical faces."""
    v, t = np.asarray(verts, float), np.asarray(tris, np.int64)
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    a = np.linalg.norm(n, axis=1)
    ok = a > 1e-12
    n, a = n[ok] / a[ok, None], a[ok]
    vert = np.abs(n[:, 2]) < 0.2
    if not vert.any():
        return 0.0
    phi = np.arctan2(n[vert, 1], n[vert, 0])
    w = a[vert] * np.hypot(n[vert, 0], n[vert, 1])
    s, c = (w * np.sin(4 * phi)).sum(), (w * np.cos(4 * phi)).sum()
    if math.hypot(s, c) < 1e-9 * w.sum():
        return 0.0
    return math.degrees(math.atan2(s, c) / 4)


def _rot(angle_deg: float) -> np.ndarray:
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def sample_surface(verts, tris, spacing: float) -> np.ndarray:
    """Deterministic points on every triangle, no two neighbours further apart than `spacing`."""
    v, t = np.asarray(verts, float), np.asarray(tris, np.int64)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    longest = np.max(np.stack([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1),
                               np.linalg.norm(a - c, axis=1)]), axis=0)
    steps = np.maximum(1, np.ceil(longest / spacing)).astype(np.int64)
    out = []
    for k in np.unique(steps):
        sel = steps == k
        ii, jj = np.meshgrid(np.arange(k + 1), np.arange(k + 1), indexing="ij")
        keep = ii + jj <= k
        u, w = ii[keep] / k, jj[keep] / k  # barycentric grid
        pa, pb, pc = a[sel], b[sel], c[sel]
        pts = pa[:, None, :] + (pb - pa)[:, None, :] * u[None, :, None] + (pc - pa)[:, None, :] * w[None, :, None]
        out.append(pts.reshape(-1, 3))
    return np.concatenate(out)


def exterior_cells(surface: np.ndarray) -> np.ndarray:
    """Return the 6-connected exterior of a 3D boolean surface with one empty border layer."""
    if surface.ndim != 3 or surface.dtype != np.bool_ or not surface.size:
        raise ValueError("expected a nonempty 3D boolean surface")
    free = ~surface
    ext = np.zeros_like(surface)
    ext[0, :, :] = ext[-1, :, :] = True
    ext[:, 0, :] = ext[:, -1, :] = True
    ext[:, :, 0] = ext[:, :, -1] = True
    ext &= free
    while True:
        grow = ext.copy()
        grow[1:, :, :] |= ext[:-1, :, :]
        grow[:-1, :, :] |= ext[1:, :, :]
        grow[:, 1:, :] |= ext[:, :-1, :]
        grow[:, :-1, :] |= ext[:, 1:, :]
        grow[:, :, 1:] |= ext[:, :, :-1]
        grow[:, :, :-1] |= ext[:, :, 1:]
        grow &= free
        if np.array_equal(grow, ext):
            return ext
        ext = grow


def greedy_boxes(solid: np.ndarray, order=(2, 0, 1)) -> list[tuple[tuple[int, int, int], tuple[int, int, int]]]:
    """Cover the True cells exactly with disjoint boxes [lo, hi) in grid indices. `order` = axes extended
    first, second, third."""
    perm = (order[2], order[1], order[0])  # transposed axes: last one is extended first
    rem = np.transpose(solid, perm).copy()
    n0, n1, n2 = rem.shape
    boxes = []
    for a, b, c in np.argwhere(rem):
        if not rem[a, b, c]:
            continue
        c1 = c + 1
        while c1 < n2 and rem[a, b, c1]:
            c1 += 1
        b1 = b + 1
        while b1 < n1 and rem[a, b1, c:c1].all():
            b1 += 1
        a1 = a + 1
        while a1 < n0 and rem[a1, b:b1, c:c1].all():
            a1 += 1
        rem[a:a1, b:b1, c:c1] = False
        lo_t, hi_t = (a, b, c), (a1, b1, c1)
        lo, hi = [0, 0, 0], [0, 0, 0]
        for k, ax in enumerate(perm):
            lo[ax], hi[ax] = int(lo_t[k]), int(hi_t[k])
        boxes.append((tuple(lo), tuple(hi)))
    return boxes


def _main_boxes(v_frame: np.ndarray, t: np.ndarray, cell: float):
    pts = sample_surface(v_frame, t, cell / 2)
    origin = pts.min(axis=0) - cell
    dims = np.ceil((pts.max(axis=0) - origin) / cell).astype(np.int64) + 2
    if int(np.prod(dims)) > 60_000_000:
        raise UcxBuildError(f"voxel grid {dims.tolist()} too large for cell {cell} m")
    idx = np.clip(np.floor((pts - origin) / cell).astype(np.int64), 0, dims - 1)
    surface = np.zeros(tuple(dims), dtype=bool)
    surface[idx[:, 0], idx[:, 1], idx[:, 2]] = True
    solid = ~exterior_cells(surface)
    best = None
    for order in ((2, 0, 1), (0, 1, 2), (1, 0, 2)):
        b = greedy_boxes(solid, order)
        if best is None or len(b) < len(best):
            best = b
    return origin, best, pts


MIN_THICK_M = 0.05  # R04: a retracted piece never gets thinner than the thin-element limit


def _retract(lohi: np.ndarray, pts: np.ndarray, eps: float = 1e-9) -> np.ndarray:
    """Pull every face that touches no other box back to the outermost surface sample inside the box.
    Only removes volume without surface samples, so Main -> UCX coverage is unchanged; faces in contact
    stay, so neighbour gaps are unchanged; boxes only shrink, so no new overlap can appear."""
    out = lohi.copy()
    lo, hi = lohi[:, 0, :], lohi[:, 1, :]
    k = len(lohi)
    contact = np.zeros((k, 3, 2), dtype=bool)
    for a in range(3):
        o1, o2 = [x for x in range(3) if x != a]
        ov = ((np.minimum(hi[:, None, o1], hi[None, :, o1]) - np.maximum(lo[:, None, o1], lo[None, :, o1]) > eps)
              & (np.minimum(hi[:, None, o2], hi[None, :, o2]) - np.maximum(lo[:, None, o2], lo[None, :, o2]) > eps))
        contact[:, a, 0] = (ov & (np.abs(lo[:, None, a] - hi[None, :, a]) <= eps)).any(axis=1)
        contact[:, a, 1] = (ov & (np.abs(hi[:, None, a] - lo[None, :, a]) <= eps)).any(axis=1)
    for i in range(k):
        if contact[i].all():
            continue
        m = ((pts >= lo[i] - eps) & (pts <= hi[i] + eps)).all(axis=1)
        if not m.any():
            continue
        pmin, pmax = pts[m].min(axis=0), pts[m].max(axis=0)
        for a in range(3):
            if not contact[i, a, 0]:
                out[i, 0, a] = min(max(lo[i, a], pmin[a]), out[i, 1, a] - MIN_THICK_M)
            if not contact[i, a, 1]:
                out[i, 1, a] = max(min(hi[i, a], pmax[a]), out[i, 0, a] + MIN_THICK_M)
            out[i, 0, a] = max(out[i, 0, a], lo[i, a])
            out[i, 1, a] = min(out[i, 1, a], hi[i, a])
    return out


def build_main(verts, tris, *, cell: float = 0.25, gap: float = GAP_M, model_triangles: int | None = None,
               angle_deg: float | None = None, grow: float = 1.25, max_attempts: int = 12,
               retract: bool = True, reserved_triangles: int = 0, budget_mode: str = "fit") -> UcxResult:
    """UCX for the Main (OKS) target. `model_triangles` = n of [D012] (all non-UCX triangles of the FBX;
    default: this mesh); `reserved_triangles` = kept UCX of the file, subtracted from the budget.
    `budget_mode` [D433]: "fit" grows the cell toward the budget and, when no attempt fits, keeps the coarsest
    one over budget (reported in `over_budget_by`); "form" keeps `cell`. Only the 999-piece cap refuses."""
    if budget_mode not in BUDGET_MODES:
        raise UcxBuildError(f"budget_mode must be one of {BUDGET_MODES}, got {budget_mode!r}")
    v, t = _check_mesh(verts, tris)
    _positive("cell", cell)
    _positive("gap", gap)
    if not GAP_BUILD_M[0] <= gap <= GAP_BUILD_M[1]:
        raise UcxBuildError(f"gap {gap} m outside the build band 3-6 mm (inside [D098] 2 mm - 1 cm)")
    if gap >= cell / 2:
        raise UcxBuildError("gap must be smaller than half a cell")
    reserved = _reserved(reserved_triangles)
    budget = file_budget_available(len(t) if model_triangles is None else int(model_triangles), reserved)
    angle = facade_angle(v, t) if angle_deg is None else float(angle_deg)
    r = _rot(-angle)  # world -> facade frame
    vf = v @ r.T
    attempts = []
    last = []

    def run(c):
        origin, boxes, pts = _main_boxes(vf, t, c)
        attempts.append({"cell_m": round(c, 4), "pieces": len(boxes), "triangles": 12 * len(boxes)})
        last[:] = [(c, (origin, boxes, pts))] if len(boxes) <= MAX_PIECES else []
        return (origin, boxes, pts) if 12 * len(boxes) <= budget and len(boxes) <= MAX_PIECES else None

    c, bad = float(cell), None
    if budget_mode == "form":  # [D433]: the cell is the form; the budget is only reported
        run(c)
        if not last:
            raise UcxBuildError(f"cell {c} m gives more than {MAX_PIECES} pieces: {attempts}")
        got = last[0][1]
    else:
        for _ in range(max_attempts):
            got = run(c)
            if got:
                break
            bad, c = c, c * grow
        else:
            if not last:
                raise UcxBuildError(f"no cell within {max_attempts} attempts gives <= {MAX_PIECES} pieces: "
                                    f"{attempts}")
            (c, got), bad = last[0], None  # over budget, reported [D433]
    if bad is not None:  # bisect between the last failing and the first fitting cell (finer = closer)
        good = c
        for _ in range(3):
            mid = (bad + good) / 2
            trial = run(mid)
            if trial:
                good, got = mid, trial
            else:
                bad = mid
        c = good
    origin, boxes, pts = got
    raw = np.array([[origin + np.array(lo) * c, origin + np.array(hi) * c] for lo, hi in boxes])
    lohi = _retract(raw, pts) if retract else raw
    lohi = lohi + np.array([gap / 2, -gap / 2])[None, :, None]
    back = _rot(angle)
    pieces = []
    for lo, hi in lohi:
        corners = np.array([(lo[0], lo[1], lo[2]), (hi[0], lo[1], lo[2]), (hi[0], hi[1], lo[2]), (lo[0], hi[1], lo[2]),
                            (lo[0], lo[1], hi[2]), (hi[0], lo[1], hi[2]), (hi[0], hi[1], hi[2]), (lo[0], hi[1], hi[2])])
        pieces.append(Piece(corners @ back.T, _BOX_TRIS.copy()))
    return UcxResult("Main", pieces, c, gap, angle, budget, reserved, attempts, boxes_frame=lohi)


def main_tolerance_report(points, deviation, *, facade_ground_z_m=None, ucx_bottom_z_m=None) -> dict:
    """Score sampled R12/R13 [D134]. Grade is a world-Z scalar or one local facade elevation per sample.

    Ground takes precedence over the UCX bottom for exclusions [D444]. The bottom alone can
    exclude buried points, but cannot establish pedestrian reach [D445]. V016 remains manual.
    """
    invalid = {"within": None, "line": "R12/R13 not measured (invalid model points or distances)"}
    try:
        p, d = np.asarray(points, float), np.asarray(deviation, float)
    except (TypeError, ValueError, OverflowError):
        return invalid
    if (p.ndim != 2 or p.shape[1:] != (3,) or d.shape != (len(p),) or not len(p)
            or not np.isfinite(p).all() or not np.isfinite(d).all() or (d < 0).any()):
        return invalid

    has_grade = facade_ground_z_m is not None
    datum = facade_ground_z_m if has_grade else ucx_bottom_z_m
    if datum is None:
        return {"within": None, "line": "R12/R13 not measured (no facade ground or UCX bottom evidence)"}
    source = "facade ground" if has_grade else "UCX bottom"
    bad_datum = {"within": None, "line": f"R12/R13 not measured (invalid {source} elevations)"}
    try:
        grade = np.asarray(datum, float)
    except (TypeError, ValueError, OverflowError):
        return bad_datum
    if (grade.shape != () and (not has_grade or grade.shape != d.shape)) or not np.isfinite(grade).all():
        return bad_datum
    with np.errstate(over="ignore"):
        height = p[:, 2] - grade
    if not np.isfinite(height).all():
        return bad_datum
    keep = height >= 0
    d = d[keep]
    out = {"points": len(d), "excluded_below_grade": int((~keep).sum()), "exclusion_datum": source}
    if not len(d):
        return {**out, "within": None, "line": f"R12/R13 not measured (all samples below {source})"}
    if not has_grade:
        # A distance beyond even the looser limit fails without knowing its height zone.
        definite_over = int((d > OKS_TOL_M + 1e-9).sum())
        return {**out, "within": False if definite_over else None, "definitely_over": definite_over,
                "line": "R12/R13 zones not measured (no facade ground elevation); "
                        f"{definite_over} points above the R13 distance limit"}
    ped = height[keep] < 6.0  # Retain the existing height proxy, now referenced to the local grade [D445].
    lim = np.where(ped, PEDESTRIAN_TOL_M, OKS_TOL_M)
    over = d > lim + 1e-9
    out.update({"over": int(over.sum()), "within": not bool(over.any()),
           "pedestrian_max_m": round(float(d[ped].max()), 4) if ped.any() else None,
           "other_max_m": round(float(d[~ped].max()), 4) if (~ped).any() else None,
           "rule": "R12 0.3 m (< 6 m above facade ground [D445]) / R13 1 m, one-sided [D134]"})
    out["line"] = (f"model -> UCX within R12/R13 ({out['points']} points)" if out["within"]
                   else f"{out['over']} of {out['points']} model points over R12/R13")
    return out


def main_deviation(points, result: UcxResult) -> np.ndarray:
    """Exact distance from each world point to the union of the Main boxes (0 inside)."""
    if result.target != "Main" or result.boxes_frame is None:
        raise UcxBuildError("main_deviation needs a Main result")
    p = np.asarray(points, float) @ _rot(-result.angle_deg).T
    lo, hi = result.boxes_frame[:, 0, :], result.boxes_frame[:, 1, :]
    out = np.full(len(p), np.inf)
    for s in range(0, len(p), 2000):
        q = p[s:s + 2000, None, :]
        d = np.maximum(np.maximum(lo[None] - q, 0.0), q - hi[None])
        out[s:s + 2000] = np.sqrt((d ** 2).sum(axis=2)).min(axis=1)
    return out


def _point_tri_dist(p: np.ndarray, a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Exact distance of each point p (N,3) to each triangle (a, b, c each (T,3)): (N, T)."""
    n = np.cross(b - a, c - a)
    nn = (n ** 2).sum(axis=1)
    ok = nn > 1e-24
    nu = n / np.sqrt(np.where(ok, nn, 1.0))[:, None]
    d = np.einsum("ntk,tk->nt", p[:, None, :] - a[None], nu)
    q = p[:, None, :] - d[..., None] * nu[None]
    inside = ok[None]
    for x, y in ((a, b), (b, c), (c, a)):
        inside = inside & (np.einsum("ntk,tk->nt", np.cross((y - x)[None], q - x[None]), n) >= -1e-15)
    best = np.where(inside, np.abs(d), np.inf)
    for x, y in ((a, b), (b, c), (c, a)):
        e = y - x
        ee = np.maximum((e ** 2).sum(axis=1), 1e-30)
        t = np.clip(np.einsum("ntk,tk->nt", p[:, None, :] - x[None], e) / ee, 0.0, 1.0)
        r = p[:, None, :] - (x[None] + t[..., None] * e[None])
        best = np.minimum(best, np.sqrt((r ** 2).sum(axis=2)))
    return best


def hull_deviation(points, hulls) -> np.ndarray:
    """Exact distance from each world point to the union of convex hulls [(verts, tris)] (0 inside) [D134] (#1540).

    The model -> UCX side of R11-R13 for any closed convex pieces (e.g. after a pair clip). An empty hull list,
    an empty or non-finite hull is a UcxBuildError, never a distance."""
    p = np.asarray(points, float).reshape(-1, 3)
    if not len(hulls):
        raise UcxBuildError("no UCX hulls: model -> UCX distance cannot be measured")
    if not np.isfinite(p).all():
        raise UcxBuildError("non-finite model points")
    out = np.full(len(p), np.inf)
    geo = []
    for verts, tris in hulls:
        v, t = _check_mesh(verts, tris)
        a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
        n = np.cross(b - a, c - a)
        keep = (n ** 2).sum(axis=1) > 1e-24
        n = n[keep] / np.linalg.norm(n[keep], axis=1)[:, None]
        off = (n * a[keep]).sum(axis=1)
        flip = (n @ v.mean(axis=0) - off) > 0  # orient every plane away from the centroid
        n[flip], off[flip] = -n[flip], -off[flip]
        geo.append((a, b, c, n, off))
    for s in range(0, len(p), 2000):
        q = p[s:s + 2000]
        # plane lower bound per hull (exact 0 inside); exact distances only where a hull can still be nearer
        lb = np.stack([np.maximum((q @ n.T - off[None]).max(axis=1), 0.0) for _, _, _, n, off in geo], axis=1)
        best = np.where(lb.min(axis=1) <= 1e-12, 0.0, np.inf)
        near = lb.argmin(axis=1)
        for h in np.unique(near[best > 0]):  # an upper bound first: the hull with the lowest bound per point
            sel = (best > 0) & (near == h)
            a, b, c = geo[h][:3]
            best[sel] = _point_tri_dist(q[sel], a, b, c).min(axis=1)
        for h in range(len(geo)):
            todo = (best > 0) & (lb[:, h] < best)
            if todo.any():
                a, b, c = geo[h][:3]
                best[todo] = np.minimum(best[todo], _point_tri_dist(q[todo], a, b, c).min(axis=1))
        out[s:s + 2000] = best
    return out


class HeightField:
    """Highest surface z above plan points (NaN where no triangle covers the point)."""

    def __init__(self, verts, tris, bucket: float | None = None):
        v, t = _check_mesh(verts, tris)
        self.v, self.t = v, t
        a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
        self._a, self._e1, self._e2 = a, b - a, c - a
        det = self._e1[:, 0] * self._e2[:, 1] - self._e1[:, 1] * self._e2[:, 0]
        self._ok = np.abs(det) > 1e-12  # vertical triangles have no plan area
        self._det = np.where(self._ok, det, 1.0)
        lo = np.minimum(np.minimum(a, b), c)[:, :2]
        hi = np.maximum(np.maximum(a, b), c)[:, :2]
        self.lo, self.hi = v[:, :2].min(axis=0), v[:, :2].max(axis=0)
        span = max(float((self.hi - self.lo).max()), 1e-6)
        self.bucket = bucket or max(span / max(1.0, math.sqrt(len(t) / 4)), 1e-3)
        self._grid: dict[tuple[int, int], list[int]] = {}
        i0 = np.floor((lo - self.lo) / self.bucket).astype(int)
        i1 = np.floor((hi - self.lo) / self.bucket).astype(int)
        for k in np.flatnonzero(self._ok):
            for gx in range(i0[k, 0], i1[k, 0] + 1):
                for gy in range(i0[k, 1], i1[k, 1] + 1):
                    self._grid.setdefault((gx, gy), []).append(k)
        self._boundary()

    def _boundary(self):
        """Plan boundary of the covered region: an edge (vertices welded in plan, so a vertical cliff joins
        its top and bottom) is interior only when non-vertical triangles lie on both of its sides; every
        other edge is boundary. The covered region's boundary lies on these segments, so a rectangle that no
        boundary segment enters is either fully covered or fully uncovered (it is connected)."""
        v, t = self.v, self.t[self._ok]
        _, first, pid = np.unique(np.round(v[:, :2] / 1e-6).astype(np.int64), axis=0, return_index=True,
                                  return_inverse=True)
        pid = pid.reshape(-1)
        rows = []
        for i, j, k in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
            a, b, c = v[t[:, i], :2], v[t[:, j], :2], v[t[:, k], :2]
            side = np.sign((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
            pa, pb = pid[t[:, i]], pid[t[:, j]]
            side = np.where(pa < pb, side, -side).astype(np.int64)
            rows.append(np.stack([np.minimum(pa, pb), np.maximum(pa, pb), side], axis=1))
        e = np.concatenate(rows) if rows else np.zeros((0, 3), np.int64)
        e = e[e[:, 0] != e[:, 1]]
        seg = np.zeros((0, 2, 2))
        if len(e):
            key, inv = np.unique(e[:, :2], axis=0, return_inverse=True)
            inv = inv.reshape(-1)
            pos = np.bincount(inv, weights=(e[:, 2] > 0), minlength=len(key)) > 0
            neg = np.bincount(inv, weights=(e[:, 2] < 0), minlength=len(key)) > 0
            bk = key[~(pos & neg)]
            pxy = v[first, :2]
            seg = np.stack([pxy[bk[:, 0]], pxy[bk[:, 1]]], axis=1)
        self.bseg = seg

    def _cands(self, grid, rect):
        x0, y0, x1, y1 = rect
        i0 = np.floor((np.array([x0, y0]) - self.lo) / self.bucket).astype(int)
        i1 = np.floor((np.array([x1, y1]) - self.lo) / self.bucket).astype(int)
        cand = set()
        for gx in range(i0[0], i1[0] + 1):
            for gy in range(i0[1], i1[1] + 1):
                cand.update(grid.get((gx, gy), ()))
        return np.fromiter(sorted(cand), int, len(cand))

    def crossings(self, segments) -> np.ndarray:
        """Plan points where mesh edges cross the given segments ((K, 2, 2) xy); with the surface vertices
        and the segment ends they are every vertex of the common refinement of the surface and a cell top,
        so the maximum of |surface - top| over a cell is attained among them (both are piecewise linear)."""
        seg = np.asarray(segments, float).reshape(-1, 2, 2)
        lo, hi = seg.reshape(-1, 2).min(axis=0), seg.reshape(-1, 2).max(axis=0)
        i0 = np.floor((lo - self.lo) / self.bucket).astype(int)
        i1 = np.floor((hi - self.lo) / self.bucket).astype(int)
        cand = set()
        for gx in range(i0[0], i1[0] + 1):
            for gy in range(i0[1], i1[1] + 1):
                cand.update(self._grid.get((gx, gy), ()))
        if not cand:
            return np.zeros((0, 2))
        tt = self.t[np.fromiter(cand, int)]
        e = np.concatenate([tt[:, [0, 1]], tt[:, [1, 2]], tt[:, [2, 0]]])
        e = np.unique(np.sort(e, axis=1), axis=0)
        p, r = self.v[e[:, 0], :2], self.v[e[:, 1], :2] - self.v[e[:, 0], :2]
        out = []
        for a, b in seg:
            s_ = b - a
            den = r[:, 0] * s_[1] - r[:, 1] * s_[0]
            ok = np.abs(den) > 1e-12
            d = a - p
            tq = np.where(ok, (d[:, 0] * s_[1] - d[:, 1] * s_[0]) / np.where(ok, den, 1), -1)
            uq = np.where(ok, (d[:, 0] * r[:, 1] - d[:, 1] * r[:, 0]) / np.where(ok, den, 1), -1)
            m = ok & (tq >= 0) & (tq <= 1) & (uq >= 0) & (uq <= 1)
            out.append(p[m] + r[m] * tq[m, None])
        return np.concatenate(out) if out else np.zeros((0, 2))

    def kinks(self, lo, hi) -> np.ndarray:
        """Plan points inside the box [lo, hi] where the upper envelope of a layered (overlapping, unwelded)
        surface can bend between mesh vertices: crossings of two triangle edges in plan and points where
        an edge pierces another triangle's plane inside that triangle. With the vertices and the boundary
        crossings they are the vertices of the envelope's arrangement, so the max of |envelope - plane| over
        a leaf is attained among them. Pairs sharing a vertex (one welded layer) bend nowhere new.
        Compact pairs already rejected by the existing masks before computing their coordinates;
        every predicate, arithmetic expression and surviving pair's order stays unchanged.
        """
        k = self._cands(self._grid, (lo[0], lo[1], hi[0], hi[1]))
        if len(k) < 2:
            return np.zeros((0, 2))
        tt = self.t[k]
        e = np.unique(np.sort(np.concatenate([tt[:, [0, 1]], tt[:, [1, 2]], tt[:, [2, 0]]]), axis=1), axis=0)
        p0, p1 = self.v[e[:, 0]], self.v[e[:, 1]]
        out = []
        r = p1[:, :2] - p0[:, :2]
        for s0 in range(0, len(e), 256):  # edge x edge crossings
            a, ra, ea = p0[s0:s0 + 256, None, :2], r[s0:s0 + 256, None], e[s0:s0 + 256, None]
            den = ra[..., 0] * r[None, :, 1] - ra[..., 1] * r[None, :, 0]
            ok = (np.abs(den) > 1e-12) & (ea[..., 0] != e[None, :, 0]) & (ea[..., 0] != e[None, :, 1]) \
                & (ea[..., 1] != e[None, :, 0]) & (ea[..., 1] != e[None, :, 1])
            i, j = np.nonzero(ok)
            d = p0[j, :2] - a[i, 0]
            dd = den[i, j]
            tq = (d[:, 0] * r[j, 1] - d[:, 1] * r[j, 0]) / dd
            uq = (d[:, 0] * ra[i, 0, 1] - d[:, 1] * ra[i, 0, 0]) / dd
            m = (tq > 0) & (tq < 1) & (uq > 0) & (uq < 1)
            out.append(a[i[m], 0] + ra[i[m], 0] * tq[m, None])
        a0, e1, e2, det, okt = self._a[k], self._e1[k], self._e2[k], self._det[k], self._ok[k]
        nrm = np.cross(e1, e2)
        for s0 in range(0, len(e), 256):  # edge x foreign triangle plane
            q0, q1, ee = p0[s0:s0 + 256, None], p1[s0:s0 + 256, None], e[s0:s0 + 256, None]
            f0 = ((q0 - a0[None]) * nrm[None]).sum(-1)
            f1 = ((q1 - a0[None]) * nrm[None]).sum(-1)
            den = f0 - f1
            ok = okt[None] & (np.abs(nrm[None, :, 2]) > 1e-12) & (np.abs(den) > 1e-15)
            s = np.where(ok, f0 / np.where(ok, den, 1.0), -1.0)
            i, j = np.nonzero(ok & (s > 0) & (s < 1))
            if not len(i):
                continue
            pt = q0[i, 0, :2] + s[i, j, None] * (q1[i, 0, :2] - q0[i, 0, :2])
            d = pt - a0[j, :2]
            u = (d[:, 0] * e2[j, 1] - d[:, 1] * e2[j, 0]) / det[j]
            w = (e1[j, 0] * d[:, 1] - e1[j, 1] * d[:, 0]) / det[j]
            shared = (tt[j] == ee[i, 0, 0:1]).any(-1) | (tt[j] == ee[i, 0, 1:2]).any(-1)
            m = ~shared & (u > 0) & (w > 0) & (u + w < 1)
            out.append(pt[m])
        pts = np.concatenate(out) if out else np.zeros((0, 2))
        return pts[((pts >= np.asarray(lo)) & (pts <= np.asarray(hi))).all(axis=1)]

    def layer_crossings(self, segments) -> np.ndarray:
        """Plan points on the given segments where two triangles covering the point have equal height: the
        envelope of crossing layers bends there, also between mesh edges (completes `kinks` on a leaf
        boundary)."""
        out = []
        for a, b in np.asarray(segments, float).reshape(-1, 2, 2):
            k = self._cands(self._grid, (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
            k = k[self._ok[k]]
            if len(k) < 2:
                continue
            d0, d1 = a - self._a[k, :2], b - self._a[k, :2]
            e1, e2, det = self._e1[k], self._e2[k], self._det[k]

            def bary(d):
                return ((d[:, 0] * e2[:, 1] - d[:, 1] * e2[:, 0]) / det, (e1[:, 0] * d[:, 1] - e1[:, 1] * d[:, 0]) / det)

            (u0, w0), (u1, w1) = bary(d0), bary(d1)
            z0 = self._a[k, 2] + u0 * e1[:, 2] + w0 * e2[:, 2]
            z1 = self._a[k, 2] + u1 * e1[:, 2] + w1 * e2[:, 2]
            dz = z1 - z0
            den = dz[None, :] - dz[:, None]
            ok = np.abs(den) > 1e-12
            s = np.where(ok, (z0[:, None] - z0[None, :]) / np.where(ok, den, 1.0), -1.0)
            i, j = np.nonzero(ok & (s > 0) & (s < 1))
            if not len(i):
                continue
            ss = s[i, j]
            ui, wi = u0[i] + ss * (u1[i] - u0[i]), w0[i] + ss * (w1[i] - w0[i])
            uj, wj = u0[j] + ss * (u1[j] - u0[j]), w0[j] + ss * (w1[j] - w0[j])
            e = -1e-9
            m = (ui >= e) & (wi >= e) & (ui + wi <= 1 - e) & (uj >= e) & (wj >= e) & (uj + wj <= 1 - e)
            out.append(a[None] + ss[m, None] * (b - a)[None])
        return np.concatenate(out) if out else np.zeros((0, 2))

    def z(self, xy) -> np.ndarray:
        q = np.asarray(xy, float).reshape(-1, 2)
        out = np.full(len(q), np.nan)
        cell = np.floor((q - self.lo) / self.bucket).astype(int)
        keys = {}
        for i, key in enumerate(map(tuple, cell)):
            keys.setdefault(key, []).append(i)
        eps = 1e-9
        for key, rows in keys.items():
            cand = self._grid.get(key)
            if not cand:
                continue
            cand = np.asarray(cand)
            rows = np.asarray(rows)
            d = q[rows, None, :] - self._a[None, cand, :2]
            e1, e2, det = self._e1[cand], self._e2[cand], self._det[cand]
            u = (d[..., 0] * e2[None, :, 1] - d[..., 1] * e2[None, :, 0]) / det[None]
            w = (e1[None, :, 0] * d[..., 1] - e1[None, :, 1] * d[..., 0]) / det[None]
            inside = (u >= -eps) & (w >= -eps) & (u + w <= 1 + eps)
            zz = self._a[None, cand, 2] + u * e1[None, :, 2] + w * e2[None, :, 2]
            zz = np.where(inside, zz, -np.inf)
            best = zz.max(axis=1)
            out[rows] = np.where(np.isfinite(best), best, np.nan)
        return out


def _split_at_junctions(seg: np.ndarray, bucket: float, eps: float = 1e-7) -> np.ndarray:
    """Plan segments (K, 2, 2) cut at every point where another segment ends on them (T-junction,
    collinear partial overlap) or crosses them. Between two consecutive cuts no other boundary segment
    touches a piece, so the coverage just beside it is the same along the whole piece."""
    if not len(seg):
        return seg
    lo = seg.reshape(-1, 2).min(axis=0)
    idx = _SegIndex(seg, lo, bucket)
    out = []
    for k, (a, b) in enumerate(seg):
        d = b - a
        l2 = float(d @ d)
        if l2 <= 1e-18:
            continue
        ids = idx.ids(np.minimum(a, b) - eps, np.maximum(a, b) + eps)
        ids = ids[ids != k]
        cuts = [0.0, 1.0]
        if len(ids):
            c = seg[ids]
            ln = math.sqrt(l2)
            for e in (c[:, 0], c[:, 1]):  # other segments' ends lying on this one
                r = e - a
                off = np.abs(d[0] * r[:, 1] - d[1] * r[:, 0]) / ln
                tq = (r @ d) / l2
                cuts += tq[(off <= eps) & (tq > 0) & (tq < 1)].tolist()
            r = c[:, 1] - c[:, 0]  # proper crossings
            den = d[0] * r[:, 1] - d[1] * r[:, 0]
            ok = np.abs(den) > 1e-12
            q = c[:, 0] - a
            den = np.where(ok, den, 1.0)
            tq = (q[:, 0] * r[:, 1] - q[:, 1] * r[:, 0]) / den
            uq = (q[:, 0] * d[1] - q[:, 1] * d[0]) / den
            cuts += tq[ok & (tq > 0) & (tq < 1) & (uq >= 0) & (uq <= 1)].tolist()
        cuts = np.unique(np.round(np.asarray(cuts), 12))
        cuts = cuts[np.concatenate([[True], np.diff(cuts) * math.sqrt(l2) > eps])]
        cuts[-1] = 1.0
        pts = a[None] + cuts[:, None] * d[None]
        out.append(np.stack([pts[:-1], pts[1:]], axis=1))
    return np.concatenate(out) if out else np.zeros((0, 2, 2))


def _outline(hf: HeightField, probe: float = 0.001) -> tuple[np.ndarray, np.ndarray]:
    """Plan outline of the covered region: the mesh boundary segments (HeightField.bseg) with coverage on
    exactly one side. A layered (method C) Ground has overlapping, unwelded surfacing layers whose own
    edges lie inside the covered region; they bound no void (#326) and are returned separately as
    (outline, internal layer edges): the upper surface may step there. A boundary edge may be exposed only
    in part (a void ends on it at a T-junction, #326 review round 2), so every edge is first cut where
    other boundary segments end on or cross it, and each piece is classified at its midpoint, `probe`
    metres (capped at a quarter of the piece) to either side."""
    s = _split_at_junctions(hf.bseg, hf.bucket)
    if not len(s):
        return s, s
    d = s[:, 1] - s[:, 0]
    ln = np.linalg.norm(d, axis=1)
    nrm = np.stack([-d[:, 1], d[:, 0]], axis=1) / np.maximum(ln, 1e-12)[:, None]
    h = np.minimum(probe, 0.25 * ln)[:, None]
    m = s[:, 0] + 0.5 * d
    keep = np.isfinite(hf.z(m + h * nrm)) != np.isfinite(hf.z(m - h * nrm))
    return s[keep & (ln > 1e-9)], s[~keep & (ln > 1e-9)]


def _breaklines(hf: HeightField, rise: float, max_nz: float = 0.9) -> np.ndarray:
    """Plan traces of steep faces (kerbs, steps, embankments steeper than ~26 deg): every plan edge of a
    triangle with |n_z| < `max_nz` that rises more than `rise`. A Ground leaf whose planar top misses the
    surface is split along them, so creases and steps fall on piece borders instead of forcing tiny cells."""
    v, t = hf.v, hf.t
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    a = np.linalg.norm(n, axis=1)
    zs = v[t][:, :, 2]
    steep = (a > 1e-12) & (np.abs(n[:, 2]) < max_nz * np.maximum(a, 1e-12)) & (zs.max(1) - zs.min(1) > rise)
    tt = t[steep]
    e = np.unique(np.sort(np.concatenate([tt[:, [0, 1]], tt[:, [1, 2]], tt[:, [2, 0]]]), axis=1), axis=0)
    seg = np.stack([v[e[:, 0], :2], v[e[:, 1], :2]], axis=1) if len(e) else np.zeros((0, 2, 2))
    return seg[np.linalg.norm(seg[:, 1] - seg[:, 0], axis=1) > 1e-6]


class _SegIndex:
    """Bucket index of plan segments (K, 2, 2) for bbox queries."""

    def __init__(self, seg, lo, bucket):
        self.seg, self.lo, self.b = seg, lo, bucket
        self.grid: dict[tuple[int, int], list[int]] = {}
        if len(seg):
            i0 = np.floor((seg.min(axis=1) - lo) / bucket).astype(int)
            i1 = np.floor((seg.max(axis=1) - lo) / bucket).astype(int)
            for k in range(len(seg)):
                for gx in range(i0[k, 0], i1[k, 0] + 1):
                    for gy in range(i0[k, 1], i1[k, 1] + 1):
                        self.grid.setdefault((gx, gy), []).append(k)

    def query(self, lo, hi) -> np.ndarray:
        return self.seg[self.ids(lo, hi)]

    def ids(self, lo, hi) -> np.ndarray:
        i0 = np.floor((lo - self.lo) / self.b).astype(int)
        i1 = np.floor((hi - self.lo) / self.b).astype(int)
        cand = set()
        for gx in range(i0[0], i1[0] + 1):
            for gy in range(i0[1], i1[1] + 1):
                cand.update(self.grid.get((gx, gy), ()))
        return np.fromiter(sorted(cand), int, len(cand))


def _poly_area(p) -> float:
    if len(p) < 3:
        return 0.0
    return 0.5 * float(np.dot(p[:, 0], np.roll(p[:, 1], -1)) - np.dot(p[:, 1], np.roll(p[:, 0], -1)))


def _clip(p, n, c) -> np.ndarray:
    """Convex polygon `p` (CCW) cut to the half-plane n . x >= c."""
    out = []
    k = len(p)
    s = p @ n - c
    for i in range(k):
        j = (i + 1) % k
        if s[i] >= 0:
            out.append(p[i])
        if (s[i] >= 0) != (s[j] >= 0):
            f = s[i] / (s[i] - s[j])
            out.append(p[i] + f * (p[j] - p[i]))
    q = np.array(out, float).reshape(-1, 2)
    if len(q):  # drop repeated points (a cut through a vertex)
        keep = np.linalg.norm(q - np.roll(q, -1, axis=0), axis=1) > 1e-10
        q = q[keep]
    return q


def _half_planes(p):
    """Inward unit normals and offsets of a CCW convex polygon: inside <=> n . x >= c for every edge."""
    e = np.roll(p, -1, axis=0) - p
    ln = np.maximum(np.linalg.norm(e, axis=1), 1e-15)
    n = np.stack([-e[:, 1], e[:, 0]], axis=1) / ln[:, None]
    return n, np.einsum("ij,ij->i", n, p)


def _inset(p, d) -> np.ndarray:
    """Convex polygon shrunk by `d` on every edge (empty when nothing is left)."""
    n, c = _half_planes(p)
    q = p
    for k in range(len(p)):
        q = _clip(q, n[k], c[k] + d)
        if len(q) < 3:
            return np.zeros((0, 2))
    return q if _poly_area(q) > 1e-12 else np.zeros((0, 2))


def _min_width(p) -> float:
    """Minimum width of a convex polygon (smallest extent over its edge normals)."""
    n, _ = _half_planes(p)
    proj = p @ n.T
    return float((proj.max(axis=0) - proj.min(axis=0)).min())


def _segs_inside(seg, p, eps=1e-6) -> np.ndarray:
    """Parts of plan segments strictly inside convex polygon `p` (Cyrus-Beck, `eps` inset): a segment
    lying on the polygon boundary is not inside."""
    if not len(seg):
        return seg
    n, c = _half_planes(p)
    p0, d = seg[:, 0], seg[:, 1] - seg[:, 0]
    num = p0 @ n.T - (c + eps)[None]  # (S, E)
    den = d @ n.T
    t0, t1 = np.zeros(len(seg)), np.ones(len(seg))
    out = ((np.abs(den) < 1e-15) & (num < 0)).any(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = -num / den
    t0 = np.maximum(t0, np.where(den > 1e-15, r, -np.inf).max(axis=1))
    t1 = np.minimum(t1, np.where(den < -1e-15, r, np.inf).min(axis=1))
    ok = ~out & (t1 - t0 > 1e-9)
    return np.stack([p0[ok] + t0[ok, None] * d[ok], p0[ok] + t1[ok, None] * d[ok]], axis=1)


def _inside(p, xy, eps=0.0) -> np.ndarray:
    n, c = _half_planes(p)
    return (xy @ n.T >= c[None] - eps).all(axis=1)


def _simplify(q, h: float = 0.002) -> np.ndarray:
    """Drop vertices of convex CCW `q` that stand less than `h` above the chord of their neighbours (or
    close a shorter edge): the polygon only shrinks (stays inside the leaf), and its float32 read-back
    stays convex (#326: near-collinear BSP vertices read back as non-convex hulls)."""
    q = np.asarray(q, float)
    while len(q) > 3:
        a, b, c = np.roll(q, 1, axis=0), q, np.roll(q, -1, axis=0)
        ch = c - a
        ln = np.maximum(np.linalg.norm(ch, axis=1), 1e-15)
        ht = np.abs(ch[:, 0] * (b - a)[:, 1] - ch[:, 1] * (b - a)[:, 0]) / ln
        k = int(np.argmin(ht))
        if ht[k] >= h:
            break
        q = np.delete(q, k, axis=0)
    return q


_NUDGE = 1e-5 * np.stack([np.cos(np.arange(6) * np.pi / 3), np.sin(np.arange(6) * np.pi / 3)], axis=1)


def _concave_top(w) -> list[tuple[int, int, int]]:
    """Triangulation of the top of a prism whose top vertices `w` (k, 3) stand over a convex CCW plan:
    Lawson flips from a fan until no interior edge is reflex, i.e. the opposite vertex of every top
    triangle lies on or below its plane. Over a convex plan with every point a vertex this is the upper
    hull, so the rounded (float32, not exactly coplanar) top stays convex (#326)."""
    k = len(w)

    def ccw(a, b, c):
        return (w[b, 0] - w[a, 0]) * (w[c, 1] - w[a, 1]) - (w[b, 1] - w[a, 1]) * (w[c, 0] - w[a, 0])

    def above(t, d):
        a, b, c = t
        n = np.cross(w[b] - w[a], w[c] - w[a])  # CCW in plan: n[2] > 0
        return float(n @ (w[d] - w[a])) / max(float(np.linalg.norm(n)), 1e-300)

    tri = [(0, i, i + 1) for i in range(1, k - 1)]
    for _ in range(4 * k * k):
        flipped = False
        for i in range(len(tri)):
            for j in range(i + 1, len(tri)):
                common = set(tri[i]) & set(tri[j])
                if len(common) != 2:
                    continue
                c = (set(tri[i]) - common).pop()
                d = (set(tri[j]) - common).pop()
                if above(tri[i], d) <= 1e-12 and above(tri[j], c) <= 1e-12:
                    continue
                a, b = sorted(common)
                t1, t2 = (c, d, a), (d, c, b)
                t1 = t1 if ccw(*t1) > 0 else (d, c, a)
                t2 = t2 if ccw(*t2) > 0 else (c, d, b)
                if ccw(*t1) <= 0 or ccw(*t2) <= 0:
                    continue
                tri[i], tri[j] = t1, t2
                flipped = True
        if not flipped:
            break
    return tri


def _prism(q, plane, base) -> Piece:
    """Closed convex prism over the convex CCW plan `q` (k vertices): planar top a x + b y + c, flat bottom.

    Vertices are rounded to float32 (what Blender and FBX store) and the top is triangulated as the upper
    hull of the rounded points, so the read-back hull is convex (#326: a fan over a near-coplanar
    rounded top read back as non-convex)."""
    k = len(q)
    top = q @ plane[:2] + plane[2]
    verts = np.concatenate([np.column_stack([q, np.full(k, base)]), np.column_stack([q, top])])
    verts = verts.astype(np.float32).astype(float)
    tops = _concave_top(verts[k:])
    tr = [(k + a, k + b, k + c) for a, b, c in tops] + [(c, b, a) for a, b, c in tops]
    for j in range(k):
        j1 = (j + 1) % k
        tr += [(j, j1, k + j1), (j, k + j1, k + j)]
    pc = Piece(verts, np.array(tr, np.int64))
    pc.plan, pc.plane = q.copy(), (float(plane[0]), float(plane[1]), float(plane[2]))
    return pc


CONVEX_READBACK_TOL_M = 1e-4  # twinqa ucx_audit CONVEX_TOL_M: the read-back convexity tolerance


def convex_after_float32(verts, tris, tol: float = CONVEX_READBACK_TOL_M) -> bool:
    """Hull stays convex after the float32 round trip of FBX/Blender coordinates: every vertex on one side
    (within `tol`) of every triangle plane, planes computed from the rounded coordinates (#326)."""
    v = np.asarray(verts, np.float32).astype(float)
    t = np.asarray(tris, np.int64)
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-12
    n = n[ok] / ln[ok, None]
    s = v @ n.T - np.einsum("ij,ij->i", n, v[t[ok, 0]])[None]
    return not bool(((s.max(axis=0) > tol) & (s.min(axis=0) < -tol)).any())


def _exact_side(p, side, toward, seg, hf: HeightField, probe: float = 0.01) -> np.ndarray:
    """Covered side of an outline band grown up to the outline itself (#326 review): `p` clipped to the
    covered half-plane of every outline segment facing `toward`. Kept only when no outline segment passes
    through its interior and it contains the band-clipped `side` (then it is all covered Ground and no
    strip is left between the piece and a convex outline); a concave outline keeps the chord `side`."""
    d = seg[:, 1] - seg[:, 0]
    ln = np.linalg.norm(d, axis=1)
    use = ln > 1e-6
    if not use.any():
        return side
    seg, d, ln = seg[use], d[use], ln[use]
    n = np.stack([-d[:, 1], d[:, 0]], axis=1) / ln[:, None]
    m = (seg[:, 0] + seg[:, 1]) / 2
    cov = np.isfinite(hf.z(m + probe * n))
    n = np.where(cov[:, None], n, -n)  # inward (covered-side) unit normal of each segment
    face = n @ toward > 0
    if not face.any():
        return side
    q = p
    for nk, sk in zip(n[face], seg[face]):
        q = _clip(q, nk, float(nk @ sk[0]))
        if len(q) < 3:
            return side
    if _poly_area(q) <= _poly_area(side) or not _inside(q, side, 1e-9).all() or len(_segs_inside(seg, q)):
        return side
    return q


def _void_probes_filled(hf: HeightField, pieces, probe: float = 0.001) -> int:
    """Uncovered plan points just beside every boundary subsegment (both sides, at 1/4, 1/2 and 3/4) that
    lie inside a piece plan: a publication guard, so no exposure the partition missed reaches the
    export as a filled functional void (#326 review round 2)."""
    s = _split_at_junctions(hf.bseg, hf.bucket)
    if not len(s) or not pieces:
        return 0
    d = s[:, 1] - s[:, 0]
    ln = np.linalg.norm(d, axis=1)
    s, d, ln = s[ln > 1e-9], d[ln > 1e-9], ln[ln > 1e-9]
    nrm = np.stack([-d[:, 1], d[:, 0]], axis=1) / ln[:, None]
    h = np.minimum(probe, 0.25 * ln)[:, None]
    pts = np.concatenate([s[:, 0] + f * d + sg * h * nrm for f in (0.25, 0.5, 0.75) for sg in (1, -1)])
    pts = pts[~np.isfinite(hf.z(pts))]
    if not len(pts):
        return 0
    plans = [pc.plan for pc in pieces]
    pidx = _SegIndex(np.stack([[q.min(axis=0), q.max(axis=0)] for q in plans]), hf.lo, hf.bucket)
    hit = np.zeros(len(pts), bool)
    cell = np.floor((pts - hf.lo) / hf.bucket).astype(int)
    for key in np.unique(cell, axis=0):
        rows = np.flatnonzero((cell == key).all(axis=1))
        q = pts[rows]
        for k in pidx.ids(q.min(axis=0), q.max(axis=0)):
            hit[rows] |= _inside(plans[k], q, -1e-9)
    return int(hit.sum())


def build_ground(verts, tris, *, cell: float = 16.0, min_cell: float = 0.5, tol: float = 0.08,
                 depth: float = 0.5, gap: float = GAP_M, samples: int = 6,
                 model_triangles: int | None = None, reserved_triangles: int = 0) -> UcxResult:
    """UCX for the Ground target: convex prisms over a binary space partition of the covered plan.

    Start cells of `cell` metres are cut (a) along a single chord when the covered-region outline inside
    the cell lies within gap/2 of one line (the chord is moved to the void side of every outline point,
    so no piece reaches into a void), (b) along the line of the longest outline segment, (c) along the
    longest kerb/step trace (`_breaklines`) or internal layer edge when the planar top misses the surface by more than `tol`,
    else (d) in half across the longer side down to `min_cell`. Each leaf is shrunk by gap/2 per edge and
    gets a minimax-shifted least-squares planar top; its deviation is exact over the leaf (surface vertices,
    mesh-edge crossings of the leaf boundary and leaf corners, see HeightField.crossings). Covered strips
    left without a piece (chord band, slivers thinner than the gap) are reported in `uncovered_strip_m`."""
    for name, val in (("cell", cell), ("min_cell", min_cell), ("tol", tol), ("depth", depth), ("gap", gap)):
        _positive(name, val)
    if not GAP_BUILD_M[0] <= gap <= GAP_BUILD_M[1]:
        raise UcxBuildError(f"gap {gap} m outside the build band 3-6 mm (inside [D098] 2 mm - 1 cm)")
    if min_cell > cell or gap >= min_cell / 2:
        raise UcxBuildError("need gap < min_cell / 2 and min_cell <= cell")
    reserved = _reserved(reserved_triangles)
    hf = HeightField(verts, tris)
    budget = file_budget_available(len(hf.t) if model_triangles is None else int(model_triangles), reserved)
    lo, span = hf.lo, hf.hi - hf.lo
    if not (span > 2 * gap).all():
        raise UcxBuildError("ground surface has no plan area")
    n = np.maximum(1, np.ceil(span / cell)).astype(int)
    sx, sy = float(span[0] / n[0]), float(span[1] / n[1])  # grid fitted to the plan bbox: no cell sticks out
    out_seg, layer_seg = _outline(hf)
    outline = _SegIndex(out_seg, lo, hf.bucket)
    breaks = _SegIndex(np.concatenate([_breaklines(hf, tol / 2), layer_seg]), lo, hf.bucket)
    vidx = _SegIndex(np.stack([hf.v[:, :2], hf.v[:, :2]], axis=1), lo, hf.bucket)
    ue = np.unique(np.sort(np.concatenate([hf.t[:, [0, 1]], hf.t[:, [1, 2]], hf.t[:, [2, 0]]]), axis=1), axis=0)
    edges3 = hf.v[ue]  # (E, 2, 3) mesh edges for the piece bottoms
    eidx = _SegIndex(edges3[:, :, :2], lo, hf.bucket)
    g = gap / 2
    # outline band <= gap/2: the covered strip it leaves beside a piece is <= gap, so no corridor wider
    # than [D098] 1 cm opens between pieces along an outline (#326 review: 2 cm bands left 1-9 cm ones)
    chord_tol = g
    stack = [(np.array([(x, y), (x + sx, y), (x + sx, y + sy), (x, y + sy)]), 0)
             for x in lo[0] + sx * np.arange(n[0]) for y in lo[1] + sy * np.arange(n[1])]
    pieces, devs, strips, loose = [], [0.0], [0.0], []
    lin = (np.arange(samples) + 0.5) / samples

    def covered(p) -> bool:
        q = _inset(p, min(g, 0.25 * _min_width(p)))
        c = (q if len(q) else p).mean(axis=0)
        return bool(np.isfinite(hf.z(c[None])[0]))

    def cut(p, a, b):
        d = b - a
        nn = np.array([-d[1], d[0]]) / max(float(np.hypot(*d)), 1e-15)
        c = float(nn @ a)
        p1, p2 = _clip(p, nn, c), _clip(p, -nn, -c)
        area = _poly_area(p)
        if len(p1) >= 3 and len(p2) >= 3 and min(_poly_area(p1), _poly_area(p2)) > 1e-9 * max(area, 1.0) \
                and max(_poly_area(p1), _poly_area(p2)) < area - 1e-12:
            return [p1, p2]
        return None

    def bisect(p):
        bmin, bmax = p.min(axis=0), p.max(axis=0)
        ax = int(np.argmax(bmax - bmin))
        if (bmax - bmin)[ax] < 2 * min_cell:
            return None
        m = (bmin[ax] + bmax[ax]) / 2
        nn = np.zeros(2)
        nn[ax] = 1.0
        return [_clip(p, nn, m), _clip(p, -nn, -m)]

    def fit(q):
        """Planar top for the shrunk leaf `q`: exact max |surface - top| over it."""
        bmin, bmax = q.min(axis=0), q.max(axis=0)
        gx, gy = np.meshgrid(bmin[0] + lin * (bmax[0] - bmin[0]), bmin[1] + lin * (bmax[1] - bmin[1]))
        grid = np.stack([gx.ravel(), gy.ravel()], axis=1)
        vin = vidx.query(bmin, bmax)[:, 0]
        edges = np.stack([q, np.roll(q, -1, axis=0)], axis=1)
        pts = np.concatenate([q, grid[_inside(q, grid)], vin[_inside(q, vin)], hf.crossings(edges),
                              hf.kinks(bmin, bmax), hf.layer_crossings(edges)])
        # the envelope of unwelded layers jumps across layer edges: its one-sided limits at a vertex of the
        # arrangement are read just beside it (6 directions, 10 um: slope x 1e-5 m below any tolerance)
        pts = np.concatenate([pts, (pts[:, None, :] + _NUDGE[None]).reshape(-1, 2)])
        pts = pts[_inside(q, pts, 1e-9)]
        zs = hf.z(pts)
        hit = np.isfinite(zs)
        if not hit.any():
            return None
        a = np.column_stack([pts[hit], np.ones(int(hit.sum()))])
        plane = np.linalg.lstsq(a, zs[hit], rcond=None)[0]
        r = zs[hit] - a @ plane
        plane[2] += (r.max() + r.min()) / 2  # minimax shift: max |r| becomes (max - min) / 2
        dev = float((r.max() - r.min()) / 2)
        return plane, dev, float(zs[hit].min())

    def low(p, reach) -> float:
        """Lowest model surface point over leaf `p` grown by `reach` (inf when none): every mesh edge is
        clipped to the grown plan (edge offsets, mitre corners: never less than `reach`), so a long
        perimeter skirt or underside edge counts even when its vertices lie far from the leaf (#326)."""
        k = eidx.ids(p.min(axis=0) - reach, p.max(axis=0) + reach)
        if not len(k):
            return math.inf
        n, c = _half_planes(p)
        e = edges3[k]
        p0, d = e[:, 0, :2], e[:, 1, :2] - e[:, 0, :2]
        num = p0 @ n.T - (c - reach)[None]
        den = d @ n.T
        out = ((np.abs(den) < 1e-15) & (num < 0)).any(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            r = -num / den
        t0 = np.maximum(0.0, np.where(den > 1e-15, r, -np.inf).max(axis=1))
        t1 = np.minimum(1.0, np.where(den < -1e-15, r, np.inf).min(axis=1))
        ok = ~out & (t1 >= t0)
        if not ok.any():
            return math.inf
        z0, dz = e[ok, 0, 2], e[ok, 1, 2] - e[ok, 0, 2]
        return float(np.minimum(z0 + t0[ok] * dz, z0 + t1[ok] * dz).min())

    def leaf(p, strip=0.0):
        q = _inset(p, g)
        q = _simplify(q) if len(q) else q
        if not len(q) or _min_width(q) < 1e-4:
            loose.append((p, None, strip))  # covered sliver thinner than the gap: no piece, measured below
            return True
        got = fit(q)
        if got is None:
            return True
        plane, dev, zmin = got
        return plane, dev, zmin, q

    while stack:
        p, lvl = stack.pop()
        if len(p) < 3 or _poly_area(p) <= 1e-12:
            continue
        pmin, pmax = p.min(axis=0), p.max(axis=0)
        seg = _segs_inside(outline.query(pmin, pmax), p)
        deep = lvl >= 80
        parts, strip = [p], 0.0
        if len(seg):
            pts = seg.reshape(-1, 2)
            ctr = pts.mean(axis=0)
            _, _, vt = np.linalg.svd(pts - ctr)
            nn = np.array([-vt[0, 1], vt[0, 0]])
            proj = pts @ nn
            cmin, cmax = float(proj.min()), float(proj.max())
            band = cmax - cmin <= chord_tol or deep
            if not band:
                ln = np.linalg.norm(seg[:, 1] - seg[:, 0], axis=1)
                kids = cut(p, *seg[int(np.argmax(ln))]) or bisect(p)
                if kids:
                    stack.extend((k, lvl + 1) for k in kids)
                    continue
            # the band is only as long as the outline in it: where the strip of the cell beyond an outline
            # end (a slit tip, a notch) reaches further than the gap, that strip is covered Ground, so the cell
            # is first cut across the band there; a band spanning the whole cell would open a corridor of its
            # width between the pieces on both sides (#326 review: 23 mm gaps across covered Ground)
            u = vt[0]
            tc = pts @ u
            strip_p = _clip(_clip(p, nn, cmin), -nn, -cmax)
            kids = None
            for tend, sgn in ((float(tc.min()), -1.0), (float(tc.max()), 1.0)):
                beyond = _clip(strip_p, sgn * u, sgn * tend) if len(strip_p) >= 3 else strip_p
                if len(beyond) < 3 or float((sgn * (beyond @ u)).max()) - sgn * tend <= g:
                    continue
                kids = cut(p, tend * u, tend * u + sgn * nn)
                if kids:
                    break
            if kids:
                stack.extend((k, lvl + 1) for k in kids)
                continue
            parts, strip = [], cmax - cmin  # outline in a band (or cannot cut): keep the outline-free sides
            for sgn, side in ((1.0, _clip(p, nn, cmax)), (-1.0, _clip(p, -nn, -cmin))):
                if len(side) >= 3 and _poly_area(side) > 1e-12 and covered(side):
                    parts.append(_exact_side(p, side, sgn * nn, seg, hf) if band else side)
            strips.append(strip + g)
        elif not covered(p):
            continue
        for part in parts:
            got = leaf(part, strip)
            if got is True:
                continue
            plane, dev, zmin, q = got
            if dev > tol and not deep:
                br = _segs_inside(breaks.query(pmin, pmax), part)
                kids = None
                if len(br):
                    ln = np.linalg.norm(br[:, 1] - br[:, 0], axis=1)
                    kids = cut(part, *br[int(np.argmax(ln))])
                kids = kids or bisect(part)
                if kids:
                    stack.extend((k, lvl + 1) for k in kids)
                    continue
            top = q @ plane[:2] + plane[2]
            pieces.append(_prism(q, plane, min(float(top.min()) - depth, zmin - depth)))
            devs.append(dev)
            retreat = float(_poly_dist(part, q)[0].max())  # farthest leaf point from its own piece
            if retreat > gap:  # acute corner or needle: measured against all pieces below
                loose.append((part, q, strip))
            else:
                strips.append(retreat + strip)
    if not pieces:
        raise UcxBuildError("ground surface has no plan area")
    strips += [_loose_distance(p, q, pieces, gap) + strip for p, q, strip in loose]
    # bottoms below every model surface point within the D134 reach of each piece (gap + uncovered strip,
    # as in ground_deviation): perimeter skirts and undersides of a layered (method C) slab are model
    # surface too, and their vertices may lie far from the piece (#326)
    reach = gap + max(strips) + 1e-6
    for i, pc in enumerate(pieces):
        base = min(float(pc.verts[:, 2].min()), low(pc.plan, reach))
        if base < float(pc.verts[:, 2].min()):
            pieces[i] = _prism(pc.plan, np.array(pc.plane), base)
    bad = sum(not convex_after_float32(pc.verts, pc.tris) for pc in pieces)
    if bad:
        raise UcxBuildError(f"{bad} ground pieces are not convex after float32 read-back")
    filled = _void_probes_filled(hf, pieces)
    if filled:
        raise UcxBuildError(f"{filled} uncovered probe points beside the Ground outline lie inside a piece")
    tri_count = sum(len(pc.tris) for pc in pieces)
    if len(pieces) > MAX_PIECES:
        raise UcxBuildError(f"{len(pieces)} ground pieces / {tri_count} tris exceed {MAX_PIECES} pieces")
    # [D433]: tri_count over `budget` is reported (UcxResult.over_budget_by), never refused
    pieces.sort(key=lambda pc: tuple(np.round(pc.plan.mean(axis=0)[::-1], 3)))
    return UcxResult("Ground", pieces, float(cell), gap, 0.0, budget, reserved,
                     [{"min_cell_m": min_cell, "tol_m": tol, "grid_m": [round(sx, 6), round(sy, 6)],
                       "outline_segments": len(outline.seg), "internal_layer_edges":
                           len(layer_seg), "breaklines": len(breaks.seg)}],
                     max_vertical_dev_m=max(devs), tol_m=tol,
                     footprint_overhang_bound_m=0.0, uncovered_strip_m=max(strips))


def _region_distance(p, pieces, step: float = 0.01) -> float:
    """Upper bound of the plan distance from any point of convex region `p` to the nearest piece: the
    maximum over boundary samples `step` apart, plus step / 2, plus half the minimum width of `p` (every
    point of a convex polygon lies within its inradius of the boundary; distance is 1-Lipschitz)."""
    pts = [p]
    for a, d in zip(p, np.roll(p, -1, axis=0) - p):
        k = max(1, int(math.ceil(float(np.hypot(*d)) / step)))
        pts.append(a + np.outer(np.arange(1, k) / k, d))
    pts = np.concatenate(pts)
    lo, hi = p.min(axis=0) - 1.0, p.max(axis=0) + 1.0
    best = np.full(len(pts), np.inf)
    for pc in pieces:
        if (pc.plan.min(axis=0) > hi).any() or (pc.plan.max(axis=0) < lo).any():
            continue
        best = np.minimum(best, _poly_dist(pts, pc.plan)[0])
    return float(best.max()) + step / 2 + _min_width(p) / 2


def _loose_distance(p, q, pieces, gap: float) -> float:
    """Farthest point of the covered leaf `p` from all pieces, where its own piece `q` (p shrunk by gap/2,
    or None for a dropped sliver) leaves more than `gap`: the distance to the convex `q` is convex, so it
    peaks at a vertex of `p`; a vertex that retreats R > gap (acute corner, needle tip) is re-measured
    against every piece over p clipped to the square of half-size R around it."""
    if q is None:
        return _region_distance(p, pieces)
    r = _poly_dist(p, q)[0]
    out = [float(r[r <= gap].max()) if (r <= gap).any() else 0.0]
    for k in np.flatnonzero(r > gap):
        reg = p
        for nn, c in ((np.array([1.0, 0.0]), p[k, 0] - r[k]), (np.array([-1.0, 0.0]), -p[k, 0] - r[k]),
                      (np.array([0.0, 1.0]), p[k, 1] - r[k]), (np.array([0.0, -1.0]), -p[k, 1] - r[k])):
            reg = _clip(reg, nn, c)
        if len(reg) >= 3:
            out.append(min(float(r[k]), _region_distance(reg, pieces)))
    return max(out)


def piece_plan_contains(piece: Piece, xy, eps: float = 0.0) -> np.ndarray:
    """Which plan points (N, 2) lie on or inside the plan of a Ground piece (its convex bottom)."""
    return _inside(piece.plan, np.asarray(xy, float).reshape(-1, 2), eps)


def _poly_dist(xy, q):
    """Plan distance of points (N, 2) to convex polygon `q` (0 inside) and the nearest polygon points."""
    ins = _inside(q, xy, 1e-12)
    e0, ev = q, np.roll(q, -1, axis=0) - q
    tt = np.clip(((xy[:, None, :] - e0[None]) * ev[None]).sum(-1) / np.maximum((ev ** 2).sum(-1), 1e-15)[None], 0, 1)
    near = e0[None] + tt[..., None] * ev[None]
    dh = np.linalg.norm(xy[:, None, :] - near, axis=2)
    k = np.argmin(dh, axis=1)
    r = np.arange(len(xy))
    return np.where(ins, 0.0, dh[r, k]), np.where(ins[:, None], xy, near[r, k])


def ground_deviation(points, result: UcxResult, margin: float | None = None) -> np.ndarray:
    """One-sided model -> UCX distance [D134] of each surface point (an upper bound of the true distance):
    over a piece plan, the vertical distance to its top; within `margin` (default: gap + the reported
    uncovered strip) outside every plan, the distance to the nearest point of the nearest top edge;
    inf where no piece is that close."""
    p = np.asarray(points, float).reshape(-1, 3)
    out = np.full(len(p), np.inf)
    if margin is None:
        margin = result.gap_m + (result.uncovered_strip_m or 0.0) + 1e-9
    for pc in result.pieces:
        q, (a, b, c) = pc.plan, pc.plane
        lo, hi = q.min(axis=0) - margin, q.max(axis=0) + margin
        sel = np.flatnonzero((p[:, 0] >= lo[0]) & (p[:, 0] <= hi[0]) & (p[:, 1] >= lo[1]) & (p[:, 1] <= hi[1]))
        if not len(sel):
            continue
        dh, nq = _poly_dist(p[sel, :2], q)
        dz = p[sel, 2] - (a * nq[:, 0] + b * nq[:, 1] + c)
        d = np.where(dh <= margin, np.hypot(dh, dz), np.inf)
        out[sel] = np.minimum(out[sel], d)
    return out


def _section_module():
    import importlib.util
    import sys
    from pathlib import Path

    name = "dt_ai_ucx_variants_for_build"
    if name not in sys.modules:
        path = Path(__file__).resolve().parents[3] / "tools" / "methods" / "ucx" / "ucx_variants.py"
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


def build_sections(verts, tris, *, cell: float = 0.25, gap: float = GAP_M, model_triangles: int | None = None,
                   reserved_triangles: int = 0, seat: str = "wall", budget_mode: str = "form") -> UcxResult:
    """Main UCX by section-boxes (#2053) with wall-plane seating [D440] [D441] (`dt_ai.geometry.ucx_seat`).

    No triangle ceiling and no fallback to kernel-boxes [D442]: the [D012] budget is reported (`budget`,
    `over_budget_by`), never refused; only `budget_mode="form"` exists here (method kernel-boxes fits)."""
    if budget_mode != "form":
        raise UcxBuildError("section-boxes has no budget fit [D442]; use method=kernel-boxes for a strict budget")
    if seat not in SEAT_MODES:
        raise UcxBuildError(f"seat must be one of {SEAT_MODES}, got {seat!r}")
    v, t = _check_mesh(verts, tris)
    _positive("cell", cell)
    _positive("gap", gap)
    if not GAP_BUILD_M[0] <= gap <= GAP_BUILD_M[1]:
        raise UcxBuildError(f"gap {gap} m outside the build band 3-6 mm (inside [D098] 2 mm - 1 cm)")
    reserved = _reserved(reserved_triangles)
    budget = file_budget_available(len(t) if model_triangles is None else int(model_triangles), reserved)
    sv = _section_module()
    try:
        boxes, info = sv.section_boxes(v, t, cell=cell, gap=gap, seat=seat)
    except sv.VariantError as exc:
        raise UcxBuildError(str(exc)) from exc
    if len(boxes) > MAX_PIECES:
        raise UcxBuildError(f"section-boxes: {len(boxes)} pieces > {MAX_PIECES} (names UCX_..._001..999)")
    pieces = [Piece(np.asarray(pv, float), np.asarray(pt, np.int64)) for pv, pt in boxes]
    attempts = [{**a, "triangles": 12 * a["pieces"]} for a in info["attempts"]]
    res = UcxResult("Main", pieces, float(info["cell_m"]), gap, float(info["angle_deg"]), budget, reserved,
                    attempts, boxes_frame=info["boxes_frame"])
    res.method, res.seat_report = "section-boxes", info.get("seat_report")
    return res


def build(target: str, verts, tris, *, method: str | None = None, **kw) -> UcxResult:
    """One entry point for job scripts: target 'Main' or 'Ground'. Main `method` [D440]: section-boxes (default,
    wall-plane seating [D441]; `seat="none"` turns it off) or kernel-boxes (voxel boxes, budget fit)."""
    if target == "Main":
        m = DEFAULT_MAIN_METHOD if method is None else method
        if m == "kernel-boxes":
            res = build_main(verts, tris, **kw)
            res.method, res.seat_report = "kernel-boxes", None
            return res
        if m == "section-boxes":
            return build_sections(verts, tris, **kw)
        raise UcxBuildError(f"method must be one of {MAIN_METHODS}, got {m!r}")
    if method is not None:
        raise UcxBuildError("method= is for the Main target only")
    if target == "Ground":
        return build_ground(verts, tris, **kw)
    raise UcxBuildError(f"target must be one of {TARGETS}, got {target!r}")
